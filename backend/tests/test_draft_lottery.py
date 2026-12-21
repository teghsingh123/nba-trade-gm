"""Tests for the lottery odds (app/valuation/draft_lottery.py), against published numbers."""

import pytest

from app.valuation.draft_lottery import apply_best_spot, lottery_chances, second_round_chances

WORST, MIDDLE, PLAY_IN, SEVEN_EIGHT = 1, 5, 12, 16  # one position from each group


@pytest.mark.parametrize(
    ("position", "first", "top_3", "top_5", "top_10", "average"),
    [  # Yahoo Sports' table, May 29, 2026 (rounded)
        (WORST, 5.4, 16, 28, 61, 8.1),
        (MIDDLE, 8.1, 24, 39, 73, 7.4),
        (PLAY_IN, 5.4, 16, 28, 59, 9.1),
        (SEVEN_EIGHT, 2.7, 8, 15, 35, 11.7),
    ],
)
def test_odds_match_the_published_table(position, first, top_3, top_5, top_10, average):
    chances = [100 * c for c in lottery_chances(position)]
    assert chances[0] == pytest.approx(first, abs=0.05)
    assert sum(chances[:3]) == pytest.approx(top_3, abs=0.6)
    assert sum(chances[:5]) == pytest.approx(top_5, abs=0.6)
    assert sum(chances[:10]) == pytest.approx(top_10, abs=0.6)
    assert sum(spot * c / 100 for spot, c in enumerate(chances, start=1)) == pytest.approx(average, abs=0.06)


def test_every_team_gets_one_spot_and_every_spot_one_team():
    table = [lottery_chances(position) for position in range(1, 31)]
    assert [sum(row) for row in table] == pytest.approx([1] * 30)
    assert [sum(column) for column in zip(*table)] == pytest.approx([1] * 30)


def test_worst_teams_cannot_fall_below_12th():
    chances = lottery_chances(WORST)
    assert sum(chances[12:]) == 0
    assert chances[11] == pytest.approx(0.251, abs=0.001)  # published: 25.1%


def test_playoff_teams_pick_by_record():
    assert lottery_chances(30) == [0.0] * 29 + [1.0]


def test_barred_spots_move_to_the_next_allowed_one():
    assert apply_best_spot([0.1, 0.2, 0.3, 0.4], 3) == pytest.approx([0, 0, 0.6, 0.4])
    assert apply_best_spot([0.1, 0.9], 1) == [0.1, 0.9]


def test_second_round_flips_only_the_lottery_teams():
    assert second_round_chances(lottery_chances(30)) == lottery_chances(30)
    first = list(range(1, 31))  # stand-ins, to see where each one goes
    assert second_round_chances(first) == list(range(16, 0, -1)) + list(range(17, 31))
