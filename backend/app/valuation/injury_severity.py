"""How serious is an injury, and what does it cost a player AFTER he comes back?

availability.py already counts the games he misses until his return date. But a
player back from a torn Achilles isn't the same as one back from a sore ankle:

    minor     sprain, strain, soreness       nothing extra
    moderate  surgery, fracture, small tear  misses more games for a year
    major     torn ACL or patellar tendon    misses more games for two years
    severe    torn Achilles                  misses more games AND plays worse,
                                             partly for good

What the research says (NBA players):
  - ACL: they played 78% of games the season before, 48% the first season after
    surgery and 62% the second (PubMed 33738307). How well they played didn't
    change clearly more than for similar healthy players (PMC3806178).
  - Patellar tendon tear: efficiency held up for those who came back, but 1 in 4
    never did (PMC6187427).
  - Achilles: 22% never came back, and 31% of those who did were gone within three
    years (PMC11558755). Decline was worse than after most other surgeries
    (PubMed 26801923).

The sizes below are judgment, guided by those studies. They're gentler than the raw
ACL numbers, which also count games missed before the return and normal aging.
"""

import enum
from dataclasses import dataclass
from datetime import date

from app.valuation.availability import season_dates
from app.valuation.skill import CURRENT_SEASON


class Severity(enum.Enum):
    MINOR = "minor"
    MODERATE = "moderate"
    MAJOR = "major"
    SEVERE = "severe"


@dataclass(frozen=True)
class AfterEffect:
    """The cost on the day he returns. It fades in a straight line over `years`."""

    games_lost: float = 0.0  # share of his usual games
    skill_lost: float = 0.0  # PIE (average player ~0.10)
    years: float = 1.0
    skill_lost_for_good: float = 0.0  # the part of skill_lost that never comes back


AFTER_EFFECTS = {
    Severity.MINOR: AfterEffect(),
    Severity.MODERATE: AfterEffect(games_lost=0.15, years=1),
    Severity.MAJOR: AfterEffect(games_lost=0.30, years=2),
    Severity.SEVERE: AfterEffect(games_lost=0.30, years=2, skill_lost=0.015, skill_lost_for_good=0.010),
}


@dataclass(frozen=True)
class CurrentInjury:
    """A player's open injury (plain data, no database)."""

    injury_type: str
    expected_return: date | None  # None = nobody knows if or when he'll be back

    @property
    def severity(self) -> Severity:
        return severity_of(self.injury_type)


def severity_of(injury_type: str) -> Severity:
    """Read the severity from the injury's description.

    Examples:
        "Torn Achilles"               -> SEVERE
        "Achilles tendinitis"         -> MINOR   (sore, not torn)
        "Torn ACL"                    -> MAJOR
        "Small patellar tendon tear"  -> MODERATE
        "Knee surgery"                -> MODERATE
        "Knee"                        -> MINOR   (nothing says it's worse)
    """
    text = injury_type.lower()

    def mentions(*words: str) -> bool:
        return any(word in text for word in words)

    torn = mentions("torn", "tear", "rupture")
    small = mentions("small", "partial", "minor")
    if torn and not small:
        if mentions("achilles"):
            return Severity.SEVERE
        if mentions("acl", "patellar tendon"):
            return Severity.MAJOR
    if torn or mentions("surgery", "fracture", "broken", "blood clot"):
        return Severity.MODERATE
    return Severity.MINOR


def after_effects(injury: CurrentInjury, today: date, seasons: int) -> list[tuple[float, float]]:
    """(share of his usual games, skill lost) for this season and the next ones.

    We look at the middle of the part of each season he can play, and how long after
    his return that is.

    Example, torn Achilles, back Oct 1, 2027 (first number is 2026-27, which he misses):
        -> about [(0.70, 0.015), (0.75, 0.014), (0.90, 0.012), (1.0, 0.010), ...]
    """
    effect = AFTER_EFFECTS[injury.severity]
    back = injury.expected_return or today
    result = []
    for i in range(seasons):
        start, end = season_dates(CURRENT_SEASON + i)
        first_day = max(start, back, today)
        years_back = 0.0
        if first_day < end:
            middle = first_day + (end - first_day) / 2
            years_back = (middle - back).days / 365
        left = max(1 - years_back / effect.years, 0.0)  # 1 = just returned, 0 = as recovered as he'll get
        skill_lost = effect.skill_lost_for_good + left * (effect.skill_lost - effect.skill_lost_for_good)
        result.append((1 - left * effect.games_lost, skill_lost))
    return result
