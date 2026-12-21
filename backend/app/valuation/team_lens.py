"""The team lens: what is a player worth to THIS team?

One formula, 30 different answers. Every team sees the same player (same
skill, injuries and contract); teams differ in which seasons they care about:

    value to team = sum over his contract seasons of
                    (season weight * on-court value  -  cost weight * salary)
                    * fraction of the season left

- Season weights come from the team's direction. A contender weights this
  season heavily; a tanking team barely cares about it and wants 2029.
- Salary is NOT weighted by season: money spent is money spent, whatever
  the team's plans. Every team counts it at SALARY_WEIGHT, and a
  cutting_salary team counts it extra.
- A star_hunting team pays a bit extra for stars.
"""

from dataclasses import dataclass
from datetime import date

from app.models import TeamDirection
from app.valuation.player import PlayerInputs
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

# A dollar of salary hurts less than a dollar of play helps. Most teams are over
# the salary cap, so dumping a star's $57M doesn't let them go buy another star.
# At 1.0 the model gave Booker and Mitchell away for free. cap-lab found the same
# when it fitted its weights to real trades: teams care much less about money.
SALARY_WEIGHT = 0.7
CUTTING_SALARY_COST = 1.4  # a cutting_salary team feels each dollar 1.4 times as much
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
        return SALARY_WEIGHT * (CUTTING_SALARY_COST if self.cutting_salary else 1.0)


def team_on_court_value(
    skill: float, available: float, team: TeamProfile, minutes_share: float = 1.0, years_ahead: int = 0
) -> float:
    """on_court_value, plus the star_hunting bonus when it applies."""
    value = on_court_value(skill, available, minutes_share, years_ahead)
    if team.star_hunting and skill >= STAR_PIE:
        value *= STAR_HUNTING_BONUS
    return value


def value_to_team(
    skills: list[float],
    availability: list[float],
    salaries: dict[int, int],
    today: date,
    team: TeamProfile,
    minutes_share: float = 1.0,
) -> float:
    """A player's total value to one team, in dollars (the formula at the top).

    skills and availability are lists starting at CURRENT_SEASON; salaries is
    {season: salary}. Like surplus_by_season(), skip seasons with no contract.

    Example, today = Oct 1 (before the season, so fraction left = 1.0),
    one season: skill 0.20, fully available, $50M salary:
        on-court value = $127.5M
        contending team (weight 1.5):  1.5 * 127.5M - 0.7 * 50M = +$156M
        tanking team    (weight 0.1):  0.1 * 127.5M - 0.7 * 50M = -$22M
    """
    total = 0.0

    for i, (skill, available) in enumerate(zip(skills, availability)):
        season = CURRENT_SEASON + i
        if season not in salaries:
            continue

        weight = SEASON_WEIGHTS[team.direction][i]
        on_court = team_on_court_value(skill, available, team, minutes_share, i)
        cost = salaries[season] * team.cost_weight
        fraction_left = season_fraction_left(season, today)

        total = total + (weight * on_court - cost) * fraction_left

    return total


# Two typical buyers: one that wants to win now, one that wants the future.
BUYERS = [
    TeamProfile("NOW", TeamDirection.BUYING),
    TeamProfile("FUT", TeamDirection.REBUILDING),
]
RESALE_SHARE = 0.5  # the share of the market price a GM can count on getting (cap-lab uses half too)


def player_value(player: PlayerInputs, team: TeamProfile, today: date) -> float:
    """What a player is worth to a team in a trade: the number judge_trade() uses.

    Usually that's value_to_team(). But a team that has no use for him can still
    trade him to a team that does, so he's never worth less than RESALE_SHARE of
    what a typical buyer would pay.

    Example: Lauri Markkanen on tanking Utah. On the court he doesn't help them,
    so value_to_team() is negative. Without resale value Utah would give him away.

    A bad contract has no buyer, so it stays negative.
    """

    def value_for(t: TeamProfile) -> float:
        return value_to_team(
            player.skills, player.availability, player.salaries, today, t, player.minutes_share
        )

    own = value_for(team)
    market = max(value_for(buyer) for buyer in BUYERS)
    if market <= 0:
        return own
    return max(own, RESALE_SHARE * market)
