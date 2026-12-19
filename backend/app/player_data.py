"""Read everything the value model needs from the database, as plain data.

The valuation package never touches the database; this module is the bridge.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Contract, Injury, Player, PlayerSeasonStats, Team
from app.valuation.aging import age_in_season, project_skill
from app.valuation.availability import availability_by_season
from app.valuation.skill import CURRENT_SEASON, SeasonLine, skill_rating
from app.valuation.team_lens import TeamProfile

SEASONS = 6  # contracts in the data run through 2031-32
DEFAULT_AGE = 27  # for the rare player with no birth date


@dataclass
class PlayerInputs:
    """One player, ready for the value model."""

    nba_player_id: int
    name: str
    nba_team_id: int | None
    age: int
    skills: list[float]  # projected skill, one per season from CURRENT_SEASON
    availability: list[float]  # one per season from CURRENT_SEASON
    salaries: dict[int, int]  # {season: salary}; empty = no contract


def load_players(session: Session, today: date) -> dict[int, PlayerInputs]:
    """Every rostered player, keyed by nba_player_id."""
    lines = defaultdict(list)
    for s in session.scalars(select(PlayerSeasonStats)):
        lines[s.nba_player_id].append(SeasonLine(s.season, s.games_played, s.minutes_per_game, s.pie))
    salaries = defaultdict(dict)
    for c in session.scalars(select(Contract)):
        salaries[c.nba_player_id][c.season] = c.salary
    injury_return = {
        i.nba_player_id: i.expected_return_date
        for i in session.scalars(select(Injury).where(Injury.actual_return_date.is_(None)))
    }

    result = {}
    for p in session.scalars(select(Player)):
        age = age_in_season(p.birth_date, CURRENT_SEASON) if p.birth_date else DEFAULT_AGE
        result[p.nba_player_id] = PlayerInputs(
            nba_player_id=p.nba_player_id,
            name=p.name,
            nba_team_id=p.nba_team_id,
            age=age,
            skills=project_skill(skill_rating(lines[p.nba_player_id]), age, SEASONS),
            availability=availability_by_season(injury_return.get(p.nba_player_id), today, SEASONS),
            salaries=salaries[p.nba_player_id],
        )
    return result


def load_teams(session: Session) -> dict[int, TeamProfile]:
    """All 30 teams, keyed by nba_team_id."""
    return {
        t.nba_team_id: TeamProfile(t.abbreviation, t.direction, t.cutting_salary, t.star_hunting)
        for t in session.scalars(select(Team))
    }
