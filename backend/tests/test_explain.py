"""Tests for the "Why?" breakdown (app/valuation/explain.py)."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.explain import explain_needs, explain_pick, explain_player
from app.valuation.picks import PickInputs, pick_cost, pick_value
from app.valuation.player import PlayerInputs
from app.valuation.team_lens import TeamProfile, player_value
from app.valuation.trade import judge_side

M = 1_000_000
TODAY = date(2026, 12, 23)
SMALL = 6 * 50_000  # lines under $50K are left out, so a sum can be off by a little


def make_player(name: str, skill: float, age: int, salaries: list[int], **more) -> PlayerInputs:
    contract = {2026 + i: s * M for i, s in enumerate(salaries)}
    return PlayerInputs(1, name, 1, age, [skill] * 6, [0.8] * 6, contract, **more)


PLAYERS = [
    make_player("Star", 0.21, 27, [50, 54, 58]),
    make_player("Prospect", 0.12, 21, [5, 7], restricted=True),
    make_player("Old", 0.12, 36, [20, 21], durability=0.8),
    make_player("Bad contract", 0.05, 31, [20, 20], guaranteed={2027: 3 * M}),
]


@pytest.mark.parametrize("direction", list(TeamDirection))
@pytest.mark.parametrize("player", PLAYERS, ids=lambda p: p.name)
def test_the_lines_add_up_to_the_value(player, direction):
    team = TeamProfile("ANY", direction, fit={1: 4 * M})
    why = explain_player(player, team, TODAY)
    assert why.value == player_value(player, team, TODAY)
    assert sum(line.amount for line in why.lines) == pytest.approx(why.value, abs=SMALL)


@pytest.mark.parametrize("direction", list(TeamDirection))
def test_pick_lines_add_up_to_the_value(direction):
    team = TeamProfile("ANY", direction)
    pick = PickInputs(1, 2031, 1, "GSW", 1, tradable=True, guaranteed_to="GSW", market_value=30 * M)
    why = explain_pick(pick, team)
    assert why.value == pick_value(pick, team)
    assert sum(line.amount for line in why.lines) == pytest.approx(why.value, abs=SMALL)
    giving = explain_pick(pick, team, giving=True)
    assert giving.value == pick_cost(pick, team) > why.value
    assert sum(line.amount for line in giving.lines) == pytest.approx(giving.value, abs=SMALL)


def test_loyalty_is_explained_and_still_adds_up():
    team = TeamProfile("ANY", TeamDirection.BUYING, long_time=frozenset({1}))
    reason = explain_player(PLAYERS[3], team, TODAY)  # the bad contract
    assert reason.value == 0
    assert sum(line.amount for line in reason.lines) == pytest.approx(0, abs=SMALL)
    assert any("been with this team" in line.label for line in reason.lines)


def test_facts_mention_what_changed_his_price():
    def facts(player):
        return " ".join(explain_player(player, TeamProfile("ANY", TeamDirection.BUYING), TODAY).facts)

    assert "missed a lot of games" in facts(PLAYERS[2])
    assert "Only $3.0M of his 2027-28 salary is guaranteed" in facts(PLAYERS[3])
    assert "missed a lot of games" not in facts(PLAYERS[0])


def test_a_player_with_no_contract_says_so():
    why = explain_player(make_player("Nobody", 0.1, 25, []), TeamProfile("ANY", TeamDirection.BUYING), TODAY)
    assert why.value == 0
    assert "No contract" in why.facts[0]


def test_the_extra_a_team_wants_is_explained():
    star = make_player("Star", 0.21, 27, [50, 54, 58], just_joined=True)
    verdict = judge_side(TeamProfile("ANY", TeamDirection.BUYING), [PLAYERS[1], PLAYERS[2]], [star], TODAY)
    lines = explain_needs(verdict, [star])
    assert len(lines) == 4
    assert sum(line.amount for line in lines) == pytest.approx(verdict.needs)
