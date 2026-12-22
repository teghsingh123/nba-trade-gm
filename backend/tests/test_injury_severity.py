"""Tests for injury severity and its after-effects (app/valuation/injury_severity.py)."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.injury_severity import CurrentInjury, Severity, after_effects, severity_of
from app.valuation.team_lens import TeamProfile, value_to_team
from app.valuation.skill import CURRENT_SEASON

TODAY = date(2026, 12, 21)
NEXT_FALL = date(2027, 10, 1)


@pytest.mark.parametrize(
    ("injury_type", "severity"),
    [
        ("Torn Achilles", Severity.SEVERE),
        ("Ruptured Achilles", Severity.SEVERE),
        ("Achilles", Severity.MINOR),
        ("Achilles tendinitis", Severity.MINOR),
        ("Torn ACL", Severity.MAJOR),
        ("Ruptured patellar tendon", Severity.MAJOR),
        ("Small patellar tendon tear", Severity.MODERATE),
        ("Torn meniscus", Severity.MODERATE),
        ("Knee surgery", Severity.MODERATE),
        ("Broken leg (fibula)", Severity.MODERATE),
        ("Fractured ankle", Severity.MODERATE),
        ("MCL sprain", Severity.MINOR),
        ("Knee", Severity.MINOR),
        ("Undisclosed", Severity.MINOR),
    ],
)
def test_severity_from_description(injury_type, severity):
    assert severity_of(injury_type) is severity


def test_minor_injury_leaves_nothing_behind():
    assert after_effects(CurrentInjury("Ankle sprain", date(2027, 1, 5)), TODAY, 4) == [(1.0, 0.0)] * 4


def test_major_injury_costs_games_for_two_years_but_not_skill():
    effects = after_effects(CurrentInjury("Torn ACL", NEXT_FALL), TODAY, 5)
    games = [g for g, _ in effects]
    assert games[1] == pytest.approx(0.75, abs=0.02)
    assert games[2] == pytest.approx(0.90, abs=0.02)
    assert games[3:] == [1.0, 1.0]
    assert all(skill == 0 for _, skill in effects)


def test_torn_achilles_never_fully_heals():
    skill_lost = [s for _, s in after_effects(CurrentInjury("Torn Achilles", NEXT_FALL), TODAY, 6)]
    assert skill_lost == sorted(skill_lost, reverse=True)
    assert skill_lost[-1] == pytest.approx(0.010)


def test_unknown_return_date_still_counts():
    games, _ = after_effects(CurrentInjury("Torn ACL", None), TODAY, 1)[0]
    assert games < 0.8


def test_same_absence_is_worth_less_the_worse_the_injury():
    """Same player, same return date: only what happened to him differs."""

    def worth(injury_type: str) -> float:
        effects = after_effects(CurrentInjury(injury_type, NEXT_FALL), TODAY, 4)
        healthy = [0.0, 0.8, 0.8, 0.8]
        return value_to_team(
            skills=[0.15 - skill for _, skill in effects],
            availability=[a * games for a, (games, _) in zip(healthy, effects)],
            salaries={CURRENT_SEASON + i: 25_000_000 for i in range(4)},
            today=TODAY,
            team=TeamProfile("X", TeamDirection.BUYING),
        )

    values = [worth(kind) for kind in ("Knee", "Torn meniscus", "Torn ACL", "Torn Achilles")]
    assert values == sorted(values, reverse=True)
    assert len(set(values)) == 4
