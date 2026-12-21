"""What does a player's contract say about how good he is?

Our stats miss things: guarding the other team's best player, setting screens,
being where he should be. Toumani Camara's stats look like a bench player's, but
Portland plays him 33 minutes a night and gave him four years. The people who
watch him every day know something the stats don't.

Checked on 103 players with 3+ seasons on their deals: this season's salary
predicts who coaches trust with minutes better than our stats do (correlation
0.62 against 0.55), and using both is best.

So when the contract says a player is better than his stats do, his skill moves
part of the way up. How far depends on the seasons left: a long deal was signed
recently, while a deal about to end was signed years ago, when he was younger.
It never moves down: cheap deals are usually rookie deals or old bargains, not a
sign that the player is bad.
"""

from app.valuation.skill import CURRENT_SEASON
from app.valuation.value import CAP_GROWTH, DOLLARS_PER_PIE, REPLACEMENT_PIE, STAR_POWER

TRUST_PER_EXTRA_SEASON = 0.25  # 1 season left: 0, 2: 0.25, 3: 0.5, 4 or more: 0.75
MAX_TRUST = 0.75
# Teams sign a player expecting a starter's minutes and the usual missed games.
# If he plays less than that, his minutes_share still lowers his value.
EXPECTED_PLAYING_TIME = 0.9 * 0.76


def skill_paid_for(salary: float) -> float:
    """The skill that is worth this salary: on_court_value() run backwards.

    Examples: $10M -> 0.095, $18M -> 0.113, $50M -> 0.163
    """
    return REPLACEMENT_PIE + (salary / (DOLLARS_PER_PIE * EXPECTED_PLAYING_TIME)) ** (1 / STAR_POWER)


def skill_with_contract(skill: float, salaries: dict[int, int]) -> float:
    """The stats skill, moved toward what his contract says when that's higher.

    Example: Camara, stats 0.076, $18.1M a year with 4 seasons left
        -> 0.076 + 0.75 * (0.113 - 0.076) = 0.104
    """
    if not salaries:
        return skill
    # Use his best-paid season, in today's money: an extension he already signed
    # may only start next year (Cason Wallace is still on his rookie salary).
    best_salary = max(pay / CAP_GROWTH ** (season - CURRENT_SEASON) for season, pay in salaries.items())
    trust = min(TRUST_PER_EXTRA_SEASON * (len(salaries) - 1), MAX_TRUST)
    return skill + trust * max(skill_paid_for(best_salary) - skill, 0.0)
