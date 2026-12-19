"""Judge a trade: does each team come out ahead, through its own lens?

For each team:

    net = value of the players it gets  -  value of the players it gives

both measured with value_to_team() for THAT team. A team accepts only if its
net is at least ACCEPT_MARGIN: real GMs don't take a dead-even deal, since
every trade has risk and hassle.

The same trade can be a yes for one team and a no for the other, or a yes for
both: a contender and a rebuilder can both win a trade, because they care
about different seasons. That's what makes trades happen in real life.
"""

from dataclasses import dataclass
from datetime import date

from app.valuation.player import PlayerInputs
from app.valuation.team_lens import TeamProfile, value_to_team

ACCEPT_MARGIN = 5_000_000  # a team needs to gain at least $5M of value to say yes


@dataclass
class PlayerValue:
    """One player in a trade and what he's worth to the team judging it."""

    name: str
    value: float  # dollars, from value_to_team()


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
) -> TeamVerdict:
    """How one team sees a trade: what it gets (incoming) vs. gives (outgoing).

    Example: an all_in team (GSW) gives away Stephen Curry (worth +$13.9M to
    GSW) and gets nothing back:
        net = 0 - 13.9M = -$13.9M  ->  accepts = False
    """
    
    gets = [PlayerValue(p.name, value_to_team(p.skills, p.availability, p.salaries, today, team)) for p in incoming]

    gives = [PlayerValue(p.name, value_to_team(p.skills, p.availability, p.salaries, today, team)) for p in outgoing]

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
) -> tuple[TeamVerdict, TeamVerdict]:
    """Both teams' verdicts. Team A gets what B sends, and B gets what A sends."""
    return (
        judge_side(team_a, incoming=b_sends, outgoing=a_sends, today=today),
        judge_side(team_b, incoming=a_sends, outgoing=b_sends, today=today),
    )
