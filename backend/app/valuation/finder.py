"""The Trade Finder: search for trades the other team's GM would accept.

Two questions it answers:

- get_player:   "I want Jokic. Which of my players would Denver take for him?"
- shop_player:  "I want to move Curry. What could I get from each team?"

Both work by trying every group of up to max_players players ("brute force").
That sounds slow, but a 17-man roster only has 17 + 136 + 680 = 833 groups of
1, 2 or 3. And a trade's value is just a sum, so we value each player once per
team first; after that, checking a group is a few additions.

If a trade is close, draft picks can even it out: the side that's behind on value
gets one or two picks from the other (see PickPackage). One of them can have a
condition, like "top-5 protected", when a plain pick would be too much.
"""

from bisect import bisect_left
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date
from itertools import combinations, islice

from app.valuation.pick_terms import own_pick, pair, protect, swap
from app.valuation.picks import PickInputs, pick_cost, pick_value, stepien_problem
from app.valuation.player import PlayerInputs
from app.valuation.salary_rules import trade_problems
from app.valuation.team_lens import TeamProfile, player_value
from app.valuation.trade import ACCEPT_MARGIN, can_replace, needed_back, net_needed, new_player_extra


MAX_PICKS = 2  # most picks the finder adds to one trade

# Conditions the finder tries on first-round picks. Second-rounders are too cheap to bother.
PROTECTIONS = (3, 5, 10)
# A plain pick is simpler, so a condition has to save at least this much to be used.
CONDITION_SAVES = 5_000_000


@dataclass
class TradeIdea:
    """One trade the other team would accept and the NBA would allow."""

    other_team: str  # abbreviation
    you_send: list[PlayerInputs]
    you_get: list[PlayerInputs]
    your_net: float  # value you gain, through your own team's lens
    their_net: float
    you_send_picks: list[PickInputs] = field(default_factory=list)
    you_get_picks: list[PickInputs] = field(default_factory=list)

    @property
    def fairness(self) -> float:
        """How well the WORSE-off team does. High = good for both sides.

        +20M / +18M scores 18; a lopsided +90M / +6M scores only 6. Ranking by
        your_net instead put the trades no real GM would sign at the top.
        """
        return min(self.your_net, self.their_net)


def groups(players: list[PlayerInputs], max_players: int) -> Iterator[tuple[PlayerInputs, ...]]:
    """Every group of 1, 2, ... up to max_players players.

    Players with no contract in our data are left out: the model values them at
    $0, so adding one changes nothing and only repeats the same trade.
    """
    with_contract = [p for p in players if p.salaries]
    for size in range(1, max_players + 1):
        yield from combinations(with_contract, size)


def values_to(team: TeamProfile, players: list[PlayerInputs], today: date) -> dict[int, float]:
    """{player id: what he's worth to this team}"""
    return {p.nba_player_id: player_value(p, team, today) for p in players}


@dataclass
class PickPackage:
    """One or two picks a team could add to a trade."""

    picks: tuple[PickInputs, ...]
    gain: float  # what they're worth to the team getting them
    cost: float  # what they're worth to the team giving them up
    best: float  # what the best one is worth to the team getting them

    @property
    def plain(self) -> bool:
        return not any(p.has_condition for p in self.picks)


class Packages:
    """One team's packages, smallest gain first, with a quick way to find the right one."""

    def __init__(self, packages: Sequence[PickPackage] = ()):
        by_gain = sorted(packages, key=lambda package: package.gain)
        self.all = by_gain
        # Plain ones and ones with a condition are searched separately.
        self.lists = [[p for p in by_gain if p.plain], [p for p in by_gain if not p.plain]]
        self.gains = [[p.gain for p in packages] for packages in self.lists]

    def smallest(self, min_gain: float, works: Callable[[PickPackage], bool]) -> PickPackage | None:
        """The smallest package that works. One with a condition has to save CONDITION_SAVES.

        min_gain is only for speed: nothing smaller can work, so the search starts there.
        """
        plain, conditional = (
            next((p for p in islice(packages, bisect_left(gains, min_gain), None) if works(p)), None)
            for packages, gains in zip(self.lists, self.gains)
        )
        if plain and conditional:
            return conditional if plain.gain - conditional.gain >= CONDITION_SAVES else plain
        return plain or conditional


def with_conditions(
    pick: PickInputs, giver_picks: Sequence[PickInputs], getter: TeamProfile, getter_picks: Sequence[PickInputs]
) -> list[PickInputs]:
    """The ways to send a first-round pick with a condition: protected, a swap, or one of two."""
    options = [protect(pick, top) for top in PROTECTIONS]
    if getter_picks:
        own = own_pick(getter_picks, getter_picks[0].owner_team_id, getter.abbreviation, pick.draft_year, 1)
        if own is not None:
            options.append(swap(pick, own, getter.abbreviation))
    for other in giver_picks:
        # pick_id < means each pair of picks is only tried once
        if other.tradable and (other.draft_year, other.round) == (pick.draft_year, 1) and pick.pick_id < other.pick_id:
            options += [pair(pick, other, better=True), pair(pick, other, better=False)]
    return options


def pick_packages(
    giver: TeamProfile,
    getter: TeamProfile,
    giver_picks: Sequence[PickInputs],
    league_picks: Sequence[PickInputs],
    getter_picks: Sequence[PickInputs] = (),
    conditions: bool = False,
) -> Packages:
    """Every group of up to MAX_PICKS picks the giver is allowed to send.

    With conditions, also the groups where ONE of the picks has a condition.
    """
    plain = [p for p in giver_picks if p.tradable]
    groups_of_picks = [picks for size in range(1, MAX_PICKS + 1) for picks in combinations(plain, size)]
    if conditions:
        for pick in plain:
            if pick.round != 1:
                continue
            for option in with_conditions(pick, giver_picks, getter, getter_picks):
                used = (option.pick_id, option.pair_pick_id)
                groups_of_picks.append((option,))
                groups_of_picks += [(option, p) for p in plain if p.pick_id not in used]

    allowed: dict[frozenset[int], bool] = {}  # the Stepien rule only looks at the firsts that may leave
    values: dict[int, tuple[float, float]] = {}  # {id(pick): (to the getter, to the giver)}
    packages = []
    for picks in groups_of_picks:
        leaving = frozenset(p.pick_id for p in picks if p.round == 1 and p.swap_pick_id is None and p.pair_pick_id is None)
        if leaving not in allowed:
            allowed[leaving] = stepien_problem(giver.abbreviation, league_picks, list(picks), []) is None
        if not allowed[leaving]:
            continue
        for p in picks:
            if id(p) not in values:
                values[id(p)] = (pick_value(p, getter), pick_cost(p, giver))
        gains = [values[id(p)][0] for p in picks]
        packages.append(PickPackage(picks, sum(gains), sum(values[id(p)][1] for p in picks), max(gains)))
    return Packages(packages)


def find_trades(
    me: TeamProfile,
    other: TeamProfile,
    send_options: list[tuple[PlayerInputs, ...]],
    get_options: list[tuple[PlayerInputs, ...]],
    today: date,
    my_packages: Packages = Packages(),
    their_packages: Packages = Packages(),
) -> list[TradeIdea]:
    """Every pairing the other team accepts and the salary rules allow, fairest first."""
    everyone = [p for group in (*send_options, *get_options) for p in group]
    unique = list({p.nba_player_id: p for p in everyone}.values())
    mine = values_to(me, unique, today)
    theirs = values_to(other, unique, today)

    ideas = []
    for send in send_options:
        for get in get_options:
            their_net = sum(theirs[p.nba_player_id] for p in send) - sum(theirs[p.nba_player_id] for p in get)
            your_net = sum(mine[p.nba_player_id] for p in get) - sum(mine[p.nba_player_id] for p in send)
            best_player = max(get, key=lambda p: theirs[p.nba_player_id])
            best_given, needs_back = theirs[best_player.nba_player_id], needed_back(best_player)
            best_received = max((theirs[p.nba_player_id] for p in send if can_replace(p, needs_back)), default=0.0)
            extra = sum(new_player_extra(p, theirs[p.nba_player_id]) for p in get)
            needed = net_needed(best_given, best_received) + extra
            i_add: tuple[PickInputs, ...] = ()
            they_add: tuple[PickInputs, ...] = ()

            if their_net < needed:  # the same rule judge_side() uses
                # Not enough for them: add my smallest package that gets them to yes.
                package = my_packages.smallest(
                    ACCEPT_MARGIN + extra - their_net,
                    lambda p: their_net + p.gain
                    >= net_needed(best_given, max(best_received, p.best) if needs_back is None else best_received) + extra,
                )
                if package is None:
                    continue
                i_add, your_net, their_net = package.picks, your_net - package.cost, their_net + package.gain
            elif your_net < ACCEPT_MARGIN:
                # Not enough for me: ask for picks they can spare and still say yes.
                package = their_packages.smallest(
                    ACCEPT_MARGIN - your_net,
                    lambda p: your_net + p.gain >= ACCEPT_MARGIN and their_net - p.cost >= needed,
                )
                if package is not None:
                    they_add, your_net, their_net = package.picks, your_net + package.gain, their_net - package.cost

            if trade_problems(me, list(send), other, list(get)):
                continue
            ideas.append(
                TradeIdea(other.abbreviation, list(send), list(get), your_net, their_net, list(i_add), list(they_add))
            )

    return sorted(ideas, key=lambda idea: idea.fairness, reverse=True)


def get_player(
    me: TeamProfile,
    my_players: list[PlayerInputs],
    other: TeamProfile,
    target: PlayerInputs,
    max_players: int,
    today: date,
    my_packages: Packages = Packages(),
    their_packages: Packages = Packages(),
) -> list[TradeIdea]:
    """Every group of my players (plus picks, if needed) the other team would take for the target."""
    options = list(groups(my_players, max_players))
    return find_trades(me, other, options, [(target,)], today, my_packages, their_packages)


def shop_player(
    me: TeamProfile,
    player: PlayerInputs,
    others: list[tuple[TeamProfile, list[PlayerInputs]]],
    max_players: int,
    today: date,
    packages: dict[str, tuple[Packages, Packages]] | None = None,
) -> list[TradeIdea]:
    """The fairest return for my player from each team that would deal, fairest first.

    packages is {their abbreviation: (my pick packages, their pick packages)}.
    """
    best = []
    for other, their_players in others:
        mine, theirs = (packages or {}).get(other.abbreviation, (Packages(), Packages()))
        ideas = find_trades(me, other, [(player,)], list(groups(their_players, max_players)), today, mine, theirs)
        best.extend(ideas[:1])  # slicing: an empty list just adds nothing
    return sorted(best, key=lambda idea: idea.fairness, reverse=True)
