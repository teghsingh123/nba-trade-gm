"""Read everything the value model needs from the database, as plain data.

The valuation package never touches the database; this module is the bridge.
"""

from collections import defaultdict
from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import Contract, DraftPick, Injury, PickTerms, Player, PlayerSeasonStats, Team, TeamDirection
from app.valuation.aging import FLOOR_SKILL, age_in_season, project_skill
from app.valuation.availability import availability_by_season, durability, expected_games_share
from app.valuation.contract_signal import (
    average_salary,
    is_big_contract,
    just_extended,
    on_rookie_deal,
    second_round_veteran,
    skill_with_contract,
    will_be_restricted,
)
from app.valuation.draft_signal import starting_guess, starting_role
from app.valuation.injury_severity import CurrentInjury, after_effects
from app.valuation.picks import NEXT_DRAFT, PickInputs, expected_value, predicted_positions, ranked_chances, spot_chances
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON, SeasonLine, minutes_share, skill_rating
from app.valuation.team_lens import LOYALTY_YEARS, TeamProfile
from app.valuation.value import on_court_value

SEASONS = 6  # contracts in the data run through 2031-32
SUMMER_START = date(CURRENT_SEASON, 6, 15)  # signings and trades from here on are this season's plan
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


def just_joined(
    joined_on: date | None,
    draft_year: int | None,
    draft_pick: int | None,
    salaries: dict[int, int],
    new_deal: str | None = None,
) -> bool:
    """Did his team commit to him since the summer?

    Either it drafted him, or it signed, extended or traded for him on a big contract.
    """
    if draft_year == CURRENT_SEASON and draft_pick is not None:
        return True
    is_new = new_deal is not None or (joined_on is not None and joined_on >= SUMMER_START)
    return is_big_contract(salaries) and (is_new or just_extended(draft_year, draft_pick, salaries))


def load_players(session: Session, today: date) -> dict[int, PlayerInputs]:
    """Every rostered player, keyed by nba_player_id."""
    lines = defaultdict(list)
    for s in session.scalars(select(PlayerSeasonStats)):
        lines[s.nba_player_id].append(season_line(s))
    # Games in each season so far: the most anyone has played (82 for a finished season).
    season_games = defaultdict(int)
    for line in (line for player_lines in lines.values() for line in player_lines):
        season_games[line.season] = max(season_games[line.season], line.games_played)
    salaries, guaranteed, options = defaultdict(dict), defaultdict(dict), defaultdict(dict)
    for c in session.scalars(select(Contract)):
        salaries[c.nba_player_id][c.season] = c.salary
        if c.guaranteed is not None:
            guaranteed[c.nba_player_id][c.season] = c.guaranteed
        if c.option_type is not None:
            options[c.nba_player_id][c.season] = c.option_type
    injuries = {
        i.nba_player_id: CurrentInjury(i.injury_type, i.expected_return_date)
        for i in session.scalars(select(Injury).where(Injury.actual_return_date.is_(None)))
    }

    result = {}
    for p in session.scalars(select(Player)):
        age = age_in_season(p.birth_date, CURRENT_SEASON) if p.birth_date else DEFAULT_AGE
        injury = injuries.get(p.nba_player_id)
        if injury and injury.expected_return is None:
            healthy = [0.0] * SEASONS  # nobody knows if he'll be back, so don't count on any games
        else:
            healthy = availability_by_season(injury.expected_return if injury else None, today, SEASONS)
        games_share = expected_games_share(lines[p.nba_player_id], season_games, age, SEASONS)
        stats_skill = skill_rating(lines[p.nba_player_id], *starting_guess(p.draft_year, p.draft_pick), age)
        role = minutes_share(lines[p.nba_player_id], *starting_role(p.draft_year, p.draft_pick))
        # Only signed players get a banned_until from the day they joined (see load_players.py).
        signed_here = p.banned_until is not None and p.joined_on is not None and p.joined_on >= SUMMER_START
        rookie_extension = just_extended(p.draft_year, p.draft_pick, salaries[p.nba_player_id])
        skill = skill_with_contract(
            stats_skill,
            salaries[p.nba_player_id],
            role,
            on_rookie_deal(p.draft_year),
            signed_here or p.new_deal == "re-signed",
            second_round_veteran(p.draft_year, p.draft_pick),
            rookie_extension or p.new_deal == "extended",
        )
        skills = project_skill(skill, age, SEASONS)
        availability = [h * g for h, g in zip(healthy, games_share)]
        if injury:
            effects = after_effects(injury, today, SEASONS)
            availability = [a * games for a, (games, _) in zip(availability, effects)]
            skills = [max(s - lost, FLOOR_SKILL) for s, (_, lost) in zip(skills, effects)]
        result[p.nba_player_id] = PlayerInputs(
            nba_player_id=p.nba_player_id,
            name=p.name,
            nba_team_id=p.nba_team_id,
            age=age,
            skills=skills,
            availability=availability,
            salaries=salaries[p.nba_player_id],
            guaranteed=guaranteed[p.nba_player_id],
            options=options[p.nba_player_id],
            minutes_share=role,
            restricted=will_be_restricted(p.draft_year, p.draft_pick, salaries[p.nba_player_id]),
            position=p.position,
            durability=durability(lines[p.nba_player_id], season_games),
            just_joined=just_joined(p.joined_on, p.draft_year, p.draft_pick, salaries[p.nba_player_id], p.new_deal),
            injury=injury,
            matching_salary=average_salary(salaries[p.nba_player_id]) if rookie_extension else None,
            # Dates that have passed don't matter anymore.
            banned_until=p.banned_until if p.banned_until and p.banned_until > today else None,
            alone_until=p.alone_until if p.alone_until and p.alone_until > today else None,
        )
    return result


def years_with_team(joined_on: date | None, draft_year: int | None) -> int:
    """Full seasons he's already played for his team, or 0 if we don't know.

    joined_on is None for players still on the team that drafted them.
    Example: Draymond Green, drafted in 2012 and never left -> 14
    """
    if joined_on is None:
        return CURRENT_SEASON - draft_year if draft_year is not None else 0
    first_season = joined_on.year if joined_on.month >= SUMMER_START.month else joined_on.year - 1
    return CURRENT_SEASON - first_season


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
    long_time = defaultdict(set)
    for p in session.scalars(select(Player).where(Player.nba_team_id.is_not(None))):
        if years_with_team(p.joined_on, p.draft_year) >= LOYALTY_YEARS:
            long_time[p.nba_team_id].add(p.nba_player_id)
    return {
        t.nba_team_id: TeamProfile(
            t.abbreviation,
            t.direction,
            t.cutting_salary,
            t.star_hunting,
            payroll=int(payrolls.get(t.nba_team_id, 0)) + t.dead_money,
            wins=t.wins,
            losses=t.losses,
            long_time=frozenset(long_time[t.nba_team_id]),
        )
        for t in session.scalars(select(Team))
    }


TANKING_STRENGTH = 0.5  # a tanking team rests its good players, so count only half its roster's strength


def roster_strength(
    players: dict[int, PlayerInputs], teams: dict[int, TeamProfile], years_ahead: int = 0
) -> dict[int, float]:
    """{team id: the total on-court value of its players over a normal season}.

    Uses next season's availability, so one injury today doesn't move a 2029 pick.

    For a later draft, everyone is that many years older: today's roster, but with Stephen
    Curry at 41. We can't guess who leaves or arrives, and picks.py trusts these guesses
    less each year.
    """
    then = min(years_ahead, SEASONS - 1)  # skills are only projected this far
    strength = {tid: 0.0 for tid in teams}
    for p in players.values():
        if p.nba_team_id is not None:
            strength[p.nba_team_id] += on_court_value(p.skills[then], p.availability[max(then, 1)], p.minutes_share)
    for tid, team in teams.items():
        if team.direction is TeamDirection.TANKING:
            strength[tid] *= TANKING_STRENGTH
    return strength


def load_picks(
    session: Session, players: dict[int, PlayerInputs], teams: dict[int, TeamProfile]
) -> dict[int, PickInputs]:
    """Every future draft pick, keyed by pick_id."""
    rows = session.scalars(select(DraftPick).order_by(DraftPick.draft_year, DraftPick.round, DraftPick.pick_id)).all()
    positions = {
        year: predicted_positions(year, roster_strength(players, teams, year - NEXT_DRAFT), teams)
        for year in {p.draft_year for p in rows}
    }

    def chances(p: DraftPick, team_id: int) -> list[float]:
        return spot_chances(p.draft_year, p.round, positions[p.draft_year][team_id], teams[team_id].abbreviation)

    def all_chances(p: DraftPick) -> list[float]:
        if p.pool_rank is not None:
            return ranked_chances([chances(p, tid) for tid in p.pool_team_ids], p.pool_rank)
        return chances(p, p.original_team_id)

    def guaranteed_to(p: DraftPick) -> str | None:
        """Which team is sure to end up with a pick from this slot?"""
        if p.terms is PickTerms.CLEAN:
            return teams[p.owner_team_id].abbreviation
        if p.terms is PickTerms.SWAP or p.owner_team_id == p.original_team_id:
            return teams[p.original_team_id].abbreviation  # a swap still leaves them the other team's pick
        return None

    spots = {p.pick_id: all_chances(p) for p in rows}
    return {
        p.pick_id: PickInputs(
            pick_id=p.pick_id,
            draft_year=p.draft_year,
            round=p.round,
            original_team=None if p.original_team_id is None else teams[p.original_team_id].abbreviation,
            owner_team_id=p.owner_team_id,
            tradable=p.terms is PickTerms.CLEAN,
            guaranteed_to=guaranteed_to(p),
            market_value=expected_value(spots[p.pick_id], p.round),
            chances=spots[p.pick_id],
            note=p.note,
            pool=tuple(teams[tid].abbreviation for tid in p.pool_team_ids or []),
            pool_rank=p.pool_rank,
        )
        for p in rows
    }
