"""The Trade Finder: search for trades the other team's GM would accept.

Two questions it answers:

- get_player:   "I want Jokic. Which of my players would Denver take for him?"
- shop_player:  "I want to move Curry. What could I get from each team?"

Either one also works for several players in one deal ("I want to move Curry and Moody").

Both work by trying every group of up to max_players players ("brute force").
That sounds slow, but a 17-man roster only has 17 + 136 + 680 = 833 groups of
1, 2 or 3. And a trade's value is just a sum, so we value each player once per
team first; after that, checking a group is a few additions.

If a trade is close, draft picks can even it out: the side that's behind on value
gets one or two picks from the other (see PickPackage). One of them can have a
condition, like "top-5 protected", when a plain pick would be too much.
"""

from bisect import bisect_right
from collections.abc import Callable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import date
from functools import cached_property
from itertools import accumulate, combinations

from app.valuation.pick_terms import own_pick, pair, protect, swap
from app.valuation.picks import PickInputs, pick_cost, pick_value, stepien_problem
from app.valuation.player import PlayerInputs
from app.valuation.salary_rules import trade_problems
from app.valuation.team_lens import TeamProfile, player_value
from app.valuation.trade import can_replace, extra_players_cost, needed_back, net_needed, new_player_extra


MAX_PICKS = 2  # most picks the finder adds to an ordinary trade
MAX_STAR_PICKS = 4  # most first-round picks it adds when MAX_PICKS aren't enough, as in real star trades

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
    good_for_you: bool = False  # would your own team's GM say yes too?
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
    """One team's packages, with a quick way to find the right one."""

    def __init__(self, packages: Sequence[PickPackage] = (), more: Callable[[], "Packages"] | None = None):
        # more() builds the bigger packages. There are a lot of them, so that waits until one is needed.
        self.more = more
        by_cost = sorted(packages, key=lambda package: (package.cost, -package.gain))
        self.all = by_cost
        # Plain ones and ones with a condition are searched separately.
        plain = [p for p in by_cost if p.plain]
        self.lists = [worth_trying(plain), worth_trying([p for p in by_cost if not p.plain])]
        # For biggest(): plain packages by cost, and the best one up to each cost.
        self.costs = [p.cost for p in plain]
        self.best_up_to = list(accumulate(plain, lambda a, b: b if b.gain > a.gain else a))

    def cheapest(self, works: Callable[[PickPackage], bool]) -> PickPackage | None:
        """The package that works and costs its team the least. One with a condition has to save CONDITION_SAVES.

        It used to be the one worth the least to the OTHER team. Golden State gave Brooklyn a 2033
        first that cost it $15.9M, when two picks costing $11.4M were worth more to Brooklyn.
        """
        plain, conditional = (next((p for p in packages if works(p)), None) for packages in self.lists)
        if plain and conditional:
            return conditional if plain.cost - conditional.cost >= CONDITION_SAVES else plain
        if plain or conditional or self.bigger is None:
            return plain or conditional
        return self.bigger.cheapest(works)

    @cached_property
    def bigger(self) -> "Packages | None":
        return self.more() if self.more else None

    def biggest(self, max_cost: float) -> PickPackage | None:
        """The plain package worth the most to the team getting it, if it costs the giver max_cost or less."""
        affordable = bisect_right(self.costs, max_cost)
        best = self.best_up_to[affordable - 1] if affordable else None
        star = self.bigger.biggest(max_cost) if self.bigger else None
        return star if star and (best is None or star.gain > best.gain) else best


def worth_trying(by_cost: Sequence[PickPackage]) -> list[PickPackage]:
    """Leave out every package that a cheaper one beats: worth as much in total, with a best pick as good.

    by_cost is cheapest first. This leaves a short list, so searching it is quick.
    """
    kept: list[PickPackage] = []
    for p in by_cost:
        if not any(k.gain >= p.gain and k.best >= p.best for k in reversed(kept)):
            kept.append(p)
    return kept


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
    If none of those is enough, the finder can go up to MAX_STAR_PICKS first-round picks.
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

    firsts = [p for p in plain if p.round == 1]
    star_groups = [picks for size in range(MAX_PICKS + 1, MAX_STAR_PICKS + 1) for picks in combinations(firsts, size)]
    return Packages(
        price_packages(groups_of_picks, giver, getter, league_picks),
        more=lambda: Packages(price_packages(star_groups, giver, getter, league_picks)),
    )


def price_packages(
    groups_of_picks: Sequence[tuple[PickInputs, ...]],
    giver: TeamProfile,
    getter: TeamProfile,
    league_picks: Sequence[PickInputs],
) -> list[PickPackage]:
    """What each group is worth to both teams, leaving out the ones the Stepien rule blocks."""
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
    return packages


@dataclass
class Bar:
    """How much one side has to gain before it says yes: the same rule judge_side() uses."""

    best_given: float  # what its best outgoing player is worth to it
    needs_back: str | None  # what can replace him, from needed_back()
    best_received: float  # the best incoming player who can
    extra: float  # for players it only just got, and for taking back more players than it sends

    def needed(self, best_pick: float = 0.0) -> float:
        """best_pick is the best pick it gets. A pick can't replace a star or a young player."""
        received = max(self.best_received, best_pick) if self.needs_back is None else self.best_received
        return net_needed(self.best_given, received) + self.extra


def bar_for(values: dict[int, float], gives: tuple[PlayerInputs, ...], gets: tuple[PlayerInputs, ...]) -> Bar:
    """values is what each player is worth to this team, from values_to()."""
    best = max(gives, key=lambda p: values[p.nba_player_id])
    needs_back = needed_back(best)
    return Bar(
        best_given=values[best.nba_player_id],
        needs_back=needs_back,
        best_received=max((values[p.nba_player_id] for p in gets if can_replace(p, needs_back)), default=0.0),
        extra=sum(new_player_extra(p, values[p.nba_player_id]) for p in gives) + extra_players_cost(len(gives), len(gets)),
    )


def find_trades(
    me: TeamProfile,
    other: TeamProfile,
    send_options: list[tuple[PlayerInputs, ...]],
    get_options: list[tuple[PlayerInputs, ...]],
    today: date,
    my_packages: Packages = Packages(),
    their_packages: Packages = Packages(),
    shopping: bool = False,
) -> list[TradeIdea]:
    """Every pairing the other team accepts and the salary rules allow, fairest first.

    shopping means I'm looking for a return for `send`, not for a way to get `get`.
    """
    everyone = [p for group in (*send_options, *get_options) for p in group]
    unique = list({p.nba_player_id: p for p in everyone}.values())
    mine = values_to(me, unique, today)
    theirs = values_to(other, unique, today)

    ideas = []
    for send in send_options:
        for get in get_options:
            their_net = sum(theirs[p.nba_player_id] for p in send) - sum(theirs[p.nba_player_id] for p in get)
            your_net = sum(mine[p.nba_player_id] for p in get) - sum(mine[p.nba_player_id] for p in send)
            their_bar, my_bar = bar_for(theirs, get, send), bar_for(mine, send, get)
            they_need, i_need = their_bar.needed(), my_bar.needed()
            i_add: tuple[PickInputs, ...] = ()
            they_add: tuple[PickInputs, ...] = ()

            if their_net < they_need:
                # Not enough for them: add my cheapest package that gets them to yes. The picks can't cost
                # more than the players are worth (good or bad): Cleveland once swapped one deep bench
                # player for another and added a first-round pick just to reach their $5M.
                most = sum(abs(mine[p.nba_player_id]) for p in (*send, *get))
                # When I shop a player, picks worth more than he is only make sense if I'd say yes too.
                # Otherwise the picks are the real trade: Miami "shopped" Dru Smith by adding a first
                # to get Ryan Kalkbrenner, and came out behind.
                shop_limit = sum(abs(mine[p.nba_player_id]) for p in send)
                most_if_not_good = min(most, shop_limit) if shopping else most
                package = my_packages.cheapest(
                    lambda p: p.cost <= (most if your_net - p.cost >= i_need else most_if_not_good)
                    and their_net + p.gain >= their_bar.needed(p.best),
                )
                if package is None:
                    continue
                i_add, your_net, their_net = package.picks, your_net - package.cost, their_net + package.gain
            elif your_net < i_need:
                # Not enough for me: ask for picks they can spare and still say yes.
                package = their_packages.cheapest(
                    lambda p: your_net + p.gain >= my_bar.needed(p.best) and their_net - p.cost >= they_need,
                )
                if package is None:
                    # Nothing gets me there, so ask for the most they'd still say yes to. Without this,
                    # San Antonio gained $132M on LaMelo Ball and offered no picks at all.
                    package = their_packages.biggest(their_net - they_need)
                if package is not None and package.gain > 0:
                    they_add, your_net, their_net = package.picks, your_net + package.gain, their_net - package.cost
                    i_need = my_bar.needed(package.best)

            if trade_problems(me, list(send), other, list(get)):
                continue
            ideas.append(
                TradeIdea(
                    other.abbreviation,
                    list(send),
                    list(get),
                    your_net,
                    their_net,
                    your_net >= i_need,
                    list(i_add),
                    list(they_add),
                )
            )

    return best_first(ideas)


def best_first(ideas: list[TradeIdea]) -> list[TradeIdea]:
    """The trades both GMs would sign, then the rest. Fairest first in each part."""
    return sorted(ideas, key=lambda idea: (idea.good_for_you, idea.fairness), reverse=True)


def get_player(
    me: TeamProfile,
    my_players: list[PlayerInputs],
    other: TeamProfile,
    targets: list[PlayerInputs],
    max_players: int,
    today: date,
    my_packages: Packages = Packages(),
    their_packages: Packages = Packages(),
) -> list[TradeIdea]:
    """Every group of my players (plus picks, if needed) the other team would take for all the targets."""
    options = list(groups(my_players, max_players))
    return find_trades(me, other, options, [tuple(targets)], today, my_packages, their_packages)


def shop_player(
    me: TeamProfile,
    package: list[PlayerInputs],
    others: list[tuple[TeamProfile, list[PlayerInputs]]],
    max_players: int,
    today: date,
    packages: dict[str, tuple[Packages, Packages]] | None = None,
) -> list[TradeIdea]:
    """The fairest return for my player (or several, in one deal) from each team that would deal, fairest first.

    packages is {their abbreviation: (my pick packages, their pick packages)}.
    """
    best = []
    for other, their_players in others:
        mine, theirs = (packages or {}).get(other.abbreviation, (Packages(), Packages()))
        ideas = find_trades(me, other, [tuple(package)], list(groups(their_players, max_players)), today, mine, theirs, shopping=True)
        best.extend(ideas[:1])  # slicing: an empty list just adds nothing
    return best_first(best)
