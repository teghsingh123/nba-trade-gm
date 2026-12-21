"""Read everything the value model needs from the database, as plain data.

The valuation package never touches the database; this module is the bridge.
"""

from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Contract, Injury, Player, PlayerSeasonStats, Team
from app.valuation.aging import age_in_season, project_skill
from app.valuation.availability import availability_by_season, expected_games_share
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON, SeasonLine, minutes_share, skill_rating
from app.valuation.team_lens import TeamProfile

SEASONS = 6  # contracts in the data run through 2031-32
DEFAULT_AGE = 27  # for the rare player with no birth date


def season_line(s: PlayerSeasonStats) -> SeasonLine:
    """One database stats row -> the plain data the skill rating uses."""
    return SeasonLine(
        season=s.season,
        games_played=s.games_played,
        minutes_per_game=s.minutes_per_game,
        pie=s.pie,
        usage=s.usage,
        true_shooting=s.true_shooting,
        deflections=s.deflections,
        shot_defense=s.shot_defense,
        on_off_defense=s.on_off_defense,
        on_off_offense=s.on_off_offense,
    )


def load_players(session: Session, today: date) -> dict[int, PlayerInputs]:
    """Every rostered player, keyed by nba_player_id."""
    lines = defaultdict(list)
    for s in session.scalars(select(PlayerSeasonStats)):
        lines[s.nba_player_id].append(season_line(s))
    # Games in each season so far: the most anyone has played (82 for a finished season).
    season_games = defaultdict(int)
    for line in (line for player_lines in lines.values() for line in player_lines):
        season_games[line.season] = max(season_games[line.season], line.games_played)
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
        healthy = availability_by_season(injury_return.get(p.nba_player_id), today, SEASONS)
        games_share = expected_games_share(lines[p.nba_player_id], season_games, age, SEASONS)
        result[p.nba_player_id] = PlayerInputs(
            nba_player_id=p.nba_player_id,
            name=p.name,
            nba_team_id=p.nba_team_id,
            age=age,
            skills=project_skill(skill_rating(lines[p.nba_player_id]), age, SEASONS),
            availability=[h * g for h, g in zip(healthy, games_share)],
            salaries=salaries[p.nba_player_id],
            minutes_share=minutes_share(lines[p.nba_player_id]),
        )
    return result


def load_teams(session: Session) -> dict[int, TeamProfile]:
    """All 30 teams, keyed by nba_team_id."""
    # SQL adds up each team's salaries for us: GROUP BY makes one row per team.
    rows = session.execute(
        select(Player.nba_team_id, func.sum(Contract.salary))
        .join(Contract, Contract.nba_player_id == Player.nba_player_id)
        .where(Contract.season == CURRENT_SEASON, Player.nba_team_id.is_not(None))
        .group_by(Player.nba_team_id)
    )
    payrolls = {team_id: total for team_id, total in rows}
    return {
        t.nba_team_id: TeamProfile(
            t.abbreviation, t.direction, t.cutting_salary, t.star_hunting, payroll=int(payrolls.get(t.nba_team_id, 0))
        )
        for t in session.scalars(select(Team))
    }
