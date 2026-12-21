"""Judge a trade: does each team come out ahead, through its own lens?

For each team:

    net = value of what it gets  -  value of what it gives   (players and draft picks)

both measured with player_value() and pick_value() for THAT team. A team accepts only if its
net is at least ACCEPT_MARGIN: real GMs don't take a dead-even deal, since
every trade has risk and hassle.

The same trade can be a yes for one team and a no for the other, or a yes for
both: a contender and a rebuilder can both win a trade, because they care
about different seasons. That's what makes trades happen in real life.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date

from app.valuation.picks import PickInputs, pick_value
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import TeamProfile, player_value

ACCEPT_MARGIN = 5_000_000  # a team needs to gain at least $5M of value to say yes


@dataclass
class PlayerValue:
    """One player or draft pick in a trade, and what it's worth to the team judging it."""

    name: str
    value: float  # dollars, from player_value() or pick_value()


@dataclass
class TeamVerdict:
    """One team's view of a trade: the numbers the AI GM will explain."""

    team: str  # abbreviation, e.g. "GSW"
    gets: list[PlayerValue]
    gives: list[PlayerValue]
    net: float  # total value of gets - total value of gives
    accepts: bool  # net >= ACCEPT_MARGIN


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
    gives += [PlayerValue(p.name, pick_value(p, team)) for p in picks_out]

    net = sum(pv.value for pv in gets) - sum(pv.value for pv in gives)

    return TeamVerdict (
       team=team.abbreviation,
       gets=gets,
       gives=gives,
       net=net,
       accepts = net >= ACCEPT_MARGIN 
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
