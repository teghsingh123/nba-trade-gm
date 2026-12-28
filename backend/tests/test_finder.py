"""Tests for the trade finder (app/valuation/finder.py), with made-up players."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.finder import Packages, PickPackage, find_trades, get_player, groups, shop_player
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
    ideas = get_player(CONTENDER, ROSTER, REBUILDER, [TARGET], 3, TODAY)

    accepted = set()
    for group in groups(ROSTER, 3):
        _, theirs = judge_trade(CONTENDER, list(group), REBUILDER, [TARGET], TODAY)
        if theirs.accepts:
            accepted.add(frozenset(ids(group)))

    assert accepted  # otherwise this test proves nothing
    assert {frozenset(ids(i.you_send)) for i in ideas} == accepted


def test_nets_match_the_judge():
    for idea in get_player(CONTENDER, ROSTER, REBUILDER, [TARGET], 2, TODAY):
        mine, theirs = judge_trade(CONTENDER, idea.you_send, REBUILDER, idea.you_get, TODAY)
        assert idea.your_net == pytest.approx(mine.net)
        assert idea.their_net == pytest.approx(theirs.net)
        assert idea.good_for_you == mine.accepts  # a star has to bring back more than the usual $5M


def test_fairest_trade_comes_first():
    worse_side = [(i.good_for_you, min(i.your_net, i.their_net)) for i in get_player(CONTENDER, ROSTER, REBUILDER, [TARGET], 3, TODAY)]
    assert worse_side == sorted(worse_side, reverse=True)


def test_nobody_takes_a_bad_contract_for_a_good_player():
    assert get_player(CONTENDER, [ROSTER[4]], REBUILDER, [TARGET], 1, TODAY) == []


def test_finder_skips_trades_the_salary_rules_block():
    # Over the first apron, a team can't take back more salary than it sends.
    rich = TeamProfile("CON", TeamDirection.CONTENDING, payroll=215 * M)
    ideas = get_player(rich, ROSTER, REBUILDER, [TARGET], 3, TODAY)
    free = get_player(CONTENDER, ROSTER, REBUILDER, [TARGET], 3, TODAY)
    sent = [sum(p.salaries[CURRENT_SEASON] for p in i.you_send) for i in ideas]
    assert ideas and min(sent) >= 35 * M
    assert len(ideas) < len(free)


def test_shop_player_gives_the_fairest_offer_per_team():
    others = [(REBUILDER, [TARGET, make_player(98, 0.10, 6 * M)]), (TeamProfile("TNK", TeamDirection.TANKING), [])]
    offers = shop_player(CONTENDER, [ROSTER[0]], others, 2, TODAY)
    assert [o.other_team for o in offers] == ["REB"]  # TNK has nobody to offer
    assert ids(offers[0].you_send) == {1}

    every_offer = [
        judge_trade(CONTENDER, [ROSTER[0]], REBUILDER, list(g), TODAY) for g in groups(others[0][1], 2)
    ]
    fairest = max(min(mine.net, theirs.net) for mine, theirs in every_offer if theirs.accepts)
    assert offers[0].fairness == pytest.approx(fairest)


def package(gain: float) -> PickPackage:
    return PickPackage(picks=(), gain=gain * M, cost=gain * M, best=gain * M)


def test_biggest_is_the_best_package_they_can_afford():
    packages = Packages([package(10), package(30), package(50)])
    assert packages.biggest(40 * M).gain == 30 * M
    assert packages.biggest(5 * M) is None


def test_adds_the_picks_that_cost_the_least():
    """Golden State gave Brooklyn a first that cost it $15.9M, when $11.4M of picks were worth more to them."""
    dear, cheap = PickPackage((), 9.6 * M, 15.9 * M, 9.6 * M), PickPackage((), 9.9 * M, 11.4 * M, 8.0 * M)
    assert Packages([dear, cheap]).cheapest(lambda p: p.gain >= 9 * M) is cheap
    # but the dear one is still there when only a better single pick will do
    assert Packages([dear, cheap]).cheapest(lambda p: p.best >= 9 * M) is dear


def test_bigger_packages_are_only_built_when_needed():
    built = []

    def more():
        built.append(True)
        return Packages([package(90)])

    packages = Packages([package(10), package(30)], more)
    assert packages.cheapest(lambda p: p.gain >= 20 * M).gain == 30 * M
    assert not built
    assert packages.cheapest(lambda p: p.gain >= 80 * M).gain == 90 * M
    assert packages.biggest(100 * M).gain == 90 * M


def test_team_that_gains_a_lot_adds_picks_even_if_they_are_not_enough():
    """San Antonio once gained $132M on LaMelo Ball and offered no picks, because no package made it fair."""
    star, role_player = make_player(97, 0.19, 30 * M), make_player(96, 0.09, 30 * M)
    without = find_trades(CONTENDER, REBUILDER, [(star,)], [(role_player,)], TODAY)[0]
    with_picks = find_trades(
        CONTENDER, REBUILDER, [(star,)], [(role_player,)], TODAY, Packages(), Packages([package(10), package(20)])
    )[0]
    assert with_picks.your_net < 5 * M  # still not a good trade for me
    assert with_picks.your_net == pytest.approx(without.your_net + 20 * M)
    assert with_picks.their_net == pytest.approx(without.their_net - 20 * M)


def test_no_first_round_pick_in_a_swap_of_bench_players():
    """Cleveland once sent Thomas Bryant and a first for another deep bench player."""
    mine, theirs = make_player(95, 0.06, 2.4 * M, years=1), make_player(94, 0.06, 2.4 * M, years=1)
    swap = [CONTENDER, REBUILDER, [(mine,)], [(theirs,)], TODAY]
    assert find_trades(*swap, Packages([package(8)])) == []


def test_picks_can_still_help_move_a_bad_contract():
    trade = [CONTENDER, REBUILDER, [(ROSTER[4],)], [(make_player(93, 0.05, 28 * M, years=1),)], TODAY]
    assert find_trades(*trade) == []  # nobody takes him for free
    assert find_trades(*trade, Packages([package(x) for x in range(5, 80, 5)]))


def test_a_package_of_players_is_traded_together():
    others = [(REBUILDER, [TARGET, make_player(98, 0.10, 6 * M)])]
    offers = shop_player(CONTENDER, ROSTER[:2], others, 2, TODAY)
    assert offers and all(ids(o.you_send) == {1, 2} for o in offers)

    both = [TARGET, make_player(92, 0.10, 6 * M)]
    ideas = get_player(CONTENDER, ROSTER, REBUILDER, both, 3, TODAY)
    assert ideas and all(ids(i.you_get) == ids(both) for i in ideas)


def test_a_shopped_player_is_not_just_an_excuse_to_spend_a_pick():
    """Miami "shopped" Dru Smith by adding a first to get Ryan Kalkbrenner, and came out behind."""
    bench, better = make_player(91, 0.06, 2.4 * M, years=1), make_player(90, 0.10, 2.4 * M)
    deal = [CONTENDER, REBUILDER, [(bench,)], [(better,)], TODAY]
    picks = Packages([package(52)])  # nearly all of what I'd gain
    to_get_him = find_trades(*deal, picks)
    assert to_get_him and not to_get_him[0].good_for_you  # fine if he's the player I'm after
    assert find_trades(*deal, picks, shopping=True) == []
