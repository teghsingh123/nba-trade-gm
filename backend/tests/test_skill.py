"""Tests for the skill rating.

These use made-up players, not the database, so they don't change when the
data is refreshed. Run from the backend folder:  uv run pytest
"""

import pytest

from app.valuation.skill import (
    CURRENT_SEASON,
    AVERAGE_DEFLECTIONS,
    AVERAGE_ON_OFF_DEFENSE,
    AVERAGE_ON_OFF_OFFENSE,
    AVERAGE_SHOT_DEFENSE,
    PRIOR_PIE,
    SeasonLine,
    STARTER_MINUTES,
    aged_to_now,
    minutes_share,
    on_off_bonus,
    season_skill,
    skill_rating,
)


def test_player_with_no_stats_gets_the_prior():
    assert skill_rating([]) == PRIOR_PIE


def test_tiny_sample_stays_near_the_prior():
    # 2 minutes at an absurd PIE should barely move him off the prior.
    rating = skill_rating([SeasonLine(season=2026, games_played=1, minutes_per_game=2, pie=0.343)])
    assert abs(rating - PRIOR_PIE) < 0.005


def test_average_scorer_keeps_his_pie():
    assert season_skill(SeasonLine(2026, 60, 30, pie=0.12)) == pytest.approx(0.12)


def test_same_pie_but_a_better_scorer_rates_higher():
    scorer = SeasonLine(2026, 60, 34, pie=0.13, usage=0.30, true_shooting=0.60)
    low_usage_big = SeasonLine(2026, 60, 34, pie=0.13, usage=0.13, true_shooting=0.60)
    assert season_skill(scorer) > season_skill(low_usage_big)


def test_not_shooting_much_costs_less_than_scoring_a_lot_earns():
    average = season_skill(SeasonLine(2026, 60, 30, pie=0.12))
    more = season_skill(SeasonLine(2026, 60, 30, pie=0.12, usage=0.28))
    less = season_skill(SeasonLine(2026, 60, 30, pie=0.12, usage=0.12))
    assert less < average < more
    assert average - less < (more - average) / 2


def test_star_who_missed_last_season_is_not_treated_as_unknown():
    # Haliburton's case: only the season before last to go on.
    assert skill_rating([SeasonLine(2024, 73, 33.6, pie=0.15)]) > PRIOR_PIE + 0.03


def test_minutes_share_follows_the_role():
    starter = minutes_share([SeasonLine(2026, 60, 34, pie=0.12)])
    backup = minutes_share([SeasonLine(2026, 60, 17, pie=0.12)])
    assert 0.85 < starter <= 1.0
    assert backup < 0.6 * starter


def test_one_big_game_does_not_make_a_starter():
    assert minutes_share([SeasonLine(2026, 1, 40, pie=0.12)]) < 0.5


# --- defense and on/off -----------------------------------------------------


def line(games: int = 60, minutes: float = 32, **stats) -> SeasonLine:
    return SeasonLine(2026, games, minutes, pie=0.10, **stats)


def test_unmeasured_defense_counts_as_average():
    average = line(
        deflections=AVERAGE_DEFLECTIONS,
        shot_defense=AVERAGE_SHOT_DEFENSE,
        on_off_defense=AVERAGE_ON_OFF_DEFENSE,
        on_off_offense=AVERAGE_ON_OFF_OFFENSE,
    )
    assert season_skill(line()) == pytest.approx(season_skill(average)) == pytest.approx(0.10)


@pytest.mark.parametrize(
    "stats",
    [{"deflections": 5.0}, {"shot_defense": 2.0}, {"on_off_defense": 8.0}, {"on_off_offense": 5.0}],
    ids=lambda s: next(iter(s)),
)
def test_each_good_defense_or_on_off_stat_raises_skill(stats):
    assert season_skill(line(**stats)) > season_skill(line())


def test_bad_defense_lowers_skill():
    assert season_skill(line(deflections=1.0, shot_defense=-1.5)) < season_skill(line())


def test_on_off_counts_for_less_in_a_small_role():
    # The same great on/off number: believable over 1900 minutes, mostly luck over 160.
    big_role = on_off_bonus(line(games=60, minutes=32, on_off_defense=12.0))
    small_role = on_off_bonus(line(games=20, minutes=8, on_off_defense=12.0))
    assert 0 < small_role < 0.3 * big_role


def test_on_off_that_repeats_every_year_counts_for_more():
    """Derrick White: Boston was much better with him on the court two seasons in a row."""

    def bonus(seasons: list[int]) -> float:
        def rating(on_off: float | None) -> float:
            return skill_rating([SeasonLine(s, 60, 32, pie=0.11, on_off_defense=on_off, on_off_offense=0.0) for s in seasons])

        return rating(12.0) - rating(2.0)

    assert bonus([2026, 2025]) > 1.2 * bonus([2026]) > 0


def test_defense_never_makes_a_role_player_a_superstar():
    lockdown = line(deflections=5.0, shot_defense=2.0, on_off_defense=10.0)
    superstar = SeasonLine(2026, 60, 34, pie=0.18, usage=0.32, true_shooting=0.63)
    assert season_skill(lockdown) < season_skill(superstar)


def test_a_missed_season_does_not_make_a_proven_player_unknown():
    # Same quality both seasons. Playing less last year shouldn't pull him far toward the prior.
    proven = [SeasonLine(2024, 75, 34, 0.18), SeasonLine(2025, 10, 34, 0.18)]
    assert skill_rating(proven) > 0.165
    assert minutes_share(proven) * STARTER_MINUTES > 31


def test_old_seasons_are_brought_up_to_his_age_today():
    two_years_ago = CURRENT_SEASON - 2
    assert aged_to_now(0.211, two_years_ago, 37) == pytest.approx(0.187)  # James Harden
    assert aged_to_now(0.12, two_years_ago, 23) > 0.12
    assert aged_to_now(0.12, CURRENT_SEASON, 37) == 0.12  # this season needs no change
    old, prime = (skill_rating([SeasonLine(two_years_ago, 75, 34, pie=0.17)], age=age) for age in (37, 28))
    assert old < prime
