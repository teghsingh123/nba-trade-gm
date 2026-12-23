"""Tests for protections and swaps on draft picks (app/valuation/pick_terms.py)."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.counter import Offer, find_counter
from app.valuation.pick_terms import own_pick, pair, protect, protection_problem, swap
from app.valuation.picks import PickInputs, expected_value, spot_chances, stepien_problem
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import TeamProfile

THEM = TeamProfile("THM", TeamDirection.REBUILDING)
YOU = TeamProfile("YOU", TeamDirection.REBUILDING)


def first(pid: int, year: int, team: str, owner: int, position: int) -> PickInputs:
    chances = spot_chances(year, 1, position)
    return PickInputs(pid, year, 1, team, owner, True, team, expected_value(chances, 1), chances=chances)


BAD_TEAM, GOOD_TEAM = first(1, 2027, "YOU", 1, position=5), first(2, 2027, "THM", 2, position=28)


def test_the_two_sides_of_a_protection_add_up_to_the_pick():
    protected = protect(BAD_TEAM, 5)
    kept = expected_value(BAD_TEAM.chances[:5] + [0.0] * 25, 1)
    assert protected.market_value + kept == pytest.approx(BAD_TEAM.market_value)
    assert protected.chance_used == pytest.approx(1 - sum(BAD_TEAM.chances[:5]))


def test_protection_costs_a_bad_teams_pick_more():
    def share_left(pick):
        return protect(pick, 5).market_value / pick.market_value

    assert share_left(BAD_TEAM) < share_left(GOOD_TEAM)


def test_a_swap_is_worth_more_when_the_other_pick_is_likely_higher():
    good_for_them = swap(BAD_TEAM, GOOD_TEAM, "THM")
    useless = swap(GOOD_TEAM, BAD_TEAM, "YOU")
    assert BAD_TEAM.market_value > good_for_them.market_value > useless.market_value >= 0
    assert good_for_them.chance_used > 0.8 > useless.chance_used


@pytest.mark.parametrize("top, allowed", [(1, True), (11, True), (12, False), (15, False), (16, True), (20, True), (21, False)])
def test_which_protections_the_nba_allows(top, allowed):
    assert (protection_problem(top) is None) is allowed


def test_a_pick_with_a_condition_or_a_new_owner_is_not_a_teams_own():
    assert own_pick([BAD_TEAM, GOOD_TEAM], 2, "THM", 2027, 1) is GOOD_TEAM
    assert own_pick([BAD_TEAM, GOOD_TEAM], 2, "YOU", 2027, 1) is None


def test_stepien_counts_a_protected_pick_as_gone_but_not_a_swap():
    picks = [first(i, 2027 + i, "YOU", 1, position=10) for i in range(4)]
    assert stepien_problem("YOU", picks, [protect(picks[0], 5), picks[1]], []) is not None
    assert stepien_problem("YOU", picks, [pair(picks[0], GOOD_TEAM, better=True), picks[1]], []) is None  # keeps the other
    assert stepien_problem("YOU", picks, [swap(picks[0], GOOD_TEAM, "THM"), picks[1]], []) is None


def test_they_can_ask_for_the_pick_without_its_protection():
    """A good veteran for a pick is fair, except for the protection."""
    veteran = PlayerInputs(9, "Vet", 2, 30, [0.13] * 6, [1.0] * 6, {2026: 20_000_000, 2027: 20_000_000})
    buyer = TeamProfile("YOU", TeamDirection.BUYING, payroll=100_000_000)
    offered = protect(BAD_TEAM, 10)
    offer = Offer(you_send=[], they_send=[veteran], your_picks=[offered], their_picks=[])
    counter = find_counter(buyer, [], THEM, offer, [BAD_TEAM], [BAD_TEAM], date(2026, 12, 23))
    assert counter.you_add == [BAD_TEAM]
    assert counter.you_keep == [offered]
    assert counter.offer.your_picks == [BAD_TEAM]


def test_better_and_worse_share_out_exactly_the_value_of_both():
    better, worse = (pair(BAD_TEAM, GOOD_TEAM, better=b) for b in (True, False))
    assert better.market_value + worse.market_value == pytest.approx(BAD_TEAM.market_value + GOOD_TEAM.market_value)
    assert better.market_value > BAD_TEAM.market_value > GOOD_TEAM.market_value > worse.market_value
    assert better.name == "better of the YOU and THM 2027 first-round picks"


def test_second_round_protections_are_named_by_overall_pick():
    chances = spot_chances(2028, 2, 10)
    second = PickInputs(5, 2028, 2, "YOU", 1, True, "YOU", expected_value(chances, 2), chances=chances)
    protected = protect(second, 15)
    assert protected.name == "YOU 2028 second-round pick (31-45 protected)"
    assert 0 < protected.market_value < second.market_value
    assert protection_problem(15, round=2) is None  # the top-12 to top-15 ban is only for firsts
    assert protection_problem(26, round=2) is not None
