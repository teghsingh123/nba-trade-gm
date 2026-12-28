"""Tests for what a contract says about a player (app/valuation/contract_signal.py)."""

import pytest

from app.valuation.contract_signal import (
    average_salary,
    just_extended,
    on_rookie_deal,
    second_round_veteran,
    skill_paid_for,
    skill_with_contract,
    will_be_restricted,
)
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
    assert skill_with_contract(0.076, deal(18.1, 19.5, 21, 22.4)) == pytest.approx(0.107, abs=0.002)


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


# --- cheap veterans with limited minutes ---------------------------------------

JEROME = deal(9.2, 9.7)  # stats 0.202, 22 minutes a game
LIMITED, FULL = 22 / 34, 33 / 34


def test_cheap_veteran_with_limited_minutes_moves_toward_his_pay():
    assert skill_with_contract(0.202, JEROME, LIMITED) == pytest.approx(0.093, abs=0.002)  # all the way


def test_cheap_player_with_full_minutes_is_left_alone():
    """Coaches already trust him, so it's just a bargain (Deni Avdija)."""
    assert skill_with_contract(0.178, deal(13.1, 11.9), FULL) == 0.178


def test_cheap_rookie_deal_is_left_alone():
    assert skill_with_contract(0.15, deal(5, 5, 6), LIMITED, rookie_deal=True) == 0.15


def test_max_contract_is_left_alone():
    """The rules stop anyone from paying him more, so his pay isn't a warning."""
    assert skill_with_contract(0.22, deal(42, 45), LIMITED) == 0.22


def test_rookie_deals_last_four_seasons():
    assert on_rookie_deal(CURRENT_SEASON - 3)
    assert not on_rookie_deal(CURRENT_SEASON - 4)
    assert not on_rookie_deal(None)  # undrafted


@pytest.mark.parametrize(
    "draft_year, draft_pick, seasons, expected",
    [
        (2023, 6, 1, True),  # his fourth and last rookie season
        (2026, 6, 4, True),
        (2023, 6, 5, False),  # already signed an extension
        (2023, 45, 1, False),  # second-round picks don't get the four-year rookie deal
        (None, None, 1, False),  # undrafted
        (2023, 6, 0, False),  # no contract
    ],
)
def test_only_first_rounders_on_their_rookie_deal_will_be_restricted(draft_year, draft_pick, seasons, expected):
    assert will_be_restricted(draft_year, draft_pick, deal(*[10] * seasons)) is expected


def test_who_just_signed_a_rookie_extension():
    signed = {2026: 5_700_000, 2027: 19_000_000}
    assert just_extended(2023, 19, signed)
    assert not just_extended(2023, 19, {2026: 5_700_000})  # hasn't signed one
    assert not just_extended(2024, 19, signed)  # still on his rookie deal in 2027-28
    assert not just_extended(2023, 45, signed)  # second-rounders have other contracts


def test_average_salary_counts_every_season_he_is_signed_for():
    assert average_salary(deal(6, 19, 20)) == 15 * M


def test_a_free_agent_who_just_signed_is_worth_about_what_he_signed_for():
    """Norman Powell: a starter's minutes, but nobody offered him more than $22M."""
    powell = deal(22, 23)
    assert skill_with_contract(0.18, powell, FULL) == 0.18
    signed = skill_with_contract(0.18, powell, FULL, just_signed=True)
    assert skill_paid_for(23 * M) < signed < 0.14
    assert skill_with_contract(0.22, deal(42, 45), FULL, just_signed=True) == 0.22  # a max deal can't go higher


def test_a_player_who_just_extended_moves_halfway_to_what_he_agreed_to():
    """Brandin Podziemski: $110M over 5 years, and he had more trade value than Anthony Davis."""
    podziemski = deal(5.7, 19, 20.5, 22, 23.5, 25)
    assert skill_with_contract(0.13, podziemski, FULL, rookie_deal=True) == 0.13
    extended = skill_with_contract(0.13, podziemski, FULL, rookie_deal=True, extended=True)
    free_agent = skill_with_contract(0.13, podziemski, FULL, just_signed=True)
    assert free_agent < extended < 0.13  # only his own team could make an offer, so it says less
    # A bigger discount he already had stays: Neemias Queta, a second-rounder with a small role.
    queta = deal(2.7, 12.5, 13.5)
    assert skill_with_contract(0.15, queta, LIMITED) == skill_with_contract(0.15, queta, LIMITED, extended=True)
    star = deal(14, 42, 45, 48)
    assert skill_with_contract(0.25, star, FULL, rookie_deal=True, extended=True) == 0.25  # a max deal can't go higher


def test_a_second_rounder_in_a_part_time_role_is_marked_down_by_year_three():
    """Cam Spencer: 26, 22 minutes a night, and he had more trade value than Pascal Siakam."""
    assert second_round_veteran(CURRENT_SEASON - 2, 53)
    assert not second_round_veteran(CURRENT_SEASON - 1, 53)  # still new
    assert not second_round_veteran(CURRENT_SEASON - 2, 11)  # a first-rounder
    assert not second_round_veteran(None, None)
    spencer = deal(2.4, 2.6, 2.8)
    marked_down = skill_with_contract(0.15, spencer, LIMITED, rookie_deal=True, second_rounder=True)
    assert skill_with_contract(0.15, spencer, LIMITED) < marked_down < 0.15
    assert skill_with_contract(0.15, spencer, FULL, rookie_deal=True, second_rounder=True) == 0.15
