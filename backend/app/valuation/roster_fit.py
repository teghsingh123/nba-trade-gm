"""Roster fit: does this team need another player at his position?

A new player's minutes come from someone. On a team full of good guards, a new guard
mostly replaces minutes that were already going well. On a team with nobody at his
position, he replaces almost nothing, so he helps more.

For each team and position (G, F, C) we hand out the minutes, best player first, with
him and without him. The play lost by whoever sits is what it costs to play him there.
Some cost is normal, so only the difference from the average team counts:

    fit = average cost over all 30 teams - cost on this team

    above 0 = this team needs his position, below 0 = it's crowded

A team's own players work the same way: a guard is easier to give up when good guards
are behind him, and harder when nobody is.
"""

from collections import defaultdict
from dataclasses import dataclass

from app.valuation.player import PlayerInputs
from app.valuation.skill import STARTER_MINUTES
from app.valuation.team_lens import TeamProfile
from app.valuation.value import on_court_value

TEAM_MINUTES = 240  # 5 players on the court for 48 minutes


@dataclass
class Shift:
    """One player's minutes at one position."""

    nba_player_id: int
    per_minute: float  # value of a minute of his play, in dollars over a full season
    minutes: float


def shifts(player: PlayerInputs) -> dict[str, Shift]:
    """{position: his minutes there}. A "G-F" splits his minutes evenly.

    Minutes are counted after the games he'll miss, so an injured player leaves a hole.
    """
    minutes = player.minutes_share * STARTER_MINUTES * player.availability[0]
    if not player.position or minutes <= 0:
        return {}
    spots = player.position.split("-")
    per_minute = on_court_value(player.skills[0], player.availability[0], player.minutes_share) / minutes
    return {spot: Shift(player.nba_player_id, per_minute, minutes / len(spots)) for spot in spots}


def play_value(group: list[Shift], minutes_to_fill: float) -> float:
    """What a position gives the team when the best players get their minutes first.

    Example, 48 minutes to fill: 30 minutes at $2M each, then 30 at $1M each
        -> 30 * 2M + 18 * 1M = $78M
    """
    total = 0.0
    for shift in sorted(group, key=lambda s: s.per_minute, reverse=True):
        played = min(shift.minutes, minutes_to_fill)
        total += played * shift.per_minute
        minutes_to_fill -= played
        if minutes_to_fill <= 0:
            break
    return total


def cost_to_play(mine: dict[str, Shift], roster: dict[str, list[Shift]], normal: dict[str, float]) -> float:
    """How much of his play the team loses because other players sit."""
    cost = 0.0
    for spot, shift in mine.items():
        others = [s for s in roster[spot] if s.nba_player_id != shift.nba_player_id]
        added = play_value([*others, shift], normal[spot]) - play_value(others, normal[spot])
        cost += shift.minutes * shift.per_minute - added
    return cost


def set_roster_fit(players: dict[int, PlayerInputs], teams: dict[int, TeamProfile]) -> None:
    """Fill in every team's `fit`: {player id: dollars this season above or below normal}."""
    all_shifts = {pid: shifts(p) for pid, p in players.items()}
    rosters = {tid: defaultdict(list) for tid in teams}
    totals = defaultdict(float)
    for pid, player in players.items():
        if player.nba_team_id in rosters:
            for spot, shift in all_shifts[pid].items():
                rosters[player.nba_team_id][spot].append(shift)
                totals[spot] += shift.minutes
    # How many of a team's 240 minutes go to each position, on average around the league.
    league_minutes = sum(totals.values())
    normal = defaultdict(float, {spot: TEAM_MINUTES * m / league_minutes for spot, m in totals.items()})

    for pid, mine in all_shifts.items():
        if not mine or not players[pid].salaries:
            continue
        costs = {tid: cost_to_play(mine, rosters[tid], normal) for tid in teams}
        average = sum(costs.values()) / len(costs)
        for tid, cost in costs.items():
            teams[tid].fit[pid] = average - cost
