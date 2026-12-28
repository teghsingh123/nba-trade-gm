"""Judge a trade: does each team come out ahead, through its own lens?

For each team:

    net = value of what it gets  -  value of what it gives   (players and draft picks)

both measured with player_value() and pick_value() for THAT team (pick_cost() for a pick
it gives). A team accepts only if its
net is at least ACCEPT_MARGIN: real GMs don't take a dead-even deal, since
every trade has risk and hassle. It needs more than that to give up the best player in
the deal (see net_needed) or a player it just got (see new_player_extra), or to take back
more players than it sends (see extra_players_cost).

The same trade can be a yes for one team and a no for the other, or a yes for
both: a contender and a rebuilder can both win a trade, because they care
about different seasons. That's what makes trades happen in real life.
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from app.valuation.contract_signal import salary_after_this_season
from app.valuation.picks import PickInputs, pick_cost, pick_value
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import STAR_PIE, TeamProfile, player_value

ACCEPT_MARGIN = 5_000_000  # a team needs to gain at least $5M of value to say yes

# Three decent pieces can add up to a star, but no GM trades the star for them: only
# five play at a time, and stars are the hardest thing to get. Without this, Washington gave
# up AJ Dybantsa, the #1 pick, for Ty Jerome and two firsts. The size is judgment.
BEST_PLAYER_PREMIUM = 0.5

# A pick can stand in for a veteran, but not for a good young player: he's what a team hopes
# its pick turns into, and he's already there. So when the best player given is this young,
# only a player counts as the best thing back. Without this, Chicago gave up Matas Buzelis
# for one first-round pick. The age is judgment.
YOUNG_CORE_AGE = 24

# In the same way, only another star can stand in for a star in his prime. Without this,
# Indiana gave up Tyrese Haliburton for Jabari Smith Jr.: a role player on a long, fair
# deal can have the same trade value as a star on a max deal, but he isn't a star.
# An older star can go for a package, because his team knows the end is near. It was 30, and
# New York gave up Jalen Brunson, 30, for Jabari Smith Jr. and Steven Adams.
PRIME_ENDS = 33

# Each extra player takes a roster spot (15 at most) and minutes from someone already there,
# but the values are added up as if everyone could play. Without this, Boston gave up Derrick
# White and a first for three Dallas forwards. The size is judgment: at $3M, ordinary
# two-for-one trades stopped working too.
EXTRA_PLAYER_COST = 2_000_000


def net_needed(best_given: float, best_received: float) -> float:
    """How much a team has to gain before it says yes.

    best_given is the most valuable PLAYER it gives up; best_received is the most valuable
    single player or pick it gets back (only the kind needed_back() asks for). The bigger the step down, the more it needs.

    Examples:
        gives a $60M player, gets a $70M one           -> $5M, the usual
        gives a $117M player, best thing back is $57M  -> 5 + 0.5 * 60 = $35M
        gives away a bad contract                      -> $5M
    """
    step_down = max(best_given, 0.0) - max(best_received, 0.0)
    return ACCEPT_MARGIN + BEST_PLAYER_PREMIUM * max(step_down, 0.0)


def is_star(player: PlayerInputs) -> bool:
    """Is he a star, now or by the end of his next few seasons?"""
    return max(player.skills) >= STAR_PIE


def needed_back(player: PlayerInputs) -> str | None:
    """What has to come back for this player: "star", "player" (not a pick) or None (anything)."""
    if is_star(player) and player.age < PRIME_ENDS:
        return "star"
    return "player" if player.age <= YOUNG_CORE_AGE else None


def can_replace(asset: PlayerInputs | PickInputs, needed: str | None) -> bool:
    """Can this count as the best thing a team gets back? needed is from needed_back()."""
    if needed is None:
        return True
    return isinstance(asset, PlayerInputs) and (needed == "player" or is_star(asset))


def new_player_extra(player: PlayerInputs, value: float) -> float:
    """The extra a team wants to move a player it just drafted or took on a big contract for.

    just_joined says who counts (see player_data.py): since the summer, and $10M+ a year.

    It just chose him and his contract, so it isn't ready to give up on him: one more
    year of his salary, averaged over the seasons after this one. (A player who just signed
    an extension still earns his old salary this season.) A player whose deal ends this season was never a long-term plan.
    Without this, Cleveland threw in Peyton Watson four months after giving him $88M.
    The size is judgment.

    value is what he's worth to the team. Nobody fights to keep a player who's worth less
    than nothing to them. Without this, Chicago wanted $10M more to give up Buddy Hield,
    whose contract it would be glad to lose.

    Examples:
        Watson, $88M over 4 seasons          -> $22.5M
        Podziemski, $110M extension           -> $22M
        a veteran on a one-year deal         -> 0
        Hield, worth -$8M to Chicago         -> 0
    """
    return salary_after_this_season(player.salaries) if player.just_joined and value > 0 else 0.0


def extra_players_cost(gives: int, gets: int) -> float:
    """The extra a team wants for taking back more players than it sends.

    Example: sends 1 player, gets 3 -> 2 * $2M = $4M
    """
    return EXTRA_PLAYER_COST * max(gets - gives, 0)


@dataclass
class PlayerValue:
    """One player or draft pick in a trade, and what it's worth to the team judging it."""

    name: str
    value: float  # dollars, from player_value(), pick_value() or pick_cost()


@dataclass
class TeamVerdict:
    """One team's view of a trade: the numbers the AI GM will explain."""

    team: str  # abbreviation, e.g. "GSW"
    gets: list[PlayerValue]
    gives: list[PlayerValue]
    net: float  # total value of gets - total value of gives
    accepts: bool  # net >= needs
    needs: float = ACCEPT_MARGIN  # from net_needed(), plus new_player_extra() and extra_players_cost()
    best_given: str | None = None  # the player it wants extra for, if any
    needed_back: str | None = None  # what had to come back for best_given: "star", "player" or None (anything)
    just_joined: list[str] = field(default_factory=list)  # players it just got, so it wants extra for them too
    crowding: float = 0.0  # from extra_players_cost(), already part of needs


def judge_side(
    team: TeamProfile,
    incoming: list[PlayerInputs],
    outgoing: list[PlayerInputs],
    today: date,
    picks_in: Sequence[PickInputs] = (),
    picks_out: Sequence[PickInputs] = (),
) -> TeamVerdict:
    """How one team sees a trade: what it gets (incoming) vs. gives (outgoing).

    Example: a team gives away a player worth +$100M to it and gets nothing back:
        net = 0 - 100M = -$100M  ->  accepts = False
    """
    
    gets = [PlayerValue(p.name, player_value(p, team, today)) for p in incoming]
    gets += [PlayerValue(p.name, pick_value(p, team)) for p in picks_in]

    gives = [PlayerValue(p.name, player_value(p, team, today)) for p in outgoing]
    # before the picks are added: players only
    best_player, best = max(
        zip(outgoing, gives), key=lambda pair: pair[1].value, default=(None, PlayerValue("", 0.0))
    )
    needed = needed_back(best_player) if best_player else None
    replacements = [pv for asset, pv in zip((*incoming, *picks_in), gets) if can_replace(asset, needed)]
    extras = [(p.name, new_player_extra(p, pv.value)) for p, pv in zip(outgoing, gives)]
    gives += [PlayerValue(p.name, pick_cost(p, team)) for p in picks_out]

    net = sum(pv.value for pv in gets) - sum(pv.value for pv in gives)
    usual = net_needed(best.value, max((pv.value for pv in replacements), default=0.0))
    crowding = extra_players_cost(len(outgoing), len(incoming))
    needs = usual + sum(extra for _, extra in extras) + crowding

    return TeamVerdict (
       team=team.abbreviation,
       gets=gets,
       gives=gives,
       net=net,
       accepts=net >= needs,
       needs=needs,
       best_given=best.name if usual > ACCEPT_MARGIN else None,
       needed_back=needed,
       just_joined=[name for name, extra in extras if extra > 0],
       crowding=crowding,
    )



def judge_trade(
    team_a: TeamProfile,
    a_sends: list[PlayerInputs],
    team_b: TeamProfile,
    b_sends: list[PlayerInputs],
    today: date,
    a_picks: Sequence[PickInputs] = (),
    b_picks: Sequence[PickInputs] = (),
) -> tuple[TeamVerdict, TeamVerdict]:
    """Both teams' verdicts. Team A gets what B sends, and B gets what A sends."""
    return (
        judge_side(team_a, incoming=b_sends, outgoing=a_sends, today=today, picks_in=b_picks, picks_out=a_picks),
        judge_side(team_b, incoming=a_sends, outgoing=b_sends, today=today, picks_in=a_picks, picks_out=b_picks),
    )
