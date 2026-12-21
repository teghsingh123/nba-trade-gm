"""Tests for what a contract says about a player (app/valuation/contract_signal.py)."""

import pytest

from app.valuation.contract_signal import skill_paid_for, skill_with_contract
from app.valuation.skill import CURRENT_SEASON
from app.valuation.value import on_court_value

M = 1_000_000


def deal(*salaries: float) -> dict[int, int]:
    return {CURRENT_SEASON + i: int(s * M) for i, s in enumerate(salaries)}


def test_skill_paid_for_is_on_court_value_backwards():
    skill = skill_paid_for(18 * M)
    assert on_court_value(skill, 0.76, 0.9) == pytest.approx(18 * M)


def test_long_deal_lifts_a_defender_the_stats_miss():
    # Toumani Camara: bench-level stats, but four years at $18M+.
    assert skill_with_contract(0.076, deal(18.1, 19.5, 21, 22.4)) == pytest.approx(0.104, abs=0.002)


def test_longer_deals_say_more():
    one, two, four = (skill_with_contract(0.076, deal(*[18] * years)) for years in (1, 2, 4))
    assert one == 0.076  # about to end: signed years ago, says nothing about today
    assert one < two < four


def test_cheap_deal_never_lowers_skill():
    assert skill_with_contract(0.20, deal(5, 5, 5, 5)) == 0.20


def test_no_contract_changes_nothing():
    assert skill_with_contract(0.10, {}) == 0.10


def test_extension_that_starts_next_season_counts():
    assert skill_with_contract(0.076, deal(5, 25, 27, 29)) > skill_with_contract(0.076, deal(5, 5, 5, 5))
