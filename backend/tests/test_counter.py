"""Tests for counteroffers (app/valuation/counter.py), with made-up players and picks."""

from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.counter import MOST_YOU_MIGHT_OVERPAY, Offer, find_counter
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile
from app.valuation.trade import judge_trade

M = 1_000_000
TODAY = date(2026, 12, 21)
YOU = TeamProfile("YOU", TeamDirection.CONTENDING)
THEM = TeamProfile("THM", TeamDirection.REBUILDING)


def player(pid: int, skill: float, salary: float = 20 * M) -> PlayerInputs:
    salaries = {CURRENT_SEASON + i: int(salary) for i in range(3)}
    return PlayerInputs(pid, f"Player {pid}", None, 27, [skill] * 6, [1.0] * 6, salaries)


def pick(year: int, value: float = 30 * M) -> PickInputs:
    return PickInputs(year, year, 1, "YOU", 1, True, "YOU", value)


STARTER = player(1, 0.13)
BETTER = player(2, 0.143)  # a bit better than the target
STAR = player(3, 0.25)
TARGET = player(50, 0.14)
EXTRA = player(51, 0.12)
PICKS = [pick(year) for year in range(2027, 2034)]


def counter(send, get, roster=(), picks=()):
    offer = Offer(you_send=send, they_send=get, your_picks=[], their_picks=[])
    return find_counter(YOU, [*send, *roster], THEM, offer, PICKS, list(picks), TODAY)


def verdicts(c):
    o = c.offer
    return judge_trade(YOU, o.you_send, THEM, o.they_send, TODAY, o.your_picks, o.their_picks)


def test_the_starting_offer_really_is_a_no():
    _, them = judge_trade(YOU, [STARTER], THEM, [TARGET], TODAY)
    assert not them.accepts


def test_asks_for_a_pick_to_close_the_gap():
    c = counter([STARTER], [TARGET], picks=[pick(2027, 40 * M)])
    assert c.you_add and all(isinstance(a, PickInputs) for a in c.you_add)
    assert c.offer.you_send == [STARTER]
    assert c.offer.they_send == [TARGET]


def test_counter_agrees_with_the_real_judge():
    c = counter([STARTER], [TARGET], roster=[BETTER], picks=PICKS)
    you, them = verdicts(c)
    assert them.accepts
    assert (c.your_net, c.their_net) == (pytest.approx(you.net), pytest.approx(them.net))
    assert c.your_net >= -MOST_YOU_MIGHT_OVERPAY


def test_can_ask_for_a_better_player_instead():
    c = counter([STARTER], [TARGET], roster=[BETTER])
    assert (c.you_add, c.you_keep) == ([BETTER], [STARTER])


def test_can_keep_an_extra_player_but_never_the_main_one():
    c = counter([BETTER], [TARGET, EXTRA])
    assert c.they_keep == [EXTRA]
    assert c.offer.they_send == [TARGET]


def test_never_asks_for_something_far_too_good():
    assert counter([STARTER], [TARGET], roster=[STAR]) is None


def test_no_counter_when_nothing_is_close():
    assert counter([STARTER], [STAR], picks=PICKS[:1]) is None


@pytest.mark.parametrize(("years", "allowed"), [((2027, 2029), True), ((2027, 2028), False)])
def test_counter_respects_the_stepien_rule(years, allowed):
    """It takes both picks to get to yes, but nobody may trade firsts two years in a row."""
    free = [pick(year, 20 * M) for year in years]
    league = free + [p for p in PICKS if p.draft_year not in years]
    c = find_counter(YOU, [STARTER], THEM, Offer([STARTER], [TARGET], [], []), league, free, TODAY)
    assert (c is not None) == allowed
    if c:
        assert c.offer.your_picks == free


@pytest.mark.parametrize(("payroll", "allowed"), [(100 * M, True), (212 * M, False)])
def test_counter_respects_the_salary_rules(payroll, allowed):
    """A better player who earns $10M more: fine for a team with cap room, not for one over the apron."""
    you = TeamProfile("YOU", TeamDirection.REBUILDING, payroll=100 * M)
    them = TeamProfile("THM", TeamDirection.REBUILDING, payroll=payroll)
    pricier = player(4, 0.15, salary=30 * M)
    c = find_counter(you, [STARTER, pricier], them, Offer([STARTER], [TARGET], [], []), [], [], TODAY)
    assert (c is not None) == allowed
