"""Put it together: what is a player worth to a team, season by season, in dollars?

For each season of his contract:

    on-court value = how much better than a replacement he is, in dollars,
                     times his share of a starter's minutes,
                     times how much of the season he's available,
                     growing each year with the salary cap
    surplus        = on-court value - his salary
    ...then scaled by how much of the season is left (this season only).

Why dollars: salaries are already in dollars, so "is he worth his contract?"
becomes a subtraction. A cheap young player who plays well has a big surplus;
an injured player on a max contract has a big negative one.

"Replacement" is the kind of player any team can sign for the minimum at any
time. Being only that good is worth nothing in a trade.
"""

from datetime import date

from app.valuation.availability import season_dates
from app.valuation.skill import CURRENT_SEASON

REPLACEMENT_PIE = 0.07  # a minimum-salary end-of-bench player

# Star premium: value grows faster than skill at the top, because stars are
# rare and max contracts are capped (no team can buy another Jokic).
# 1.0 would be a straight line. At 1.5, two good role players still added up to a star.
STAR_POWER = 1.75

# Dollars per season for (PIE above replacement) ** STAR_POWER.
# Scaled so the league's total value equals its total 2026-27 payroll.
# With these numbers, a season from a solid starter (0.12, 31 minutes) is worth
# ~$22M, Curry ~$99M and Jokic or Gilgeous-Alexander ~$187M.
# Starting guesses, like the age curve: test them against real trades later.
DOLLARS_PER_PIE = 4_530_000_000

# The salary cap goes up about 6.7% a year ($165M now, $176M projected for
# 2027-28), so the same play is worth more dollars each year. Contracts already
# include their yearly raises; without this, every long contract looked terrible.
CAP_GROWTH = 1.067


def season_fraction_left(season: int, today: date) -> float:
    """How much of a season is still to be played: 1.0 for future seasons."""
    start, end = season_dates(season)
    if today <= start:
        return 1.0
    if today >= end:
        return 0.0
    return (end - today).days / (end - start).days


def season_surplus(
    skill: float, available: float, salary: int, fraction_left: float, minutes_share: float = 1.0, years_ahead: int = 0
) -> float:
    """A player's surplus value for one season, in dollars.

    skill          projected PIE for that season (from project_skill)
    available      fraction of the season he's healthy (from availability_by_season)
    salary         his salary that season, in dollars
    fraction_left  how much of the season is left (from season_fraction_left)
    minutes_share  his role, 1.0 = a starter's minutes (from skill.minutes_share)
    years_ahead    0 = this season, 1 = next season, ... (for cap growth)

    Examples:
        skill 0.20, fully available, $50M salary, whole season left
            -> (0.13 ** 1.75 * 4530M) * 1.0 - 50M = 127.5M - 50M = +77.5M
        skill 0.05 (below replacement), $10M salary, whole season left
            -> 0 - 10M = -10M   (below replacement counts as 0, not negative)
        same first player, but half the season left
            -> +38.7M
    """
    return (on_court_value(skill, available, minutes_share, years_ahead) - salary) * fraction_left


def on_court_value(skill: float, available: float, minutes_share: float = 1.0, years_ahead: int = 0) -> float:
    """What a player's play is worth over a full season, in dollars (before salary)."""
    diff = max(skill - REPLACEMENT_PIE, 0.0)
    return diff ** STAR_POWER * DOLLARS_PER_PIE * minutes_share * available * CAP_GROWTH ** years_ahead


def surplus_by_season(
    skills: list[float],
    availability: list[float],
    salaries: dict[int, int],
    today: date,
    minutes_share: float = 1.0,
) -> dict[int, float]:
    """Surplus for every season the player is under contract: {season: dollars}.

    skills and availability are lists starting at CURRENT_SEASON (as returned
    by project_skill and availability_by_season). salaries is {season: salary}
    from the contracts table. Seasons with no contract are left out: after his
    contract ends, a team doesn't control the player, so he adds no trade value.
    """
    result = {}
    for i, (skill, available) in enumerate(zip(skills, availability)):
        season = CURRENT_SEASON + i
        if season not in salaries:
            continue
        fraction_left = season_fraction_left(season, today)
        result[season] = season_surplus(skill, available, salaries[season], fraction_left, minutes_share, i)
    return result
