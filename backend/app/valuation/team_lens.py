"""The team lens: what is a player worth to THIS team?

One formula, 30 different answers. Every team sees the same player (same
skill, injuries and contract); teams differ in which seasons they care about:

    value to team = sum over his contract seasons of
                    (season weight * on-court value  -  cost weight * salary)
                    * fraction of the season left

- Season weights come from the team's direction. A contender weights this
  season heavily; a tanking team barely cares about it and wants 2029.
- Salary is NOT weighted by season: money spent is money spent, whatever
  the team's plans. A cutting_salary team counts every dollar extra.
- A star_hunting team pays a bit extra for stars.
"""

from dataclasses import dataclass
from datetime import date

from app.models import TeamDirection
from app.valuation.skill import CURRENT_SEASON
from app.valuation.value import on_court_value, season_fraction_left

# How much each team direction cares about on-court value in each season.
# Position 0 = this season (2026-27), 1 = next season, and so on.
# 1.0 = "a normal amount". Starting guesses: change them if they feel wrong.
SEASON_WEIGHTS = {
    TeamDirection.TANKING:    [0.1, 0.4, 0.8, 1.0, 1.0, 1.0],
    TeamDirection.REBUILDING: [0.3, 0.6, 0.9, 1.0, 1.0, 1.0],
    TeamDirection.SELLING:    [0.5, 0.8, 1.0, 1.0, 0.9, 0.9],
    TeamDirection.RETOOLING:  [0.8, 1.0, 1.0, 0.9, 0.8, 0.8],
    TeamDirection.BUYING:     [1.2, 1.0, 0.9, 0.8, 0.7, 0.7],
    TeamDirection.CONTENDING: [1.5, 1.2, 0.9, 0.7, 0.6, 0.5],
    TeamDirection.ALL_IN:     [2.0, 1.3, 0.8, 0.6, 0.5, 0.4],
}

CUTTING_SALARY_COST = 1.4  # a cutting_salary team feels each dollar as $1.40
STAR_PIE = 0.15  # projected skill that counts as a star
STAR_HUNTING_BONUS = 1.25  # a star_hunting team values a star's play 25% more


@dataclass
class TeamProfile:
    """What the lens needs to know about a team (plain data, no database)."""

    abbreviation: str
    direction: TeamDirection
    cutting_salary: bool = False
    star_hunting: bool = False

    @property
    def cost_weight(self) -> float:
        return CUTTING_SALARY_COST if self.cutting_salary else 1.0


def team_on_court_value(skill: float, available: float, team: TeamProfile) -> float:
    """on_court_value, plus the star_hunting bonus when it applies."""
    value = on_court_value(skill, available)
    if team.star_hunting and skill >= STAR_PIE:
        value *= STAR_HUNTING_BONUS
    return value


def value_to_team(
    skills: list[float],
    availability: list[float],
    salaries: dict[int, int],
    today: date,
    team: TeamProfile,
) -> float:
    """A player's total value to one team, in dollars (the formula at the top).

    skills and availability are lists starting at CURRENT_SEASON; salaries is
    {season: salary}. Like surplus_by_season(), skip seasons with no contract.

    Example, today = Oct 1 (before the season, so fraction left = 1.0),
    one season: skill 0.20, fully available, $50M salary:
        on-court value = $119.5M
        contending team (weight 1.5):  1.5 * 119.5M - 50M = +$129.2M
        tanking team    (weight 0.1):  0.1 * 119.5M - 50M = -$38.1M
    """
    total = 0.0

    for i, (skill, available) in enumerate(zip(skills, availability)):
        season = CURRENT_SEASON + i
        if season not in salaries:
            continue

        weight = SEASON_WEIGHTS[team.direction][i]
        on_court = team_on_court_value(skill, available, team)
        cost = salaries[season] * team.cost_weight
        fraction_left = season_fraction_left(season, today)

        total = total + (weight * on_court - cost) * fraction_left

    return total
