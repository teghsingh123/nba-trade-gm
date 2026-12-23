"""What is each team trying to do? Work it out from facts instead of typing it in.

Two questions decide it:

  1. How good is the team? (expected_win_rate: its record and its roster together)
  2. How old are its best players? (core_age)

              young core       in between              old core
    good      contending       contending              all in
    middle    retooling        buying (or retooling    all in
                               if it's losing)
    bad       rebuilding       selling                 selling

And a very bad team tanks, but only if it still has its own next first-round pick.
Losing on purpose for a pick that belongs to someone else makes no sense.

The cutoffs are judgment. scripts/load_directions.py saves the answer for each team.
"""

from collections.abc import Sequence
from statistics import mean, pstdev

from app.models import TeamDirection
from app.valuation.picks import WIN_RATE_SPREAD
from app.valuation.player import PlayerInputs
from app.valuation.value import on_court_value

# How far to trust the record: half after this many games, less before that. Early in
# a season a 5-1 start says little, so the roster decides.
RECORD_TRUST_GAMES = 30

GOOD = 0.60  # about 49 wins
STILL_IN_IT = 0.48  # below this, a team in the middle stops adding for this season
BAD = 0.42  # about 34 wins
VERY_BAD = 0.30  # about 25 wins

YOUNG_CORE = 26.0
OLD_CORE = 30.0


def core_age(roster: Sequence[PlayerInputs]) -> float:
    """The average age of a roster, counting the players who matter most the most.

    Each player counts by his minutes times his skill, so a bench player barely moves it.
    Example: Cameron Boozer (19) and Cedric Coward (23) make Memphis the youngest, at 24.6.
    """
    weights = [p.minutes_share * p.skills[0] for p in roster]
    if sum(weights) == 0:
        return (YOUNG_CORE + OLD_CORE) / 2  # nobody to go by, so neither young nor old
    return sum(w * p.age for w, p in zip(weights, roster)) / sum(weights)


def roster_value(roster: Sequence[PlayerInputs]) -> float:
    """What the players would be worth on the court over a normal season, in dollars.

    Uses next season's availability, so one injury today doesn't change a team's plans.
    """
    return sum(on_court_value(p.skills[0], p.availability[1], p.minutes_share) for p in roster)


def expected_win_rate(wins: int, losses: int, value: float, league_values: Sequence[float]) -> float:
    """How good is this team? Its record, mixed with what its roster suggests.

    Example: 12-17 (0.41) with a roster that suggests 0.58
        -> trust in the record = 29 / (29 + 30) = 0.49
        -> 0.49 * 0.41 + 0.51 * 0.58 = 0.50
    """
    spread = pstdev(league_values) or 1.0
    from_roster = 0.5 + WIN_RATE_SPREAD * (value - mean(league_values)) / spread
    games = wins + losses
    if games == 0:
        return from_roster
    trust = games / (games + RECORD_TRUST_GAMES)
    return trust * wins / games + (1 - trust) * from_roster


def team_direction(win_rate: float, age: float, has_own_next_first: bool) -> TeamDirection:
    """The table at the top, as code.

    Examples:
        0.82, 25 -> contending   (San Antonio)
        0.49, 25 -> retooling    (Memphis: winning, but too young to go for it now)
        0.49, 31 -> all in       (Golden State: Curry is 38, so it's now or never)
        0.35, 25 -> rebuilding   (Charlotte)
    """
    if win_rate < VERY_BAD and has_own_next_first:
        return TeamDirection.TANKING
    if win_rate < BAD:
        return TeamDirection.REBUILDING if age < YOUNG_CORE else TeamDirection.SELLING
    if age >= OLD_CORE:
        return TeamDirection.ALL_IN
    if win_rate >= GOOD:
        return TeamDirection.CONTENDING
    if age < YOUNG_CORE or win_rate < STILL_IN_IT:
        return TeamDirection.RETOOLING
    return TeamDirection.BUYING
