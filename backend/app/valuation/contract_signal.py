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
A cheap deal usually says nothing: it's a rookie deal, or an old bargain, or a max
contract that can't go higher. The exception is a veteran who is cheap AND plays
less than a full-time starter's minutes, even if he starts. Every team could have
paid him more, and his coach could play him more. Ty Jerome's stats look like a
star's, but he makes $9M a year, so no GM would trade a star's price for him.

Checked on 122 veterans under 30 minutes a game: teams paid the best-rated ones far
less than their stats suggest (rated about 0.15, paid like 0.09 to 0.11), and counting
that predicted their next season's minutes better. The effect was clear for bench
players and weaker for starters. It did NOT predict how the team played with them on
the court. So this is about what GMs will pay, not proof that they're worse players.
"""

from app.valuation.skill import CURRENT_SEASON, STARTER_MINUTES
from app.valuation.value import CAP_GROWTH, DOLLARS_PER_PIE, REPLACEMENT_PIE, STAR_POWER

# It was 0.75 at most, and New Orleans gave up Herb Jones, a top defender signed through
# 2029-30, just to be rid of him. How far to go is judgment: at 0.9 the model agreed with
# fewer of the trade verdicts we check against.
MAX_TRUST = 0.85
TRUST_PER_EXTRA_SEASON = MAX_TRUST / 3  # 1 season left: 0, 2: 0.28, 3: 0.57, 4 or more: 0.85
# Teams sign a player expecting a starter's minutes and the usual missed games.
# If he plays less than that, his minutes_share still lowers his value.
EXPECTED_PLAYING_TIME = 0.9 * 0.76

# For cheap veterans with limited minutes: how far to move down toward what they're paid.
# Teams paid players like this even less than our stats at half strength said, and in past
# seasons the ones playing 24 to 28 minutes gave only 56% of the value we expected two
# years later. That's only 19 players, so the exact strength is judgment. It was 0.75 with
# full effect at 18 minutes, and Golden State paid a first-round pick for Tre Jones
# ($8M, 23 minutes), who would really cost about two seconds.
LOW_PAY_TRUST = 1.0
LIMITED_MPG = 22  # full effect at or below this many minutes a game...
FULL_MPG = 30  # ...fading to none here: a coach who plays him this much believes in him
# A second-rounder still on his first deal, in his third season or later: half as much. His
# price was set early, but a part-time role by now still says something. Without this, Cam
# Spencer (26, 22 minutes a night) had more trade value than Pascal Siakam. Judgment.
SECOND_ROUND_TRUST = 0.5
# A free agent who signed since the summer: every team could have had him at that price, so
# his pay says as much as it does for a player on a long deal, whatever his minutes. Without
# this, Houston gave up two first-round picks for Norman Powell (33, $22M a year) five
# months after nobody offered him more. Checked on the 20 who signed for $5M or more: with
# our stats alone their deals were already worth about $0 on average, so this only
# matters for the odd one out.
JUST_SIGNED_TRUST = 0.75
# A player who just signed an extension: both sides agreed on that price months ago. It
# counts less than a free agent's, because only his own team could make an offer. Without this,
# Brandin Podziemski ($110M over 5 years) had more trade value than Anthony Davis. Judgment.
JUST_EXTENDED_TRUST = 0.5
NEAR_MAX_SALARY = 35_000_000  # max contracts start around $40M: pay this high was limited by the rules
ROOKIE_DEAL_SEASONS = 4


def skill_paid_for(salary: float) -> float:
    """The skill that is worth this salary: on_court_value() run backwards.

    Examples: $10M -> 0.095, $18M -> 0.113, $50M -> 0.163
    """
    return REPLACEMENT_PIE + (salary / (DOLLARS_PER_PIE * EXPECTED_PLAYING_TIME)) ** (1 / STAR_POWER)


def on_rookie_deal(draft_year: int | None) -> bool:
    """Could he still be on his first contract? Its price was set before he ever played."""
    return draft_year is not None and CURRENT_SEASON - draft_year < ROOKIE_DEAL_SEASONS


def second_round_veteran(draft_year: int | None, draft_pick: int | None) -> bool:
    """Is he a second-rounder in at least his third season?

    His first contract was cheap because 30 teams passed on him, and by now he's had
    two years to win a bigger role.
    """
    return draft_year is not None and draft_pick is not None and draft_pick > 30 and draft_year <= CURRENT_SEASON - 2


def will_be_restricted(draft_year: int | None, draft_pick: int | None, salaries: dict[int, int]) -> bool:
    """Is he a first-round pick whose last season under contract is his rookie deal's last?

    One who already signed an extension has later seasons, so he doesn't count.
    Example: drafted in 2023, so his rookie deal ends with 2026-27.
    """
    if draft_year is None or draft_pick is None or draft_pick > 30 or not salaries:
        return False
    return max(salaries) == draft_year + ROOKIE_DEAL_SEASONS - 1


# Teams sign cheap players and trade them months later all the time: Golden State did it
# with Kyle Anderson (about $9M a year) in the Jimmy Butler trade. A big deal is different.
BIG_CONTRACT = 10_000_000  # a year. Judgment


def salary_after_this_season(salaries: dict[int, int]) -> float:
    """His average yearly salary from next season on, or 0 if his deal ends this season."""
    still_to_come = [pay for season, pay in salaries.items() if season > CURRENT_SEASON]
    return sum(still_to_come) / len(still_to_come) if still_to_come else 0.0


def is_big_contract(salaries: dict[int, int]) -> bool:
    return salary_after_this_season(salaries) >= BIG_CONTRACT


def just_extended(draft_year: int | None, draft_pick: int | None, salaries: dict[int, int]) -> bool:
    """Did he sign a rookie extension before this season?

    A first-round pick may sign one in the summer before his fourth season. So if he's in
    his fourth season and already has a salary after it, that's when he signed.
    Example: Brandin Podziemski, drafted in 2023, is signed through 2031-32.
    """
    if draft_year is None or draft_pick is None or draft_pick > 30 or not salaries:
        return False
    last_rookie_season = draft_year + ROOKIE_DEAL_SEASONS - 1
    return last_rookie_season == CURRENT_SEASON and max(salaries) > last_rookie_season


def average_salary(salaries: dict[int, int]) -> int:
    """His average pay over every season he's signed for. Podziemski, $5.7M now -> $19.3M"""
    return round(sum(salaries.values()) / len(salaries))


def limited_role(minutes_share: float) -> float:
    """1.0 = 22 minutes a game or fewer, 0.0 = 30 or more. Looks at minutes, not at who starts."""
    minutes = minutes_share * STARTER_MINUTES
    return min(max((FULL_MPG - minutes) / (FULL_MPG - LIMITED_MPG), 0.0), 1.0)


def skill_with_contract(
    skill: float,
    salaries: dict[int, int],
    minutes_share: float = 1.0,
    rookie_deal: bool = False,
    just_signed: bool = False,
    second_rounder: bool = False,
    extended: bool = False,
) -> float:
    """The stats skill, moved toward what his contract says.

    Up when the contract says he's better; down only for a cheap veteran with limited
    minutes or one who just signed as a free agent or signed an extension.

    Example: Camara, stats 0.076, $18.1M a year with 4 seasons left
        -> 0.076 + 0.85 * (0.113 - 0.076) = 0.107
    Example: Ty Jerome, stats 0.202, $9.2M, 23 minutes a game
        -> 0.202 - 1.0 * 0.89 * (0.202 - 0.093) = 0.105
    """
    if not salaries:
        return skill
    # Use his best-paid season, in today's money: an extension he already signed
    # may only start next year (Cason Wallace is still on his rookie salary).
    best_salary = max(pay / CAP_GROWTH ** (season - CURRENT_SEASON) for season, pay in salaries.items())
    paid_like = skill_paid_for(best_salary)
    if paid_like < skill:
        if best_salary >= NEAR_MAX_SALARY:
            return skill
        if rookie_deal and not second_rounder:
            trust = 0.0  # the league set his pay, not what teams think of him
        else:
            trust = (SECOND_ROUND_TRUST if rookie_deal else LOW_PAY_TRUST) * limited_role(minutes_share)
        if just_signed:
            trust = max(trust, JUST_SIGNED_TRUST)
        if extended:
            trust = max(trust, JUST_EXTENDED_TRUST)
        return skill - trust * (skill - paid_like)
    trust = min(TRUST_PER_EXTRA_SEASON * (len(salaries) - 1), MAX_TRUST)
    return skill + trust * (paid_like - skill)
