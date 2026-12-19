"""Put it together: what is a player worth to a team, season by season, in dollars?

For each season of his contract:

    on-court value = how much better than a replacement he is, in dollars,
                     times how much of the season he's available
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
# 1.0 would be a straight line; 2.0 made Jokic worth $160M a season.
STAR_POWER = 1.5

# Dollars per season for (PIE above replacement) ** STAR_POWER.
# Scaled so the league's total value equals its total 2026-27 payroll.
# With these numbers: an average player (~0.10) is worth ~$13M, a solid
# starter (~0.12) ~$29M, Curry ~$61M and Jokic ~$105M a season.
# Starting guesses, like the age curve: test them against real trades later.
DOLLARS_PER_PIE = 2_549_000_000


def season_fraction_left(season: int, today: date) -> float:
    """How much of a season is still to be played: 1.0 for future seasons."""
    start, end = season_dates(season)
    if today <= start:
        return 1.0
    if today >= end:
        return 0.0
    return (end - today).days / (end - start).days


def season_surplus(skill: float, available: float, salary: int, fraction_left: float) -> float:
    """A player's surplus value for one season, in dollars.

    skill          projected PIE for that season (from project_skill)
    available      fraction of the season he's healthy (from availability_by_season)
    salary         his salary that season, in dollars
    fraction_left  how much of the season is left (from season_fraction_left)

    Examples:
        skill 0.20, fully available, $50M salary, whole season left
            -> (0.13 ** 1.5 * 2549M) * 1.0 - 50M = 119.5M - 50M = +69.5M
        skill 0.05 (below replacement), $10M salary, whole season left
            -> 0 - 10M = -10M   (below replacement counts as 0, not negative)
        same first player, but half the season left
            -> +34.7M
    """
    return (on_court_value(skill, available) - salary) * fraction_left


def on_court_value(skill: float, available: float) -> float:
    """What a player's play is worth over a full season, in dollars (before salary)."""
    diff = max(skill - REPLACEMENT_PIE, 0.0)
    return diff ** STAR_POWER * DOLLARS_PER_PIE * available


def surplus_by_season(
    skills: list[float],
    availability: list[float],
    salaries: dict[int, int],
    today: date,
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
        result[season] = season_surplus(skill, available, salaries[season], fraction_left)
    return result
