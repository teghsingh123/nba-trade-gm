"""Tests for the availability fraction.

These use made-up players, not the database, so they don't change when the
data is refreshed. Run from the backend folder:  uv run pytest
"""

from app.valuation.availability import AVERAGE_GAMES_SHARE, durability, expected_games_share, fraction_available
from app.valuation.skill import SeasonLine
from datetime import date
import pytest

start = date(2027, 1, 1)    # year, month, day
end = date(2027, 1, 31)

def test_player_not_injured_is_fully_available():
    availability = fraction_available(None, start, end)
    assert availability == 1.0

def test_player_back_before_stretch_starts_is_fully_available():
    expected_return = date(2026, 12, 31)
    availability = fraction_available(expected_return, start, end)
    assert availability == 1.0

def test_player_back_after_stretch_ends_is_zero():
    expected_return = date(2027, 2, 1)
    availability = fraction_available(expected_return, start, end)
    assert availability == 0.0

def test_player_back_halfway_is_about_half():
    expected_return = date(2027, 1, 16)
    availability = fraction_available(expected_return, start, end)
    assert availability == pytest.approx(0.5)

def test_back_exactly_on_start_day_is_fully_available():
    expected_return = start
    availability = fraction_available(expected_return, start, end)
    assert availability == 1.0

def test_back_exactly_on_end_day_is_zero():
    expected_return = end
    availability = fraction_available(expected_return, start, end)
    assert availability == 0.0

def test_fraction_available():
    expected_return = date(2027, 1, 7)
    availability = fraction_available(expected_return, start, end)
    assert availability == pytest.approx(0.8)


# --- expected_games_share: the games even healthy players miss ----------------

SEASON_GAMES = {2025: 82, 2026: 29}


def games_share(games_2025: int, games_2026: int, age: int = 26, seasons: int = 1) -> list[float]:
    lines = [SeasonLine(2025, games_2025, 32, pie=0.12), SeasonLine(2026, games_2026, 32, pie=0.12)]
    return expected_games_share(lines, SEASON_GAMES, age, seasons)


def test_player_with_no_stats_gets_the_average():
    assert expected_games_share([], SEASON_GAMES, 22, 1) == [AVERAGE_GAMES_SHARE]


def test_player_who_misses_games_is_expected_to_miss_more():
    assert games_share(43, 15)[0] < games_share(80, 29)[0] <= 1.0


def test_older_players_miss_more_each_year():
    young, old = games_share(80, 29, age=24, seasons=3), games_share(80, 29, age=36, seasons=3)
    assert young[0] == young[2]
    assert old[0] < young[0]
    assert old[2] < old[1] < old[0]


# --- durability: GMs pay less for a long history of missed games --------------

HISTORY = {season: 82 for season in range(2020, 2026)} | {2026: 29}


def career(games: dict[int, int], mpg: float = 32) -> float:
    return durability([SeasonLine(season, g, mpg, pie=0.12) for season, g in games.items()], HISTORY)


def test_player_who_rarely_misses_games_has_no_discount():
    assert career({s: 75 for s in range(2021, 2026)}) == 1.0


def test_often_hurt_player_is_discounted():
    # About Zion: healthy in 2020-21, then a whole season missed and two short ones
    zion = {2020: 61, 2022: 29, 2023: 70, 2024: 30, 2025: 62, 2026: 26}
    assert career(zion) == pytest.approx(217 / 439 / 0.70)


def test_rotation_players_count_too():
    assert career({s: 30 for s in range(2021, 2026)}, mpg=20) < 0.7


def test_bench_seasons_say_nothing_about_injuries():
    assert career({s: 30 for s in range(2021, 2026)}, mpg=12) == 1.0


def test_years_out_of_the_league_are_not_injuries():
    # 24 games, then no team for two years: he wasn't hurt, so those years don't count.
    assert career({2021: 24, 2024: 70, 2025: 72, 2026: 28}) > career({2021: 60, 2024: 70, 2025: 72, 2026: 28})


def test_too_little_history_is_not_judged():
    assert career({2025: 20, 2026: 5}) == 1.0
