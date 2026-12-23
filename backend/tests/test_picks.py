"""Tests for draft picks: their value, the Stepien rule, and picks in trades and the finder."""

from dataclasses import replace
from datetime import date

import pytest

from app.models import DraftPick, PickTerms, TeamDirection
from app.valuation.finder import Packages, PickPackage, get_player, pick_packages
from app.valuation.picks import (
    PICK_RESALE_SHARE,
    WAITING_FADE,
    PickInputs,
    expected_value,
    pick_cost,
    pick_value,
    predicted_positions,
    ranked_chances,
    slot_value,
    spot_chances,
    stepien_problem,
)
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile
from app.valuation.trade import judge_trade
from scripts.load_picks import RANKED_GROUPS, RankedGroup, build_all, build_pick, still_matches, update_picks

M = 1_000_000
TODAY = date(2026, 12, 21)
CONTENDER = TeamProfile("CON", TeamDirection.CONTENDING)
REBUILDER = TeamProfile("REB", TeamDirection.REBUILDING)


def pick(pid: int, year: int, team: str = "CON", round: int = 1, value: float = 30 * M, tradable: bool = True) -> PickInputs:
    return PickInputs(pid, year, round, team, 1, tradable, team if tradable else None, value)


def player(pid: int, skill: float, salary: float) -> PlayerInputs:
    salaries = {CURRENT_SEASON + i: int(salary) for i in range(3)}
    return PlayerInputs(pid, f"Player {pid}", None, 27, [skill] * 6, [1.0] * 6, salaries)


# --- value --------------------------------------------------------------------


@pytest.mark.parametrize("round", [1, 2])
def test_earlier_picks_are_worth_more(round):
    values = [slot_value(s, round) for s in range(1, 31)]
    assert values == sorted(values, reverse=True)


def test_any_first_is_worth_more_than_any_second():
    assert slot_value(30, 1) > slot_value(1, 2)


def first(year: int, position: int, team: str = "") -> float:
    return expected_value(spot_chances(year, 1, position, team), 1)


def test_far_away_picks_are_priced_closer_to_average():
    assert 0 < first(2033, 1) - first(2033, 30) < (first(2027, 1) - first(2027, 30)) / 4


def test_finishing_in_the_bottom_three_is_worse_than_just_above_it():
    assert first(2027, 6) > first(2027, 1) > first(2027, 15) > first(2027, 30)


def test_one_place_in_the_standings_barely_moves_a_price():
    prices = [first(2027, position) for position in range(1, 31)]
    assert max(abs(a - b) for a, b in zip(prices, prices[1:])) < 7 * M


def test_average_first_costs_about_what_rookies_are_worth():
    assert sum(slot_value(s, 1) for s in range(1, 31)) / 30 == pytest.approx(32 * M, abs=2 * M)


def test_teams_barred_from_the_top_spots_have_a_cheaper_pick():
    # Utah picked top five in 2025 and 2026, so its 2027 pick can't be.
    chances = spot_chances(2027, 1, 4, "UTA")
    assert chances[:5] == [0.0] * 5
    assert sum(chances) == pytest.approx(1)
    assert first(2027, 4, "UTA") < first(2027, 4, "WAS") < first(2027, 4)
    assert first(2028, 4, "UTA") == first(2028, 4)


def least(year: int) -> float:
    """The lowest value any team puts on the pick below."""
    return pick(1, year).market_value * PICK_RESALE_SHARE * WAITING_FADE ** (year - 2027)


@pytest.mark.parametrize("year", [2027, 2028, 2030, 2033])
def test_the_more_a_team_plays_for_later_the_more_it_values_a_pick(year):
    def worth(direction: TeamDirection) -> float:
        return pick_value(pick(1, year), TeamProfile("X", direction))

    future = min(worth(TeamDirection.TANKING), worth(TeamDirection.REBUILDING))
    now = max(worth(TeamDirection.CONTENDING), worth(TeamDirection.BUYING))
    # Teams playing for now can still trade it, so they never go below PICK_RESALE_SHARE.
    assert future > now >= worth(TeamDirection.ALL_IN) == pytest.approx(least(year))


# --- where a team will finish ---------------------------------------------------


def league(records: list[tuple[int, int]]) -> dict[int, TeamProfile]:
    return {i: TeamProfile(f"T{i}", TeamDirection.BUYING, wins=w, losses=l) for i, (w, l) in enumerate(records)}


@pytest.mark.parametrize("year", [2027, 2029])
def test_record_counts_for_every_draft(year):
    """Memphis: 19-11, but the model doesn't rate the roster. Not a bottom team."""
    teams = league([(4, 23), (15, 13), (22, 6)])
    strength = {0: 3.0, 1: 2.0, 2: 1.0}  # the rosters say the opposite of the records
    assert predicted_positions(year, strength, teams) == {0: 1, 1: 2, 2: 3}


def test_roster_breaks_the_tie_between_equal_records():
    teams = league([(14, 14), (14, 14)])
    assert predicted_positions(2027, {0: 5.0, 1: 1.0}, teams) == {1: 1, 0: 2}


def test_without_records_only_the_roster_counts():
    assert predicted_positions(2027, {0: 5.0, 1: 1.0}, league([(0, 0), (0, 0)])) == {1: 1, 0: 2}


# --- ranked picks ("least favorable of BOS, MIL, POR") --------------------------


@pytest.mark.parametrize("round", [1, 2])
@pytest.mark.parametrize("year", [2027, 2029, 2033])
def test_ranked_picks_share_out_exactly_the_value_of_their_picks(year, round):
    pool = [spot_chances(year, round, position) for position in (3, 15, 28)]
    ranked = [expected_value(ranked_chances(pool, rank), round) for rank in (1, 2, 3)]
    alone = [expected_value(chances, round) for chances in pool]
    assert ranked == sorted(ranked, reverse=True)
    assert ranked[0] > max(alone) and ranked[2] < min(alone)
    assert sum(ranked) == pytest.approx(sum(alone))


def test_ranked_pick_of_one_team_is_just_that_teams_pick():
    chances = spot_chances(2029, 1, 7)
    assert ranked_chances([chances], 1) == pytest.approx(chances)


@pytest.mark.parametrize(
    ("pool", "rank", "origin"),
    [
        (("BOS", "MIL", "POR"), 1, "most favorable of BOS, MIL, POR"),
        (("BOS", "MIL", "POR"), 2, "second most favorable of BOS, MIL, POR"),
        (("BOS", "MIL", "POR"), 3, "least favorable of BOS, MIL, POR"),
        (("LAL", "UTA"), 2, "less favorable of LAL, UTA"),
    ],
)
def test_ranked_pick_names(pool, rank, origin):
    ranked = PickInputs(1, 2029, 1, None, 1, True, "POR", 30 * M, pool=pool, pool_rank=rank)
    assert ranked.origin == origin
    assert ranked.name == f"2029 first-round pick ({origin})"


# --- Stepien rule -------------------------------------------------------------

ALL = [pick(y, y) for y in range(2027, 2034)]  # one first a year; the id is the year


def test_trading_every_other_first_is_fine():
    assert stepien_problem("CON", ALL, [ALL[0], ALL[2], ALL[4]], []) is None


def test_trading_two_firsts_in_a_row_is_blocked():
    assert "2028 or 2029" in stepien_problem("CON", ALL, [ALL[1], ALL[2]], [])


def test_getting_a_first_back_fixes_it():
    assert stepien_problem("CON", ALL, [ALL[1], ALL[2]], [pick(99, 2029, "REB")]) is None


def test_second_round_picks_do_not_matter():
    seconds = [pick(100 + y, y, round=2) for y in (2028, 2029)]
    assert stepien_problem("CON", ALL + seconds, seconds, []) is None


def test_a_gap_that_was_already_there_does_not_block_other_trades():
    missing = [p for p in ALL if p.draft_year not in (2028, 2029)]
    assert stepien_problem("CON", missing, [pick(100, 2031, round=2)], []) is None


# --- picks in trades ----------------------------------------------------------


def test_a_first_can_turn_a_no_into_a_yes():
    starter, target = player(1, 0.13, 20 * M), player(2, 0.14, 20 * M)
    _, without = judge_trade(CONTENDER, [starter], REBUILDER, [target], TODAY)
    _, with_pick = judge_trade(CONTENDER, [starter], REBUILDER, [target], TODAY, a_picks=[pick(1, 2029, value=60 * M)])
    assert not without.accepts
    assert with_pick.accepts
    assert [p.name for p in with_pick.gets] == ["Player 1", "CON 2029 first-round pick"]


def test_finder_adds_picks_only_when_needed_and_agrees_with_the_judge():
    roster = [player(1, 0.13, 20 * M), player(3, 0.16, 20 * M)]
    target = player(2, 0.14, 20 * M)
    mine = pick_packages(CONTENDER, REBUILDER, ALL, ALL)
    without = get_player(CONTENDER, roster, REBUILDER, target, 1, TODAY)
    ideas = get_player(CONTENDER, roster, REBUILDER, target, 1, TODAY, mine)
    assert len(ideas) > len(without)
    by_player = {i.you_send[0].nba_player_id: i for i in ideas}
    assert by_player[1].you_send_picks  # not good enough alone
    assert not by_player[3].you_send_picks  # already enough
    for idea in ideas:
        me, them = judge_trade(
            CONTENDER, idea.you_send, REBUILDER, idea.you_get, TODAY, idea.you_send_picks, idea.you_get_picks
        )
        assert them.accepts
        assert (idea.your_net, idea.their_net) == (pytest.approx(me.net), pytest.approx(them.net))


def test_packages_leave_out_blocked_and_conditional_picks():
    picks = [ALL[1], ALL[2], pick(50, 2032, tradable=False)]
    groups = [{p.draft_year for p in package.picks} for package in pick_packages(CONTENDER, REBUILDER, picks, ALL).all]
    assert sorted(map(sorted, groups)) == [[2028], [2029]]  # not both: two years in a row


def package(gain: float, condition: bool = False) -> PickPackage:
    sent = pick(1, 2029, value=gain)
    return PickPackage((replace(sent, protected_top=5) if condition else sent,), gain, gain, gain)


@pytest.mark.parametrize(
    ("plain", "conditional", "chosen"),
    [
        (20, 17, 20),  # only saves $3M: keep it simple
        (40, 17, 17),  # saves $23M
        (None, 17, 17),  # no plain pick does it
        (20, 5, 20),  # the protected one isn't enough
    ],
)
def test_a_condition_is_only_used_when_it_really_helps(plain, conditional, chosen):
    options = [package(conditional * M, condition=True)] + ([package(plain * M)] if plain else [])
    found = Packages(options).smallest(10 * M, lambda p: p.gain >= 10 * M)
    assert found.gain == chosen * M


def test_a_package_has_at_most_one_condition_and_no_pick_twice():
    def first(pid, year, team, owner):
        chances = spot_chances(year, 1, 10)
        return PickInputs(pid, year, 1, team, owner, True, team, expected_value(chances, 1), chances=chances)

    mine = [first(1, 2029, "CON", 1), first(2, 2029, "XYZ", 1), first(3, 2031, "CON", 1)]
    theirs = [first(4, 2029, "REB", 2)]
    found = pick_packages(CONTENDER, REBUILDER, mine, mine + theirs, theirs, conditions=True).all
    names = {p.name for package in found for p in package.picks}
    assert "swap rights on the CON 2029 first-round pick" in names
    assert "better of the CON and XYZ 2029 first-round picks" in names
    assert "CON 2031 first-round pick (top-5 protected)" in names
    for package in found:
        assert sum(p.has_condition for p in package.picks) <= 1
        used = [i for p in package.picks for i in (p.pick_id, p.pair_pick_id) if i is not None]
        assert len(used) == len(set(used))


# --- loading ------------------------------------------------------------------


def test_clean_pick_with_small_print_is_not_trusted():
    entry = {"y": 2027, "r": 1, "orig": "NYK", "holder": "NOP", "kind": "owned", "notes": ["ESPN: top-16 protected"]}
    built = build_pick(entry, {"NYK": 1, "NOP": 2})
    assert built.terms is PickTerms.CONDITIONAL
    assert (built.original_team_id, built.owner_team_id) == (1, 2)
    assert build_pick(entry | {"notes": []}, {"NYK": 1, "NOP": 2}).terms is PickTerms.CLEAN


def test_ranked_groups_are_well_formed():
    slots = [(g.draft_year, g.round, t) for g in RANKED_GROUPS for t in g.teams]
    assert len(slots) == len(set(slots))  # no pick is in two groups
    assert all(len(g.teams) == len(g.owners) for g in RANKED_GROUPS)


GROUP = RankedGroup(2029, 1, ("BOS", "MIL", "POR"), ("POR", "WAS", "POR"))


def source_rows(**holders: str) -> list[dict]:
    return [{"y": 2029, "r": 1, "orig": t, "holder": h, "kind": "cond"} for t, h in holders.items()]


def test_group_is_dropped_when_the_source_changes():
    assert still_matches(GROUP, source_rows(BOS="POR", MIL="POR", POR="WAS"))
    assert not still_matches(GROUP, source_rows(BOS="POR", MIL="CHI", POR="WAS"))  # traded again
    assert not still_matches(GROUP, source_rows(BOS="POR", POR="WAS"))


def test_ranked_picks_replace_the_picks_they_are_made_of():
    ids = {"BOS": 1, "MIL": 2, "POR": 3, "WAS": 4}
    rows = source_rows(BOS="POR", MIL="POR", POR="WAS", WAS="WAS")
    built = build_all(rows, ids)
    assert len(built) == len(rows)
    assert [(p.pool_rank, p.owner_team_id) for p in built if p.pool_rank] == [(1, 3), (2, 4), (3, 3)]
    assert [p.original_team_id for p in built if not p.pool_rank] == [4]


def test_reloading_picks_keeps_their_ids():
    def pick(year: int, owner: int, pick_id: int | None = None) -> DraftPick:
        return DraftPick(
            pick_id=pick_id, draft_year=year, round=1, original_team_id=1, owner_team_id=owner, terms=PickTerms.CLEAN
        )

    traded, gone, new = pick(2027, owner=1, pick_id=50), pick(2028, owner=1, pick_id=51), pick(2029, owner=1)
    to_add, to_delete = update_picks([traded, gone], [pick(2027, owner=2), new])
    assert (traded.pick_id, traded.owner_team_id) == (50, 2)  # same row, new owner
    assert to_add == [new]
    assert to_delete == [gone]


def test_a_pick_far_away_is_worth_less_to_every_team():
    def pick(year):
        return PickInputs(year, year, 1, "GSW", 1, tradable=True, guaranteed_to="GSW", market_value=30_000_000)

    for direction in TeamDirection:
        team = TeamProfile("ANY", direction)
        assert 0 < pick_value(pick(2033), team) < pick_value(pick(2028), team)


@pytest.mark.parametrize("direction", list(TeamDirection))
def test_no_team_gives_a_pick_away_for_less_than_its_price(direction):
    team = TeamProfile("X", direction)
    far = PickInputs(1, 2033, 1, "GSW", 1, tradable=True, guaranteed_to="GSW", market_value=30_000_000)
    assert pick_cost(far, team) >= far.market_value > pick_value(far, team)
