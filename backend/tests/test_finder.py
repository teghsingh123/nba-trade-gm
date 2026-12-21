"""Tests for the trade finder (app/valuation/finder.py), with made-up players."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.finder import get_player, groups, shop_player
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile
from app.valuation.trade import judge_trade

M = 1_000_000
TODAY = date(2026, 12, 19)

CONTENDER = TeamProfile("CON", TeamDirection.CONTENDING)
REBUILDER = TeamProfile("REB", TeamDirection.REBUILDING)


def make_player(pid: int, skill: float, salary: float, years: int = 3) -> PlayerInputs:
    return PlayerInputs(
        nba_player_id=pid,
        name=f"Player {pid}",
        nba_team_id=None,
        age=27,
        skills=[skill] * 6,
        availability=[1.0] * 6,
        salaries={CURRENT_SEASON + i: int(salary) for i in range(years)},
    )


ROSTER = [
    make_player(1, 0.17, 40 * M),
    make_player(2, 0.13, 10 * M),
    make_player(3, 0.12, 8 * M),
    make_player(4, 0.09, 5 * M),
    make_player(5, 0.07, 30 * M),  # a bad contract
]
TARGET = make_player(99, 0.15, 35 * M)


def ids(players: list[PlayerInputs]) -> set[int]:
    return {p.nba_player_id for p in players}


@pytest.mark.parametrize("max_players, expected", [(1, 5), (2, 5 + 10), (3, 5 + 10 + 10)])
def test_groups_tries_every_combination_once(max_players, expected):
    found = [frozenset(ids(g)) for g in groups(ROSTER, max_players)]
    assert len(found) == len(set(found)) == expected


def test_groups_leaves_out_players_without_a_contract():
    no_contract = make_player(6, 0.10, 0, years=0)
    assert list(groups([ROSTER[0], no_contract], 2)) == [(ROSTER[0],)]


def test_get_player_finds_exactly_the_trades_their_gm_accepts():
    """The finder's shortcut must agree with the real judge on every group."""
    ideas = get_player(CONTENDER, ROSTER, REBUILDER, TARGET, 3, TODAY)

    accepted = set()
    for group in groups(ROSTER, 3):
        _, theirs = judge_trade(CONTENDER, list(group), REBUILDER, [TARGET], TODAY)
        if theirs.accepts:
            accepted.add(frozenset(ids(group)))

    assert accepted  # otherwise this test proves nothing
    assert {frozenset(ids(i.you_send)) for i in ideas} == accepted


def test_nets_match_the_judge():
    for idea in get_player(CONTENDER, ROSTER, REBUILDER, TARGET, 2, TODAY):
        mine, theirs = judge_trade(CONTENDER, idea.you_send, REBUILDER, idea.you_get, TODAY)
        assert idea.your_net == pytest.approx(mine.net)
        assert idea.their_net == pytest.approx(theirs.net)


def test_fairest_trade_comes_first():
    worse_side = [min(i.your_net, i.their_net) for i in get_player(CONTENDER, ROSTER, REBUILDER, TARGET, 3, TODAY)]
    assert worse_side == sorted(worse_side, reverse=True)


def test_nobody_takes_a_bad_contract_for_a_good_player():
    assert get_player(CONTENDER, [ROSTER[4]], REBUILDER, TARGET, 1, TODAY) == []


def test_finder_skips_trades_the_salary_rules_block():
    # Over the first apron, a team can't take back more salary than it sends.
    rich = TeamProfile("CON", TeamDirection.CONTENDING, payroll=215 * M)
    ideas = get_player(rich, ROSTER, REBUILDER, TARGET, 3, TODAY)
    free = get_player(CONTENDER, ROSTER, REBUILDER, TARGET, 3, TODAY)
    sent = [sum(p.salaries[CURRENT_SEASON] for p in i.you_send) for i in ideas]
    assert ideas and min(sent) >= 35 * M
    assert len(ideas) < len(free)


def test_shop_player_gives_the_fairest_offer_per_team():
    others = [(REBUILDER, [TARGET, make_player(98, 0.10, 6 * M)]), (TeamProfile("TNK", TeamDirection.TANKING), [])]
    offers = shop_player(CONTENDER, ROSTER[0], others, 2, TODAY)
    assert [o.other_team for o in offers] == ["REB"]  # TNK has nobody to offer
    assert ids(offers[0].you_send) == {1}

    every_offer = [
        judge_trade(CONTENDER, [ROSTER[0]], REBUILDER, list(g), TODAY) for g in groups(others[0][1], 2)
    ]
    fairest = max(min(mine.net, theirs.net) for mine, theirs in every_offer if theirs.accepts)
    assert offers[0].fairness == pytest.approx(fairest)
