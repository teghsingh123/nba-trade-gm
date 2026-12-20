"""Tests for the trade evaluator (app/valuation/trade.py).

These are the rules from the project brief, written as code. They use
made-up players built from a few readable numbers, not the database.
"""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.aging import project_skill
from app.valuation.availability import availability_by_season
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile
from app.valuation.trade import judge_trade

M = 1_000_000
TODAY = date(2026, 12, 19)  # fixed, so the tests don't change as real time passes
SEASONS = 6


def make_player(name: str, skill: float, age: int, salaries: list[float], back_on: date | None = None) -> PlayerInputs:
    """A made-up player: skill now, age, salary for each season from this one on, optional injury return date."""
    return PlayerInputs(
        nba_player_id=hash(name),
        name=name,
        nba_team_id=None,
        age=age,
        skills=project_skill(skill, age, SEASONS),
        availability=availability_by_season(back_on, TODAY, SEASONS),
        salaries={CURRENT_SEASON + i: int(s) for i, s in enumerate(salaries)},
    )


def team(direction: TeamDirection, **flags) -> TeamProfile:
    return TeamProfile(direction.value.upper()[:3], direction, **flags)


# A star in his prime on a fair long contract.
STAR = make_player("Prime Star", skill=0.19, age=26, salaries=[40 * M] * 4)
# An aging star on a short, big contract.
OLD_STAR = make_player("Old Star", skill=0.17, age=33, salaries=[45 * M] * 2)
# A declining veteran on a big contract.
OLD_BIG_CONTRACT = make_player("Old Vet", skill=0.13, age=35, salaries=[50 * M] * 3)
# A promising young player on a cheap rookie deal.
PROSPECT = make_player("Young Prospect", skill=0.12, age=21, salaries=[8 * M] * 3)


@pytest.mark.parametrize("direction", list(TeamDirection))
def test_team_never_gives_up_a_star_for_nothing(direction):
    giver, other = judge_trade(team(direction), [STAR], team(TeamDirection.REBUILDING), [], TODAY)
    assert not giver.accepts


def test_tanking_team_wont_take_an_old_big_contract_for_free():
    tanking_team, _ = judge_trade(team(TeamDirection.TANKING), [], team(TeamDirection.CONTENDING), [OLD_BIG_CONTRACT], TODAY)
    assert not tanking_team.accepts


def test_contender_and_rebuilder_can_both_win_a_trade():
    # All-in team gets the old star; rebuilding team gets the prospect.
    all_in, rebuilding = judge_trade(
        team(TeamDirection.ALL_IN), [PROSPECT], team(TeamDirection.REBUILDING), [OLD_STAR], TODAY
    )
    assert all_in.accepts
    assert rebuilding.accepts


def test_dead_even_swap_is_declined_by_both():
    twin_a = make_player("Twin A", skill=0.14, age=27, salaries=[25 * M] * 3)
    twin_b = make_player("Twin B", skill=0.14, age=27, salaries=[25 * M] * 3)
    a, b = judge_trade(team(TeamDirection.BUYING), [twin_a], team(TeamDirection.BUYING), [twin_b], TODAY)
    assert not a.accepts
    assert not b.accepts


def test_each_team_gets_what_the_other_sends():
    a, b = judge_trade(team(TeamDirection.ALL_IN), [PROSPECT], team(TeamDirection.REBUILDING), [OLD_STAR], TODAY)
    assert [p.name for p in a.gets] == ["Old Star"]
    assert [p.name for p in a.gives] == ["Young Prospect"]
    assert [p.name for p in b.gets] == ["Young Prospect"]
    assert [p.name for p in b.gives] == ["Old Star"]


def test_injured_star_is_worth_less_this_season_to_a_win_now_team():
    hurt = make_player("Hurt Star", skill=0.19, age=26, salaries=[40 * M] * 4, back_on=date(2027, 10, 1))
    all_in, _ = judge_trade(team(TeamDirection.ALL_IN), [], team(TeamDirection.REBUILDING), [STAR], TODAY)
    all_in_hurt, _ = judge_trade(team(TeamDirection.ALL_IN), [], team(TeamDirection.REBUILDING), [hurt], TODAY)
    assert all_in_hurt.net < all_in.net


@pytest.mark.xfail(strict=True, reason="Known limit: no scarcity value for young stars on fair max deals (see README)")
def test_rebuilding_team_takes_a_young_near_all_star_for_free():
    # Chet Holmgren's real numbers: 24, near-All-Star, a rising max extension, out until Jan 2.
    young_star = make_player(
        "Young Big", skill=0.142, age=24,
        salaries=[41.5 * M, 44.8 * M, 48.1 * M, 51.5 * M, 54.8 * M], back_on=date(2027, 1, 2),
    )
    rebuilding, _ = judge_trade(team(TeamDirection.REBUILDING), [], team(TeamDirection.CONTENDING), [young_star], TODAY)
    assert rebuilding.accepts
