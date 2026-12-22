"""Tests for the draft spot signal (app/valuation/draft_signal.py) and its loader."""

import pytest

from app.valuation.draft_signal import DRAFT_PRIOR_MINUTES, starting_guess
from app.valuation.skill import CURRENT_SEASON, PRIOR_MINUTES, PRIOR_PIE, SeasonLine, skill_rating
from scripts.load_draft import draft_spots

DEFAULT = (PRIOR_PIE, PRIOR_MINUTES)


def rating(draft_pick: int, games: int, pie: float) -> float:
    line = SeasonLine(CURRENT_SEASON, games, 30, pie=pie)
    return skill_rating([line], *starting_guess(CURRENT_SEASON, draft_pick))


def test_higher_picks_start_higher():
    guesses = [starting_guess(CURRENT_SEASON, pick)[0] for pick in (1, 5, 10, 20, 45)]
    assert guesses == pytest.approx([0.170, 0.126, 0.100, 0.084, 0.080], abs=0.001)


def test_only_the_first_two_seasons_use_the_draft_spot():
    assert starting_guess(CURRENT_SEASON, 1) == starting_guess(CURRENT_SEASON - 1, 1)
    assert starting_guess(CURRENT_SEASON, 1)[1] == DRAFT_PRIOR_MINUTES
    assert starting_guess(CURRENT_SEASON - 2, 1) == DEFAULT


def test_undrafted_players_get_the_usual_guess():
    assert starting_guess(None, None) == DEFAULT


def test_same_stats_top_pick_rates_higher_early():
    assert rating(1, games=10, pie=0.10) > rating(25, games=10, pie=0.10) + 0.03


def test_real_games_outweigh_the_draft_spot():
    """After a full season, a late pick who plays well passes a top pick who doesn't."""
    assert rating(25, games=75, pie=0.14) > rating(1, games=75, pie=0.09)


def test_loader_reads_year_and_overall_pick():
    rows = [
        {"PERSON_ID": 1, "SEASON": "2026", "OVERALL_PICK": 34},
        {"PERSON_ID": 2, "SEASON": "1950", "OVERALL_PICK": 0},  # old drafts have no pick number
    ]
    assert draft_spots(rows) == {1: (2026, 34)}
