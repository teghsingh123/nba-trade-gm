"""Tests for the trade evaluator (app/valuation/trade.py).

These are the rules from the project brief, written as code. They use
made-up players built from a few readable numbers, not the database.
"""

from dataclasses import replace
from datetime import date

import pytest

from app.models import TeamDirection
from app.valuation.aging import project_skill
from app.valuation.availability import availability_by_season, expected_games_share
from app.valuation.contract_signal import skill_with_contract
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile, value_to_team
from app.valuation.trade import ACCEPT_MARGIN, EXTRA_PLAYER_COST, can_replace, judge_side, judge_trade, needed_back, net_needed, new_player_extra

M = 1_000_000
TODAY = date(2026, 12, 19)  # fixed, so the tests don't change as real time passes
SEASONS = 6


def make_player(name: str, skill: float, age: int, salaries: list[float], back_on: date | None = None) -> PlayerInputs:
    """A made-up player: skill now, age, salary for each season from this one on, optional injury return date."""
    healthy = availability_by_season(back_on, TODAY, SEASONS)
    games_share = expected_games_share([], {}, age, SEASONS)  # misses as many games as most players his age
    return PlayerInputs(
        nba_player_id=hash(name),
        name=name,
        nba_team_id=None,
        age=age,
        skills=project_skill(skill, age, SEASONS),
        availability=[h * g for h, g in zip(healthy, games_share)],
        salaries={CURRENT_SEASON + i: int(s) for i, s in enumerate(salaries)},
    )


def team(direction: TeamDirection, **flags) -> TeamProfile:
    return TeamProfile(direction.value.upper()[:3], direction, **flags)


# A star in his prime on a fair long contract.
STAR = make_player("Prime Star", skill=0.19, age=26, salaries=[40 * M] * 4)
# An aging star on a short, big contract.
OLD_STAR = make_player("Old Star", skill=0.18, age=33, salaries=[45 * M] * 2)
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


def test_rebuilding_team_takes_a_young_near_all_star_for_free():
    # Chet Holmgren's real numbers: 24, near-All-Star, a rising max extension, out until Jan 2.
    young_star = make_player(
        "Young Big", skill=0.183, age=24,
        salaries=[41.5 * M, 44.8 * M, 48.1 * M, 51.5 * M, 54.8 * M], back_on=date(2027, 1, 2),
    )
    young_star.minutes_share = 0.78
    rebuilding, _ = judge_trade(team(TeamDirection.REBUILDING), [], team(TeamDirection.CONTENDING), [young_star], TODAY)
    assert rebuilding.accepts


def test_two_role_players_do_not_add_up_to_a_superstar():
    # The trade that exposed the old model: Josh Giddey + Tre Jones for Shai
    # Gilgeous-Alexander. Real skill, age, minutes and contracts as of Dec 2026.
    sga = make_player("Superstar", skill=0.308, age=28, salaries=[40.8 * M, 61.0 * M, 65.9 * M, 70.8 * M, 75.6 * M])
    giddey = make_player("Starter", skill=0.132, age=24, salaries=[25 * M] * 3)
    jones = make_player("Backup", skill=0.138, age=27, salaries=[8 * M] * 2)
    sga.minutes_share, giddey.minutes_share, jones.minutes_share = 0.93, 0.84, 0.66

    okc, _ = judge_trade(team(TeamDirection.CONTENDING), [sga], team(TeamDirection.SELLING), [giddey, jones], TODAY)
    assert not okc.accepts
    assert okc.net < -100 * M  # not even close


def test_young_star_is_not_traded_for_a_38_year_old_star():
    # Anthony Edwards + Ayo Dosunmu for Stephen Curry. Real numbers as of Dec 2026.
    # Curry rates higher today, but he's 38, misses games and has little time left.
    edwards = make_player("Young Star", skill=0.218, age=25, salaries=[48.9 * M, 52.4 * M, 55.8 * M])
    dosunmu = make_player("Role Player", skill=0.113, age=27, salaries=[19 * M, 21 * M, 22 * M, 24 * M, 25 * M])
    curry = make_player("Old Superstar", skill=0.243, age=38, salaries=[62.6 * M, 56 * M, 60 * M])
    edwards.minutes_share, dosunmu.minutes_share, curry.minutes_share = 0.95, 0.82, 0.83
    contending = team(TeamDirection.CONTENDING)

    with_dosunmu, _ = judge_trade(contending, [edwards, dosunmu], contending, [curry], TODAY)
    alone, _ = judge_trade(contending, [edwards], contending, [curry], TODAY)
    assert with_dosunmu.net < -50 * M
    assert alone.net < -50 * M


def test_good_starter_is_not_dumped_for_a_fading_veteran():
    # Draymond Green for Lauri Markkanen + Jusuf Nurkic. Real numbers as of Dec 2026.
    # Utah is tanking, but Markkanen still has a price other teams would pay.
    markkanen = make_player("Good Starter", skill=0.155, age=29, salaries=[46.1 * M, 49.8 * M, 53.5 * M])
    nurkic = make_player("Backup Big", skill=0.124, age=32, salaries=[10.6 * M, 11.4 * M])
    draymond = make_player("Fading Vet", skill=0.076, age=36, salaries=[27.7 * M])
    markkanen.minutes_share, nurkic.minutes_share, draymond.minutes_share = 0.87, 0.65, 0.76

    utah, _ = judge_trade(team(TeamDirection.TANKING), [markkanen, nurkic], team(TeamDirection.ALL_IN), [draymond], TODAY)
    assert not utah.accepts
    assert utah.net < -10 * M


def test_starter_on_a_long_deal_is_not_swapped_for_a_fading_veteran():
    # Draymond Green for Toumani Camara + Micah Potter. Camara's skill includes his
    # contract (see contract_signal.py): on stats alone, Portland said yes.
    contract = [18.1 * M, 19.5 * M, 21 * M, 22.4 * M]
    stats_skill = 0.076
    skill = skill_with_contract(stats_skill, {CURRENT_SEASON + i: int(s) for i, s in enumerate(contract)})
    camara = make_player("Defender", skill=skill, age=26, salaries=contract)
    potter = make_player("Bench Big", skill=0.083, age=28, salaries=[2.8 * M])
    draymond = make_player("Fading Vet", skill=0.076, age=36, salaries=[27.7 * M])
    camara.minutes_share, potter.minutes_share, draymond.minutes_share = 0.91, 0.46, 0.76

    portland, _ = judge_trade(team(TeamDirection.BUYING), [camara, potter], team(TeamDirection.ALL_IN), [draymond], TODAY)
    assert not portland.accepts
    assert portland.net < -10 * M


def test_nobody_gives_away_a_star_on_a_max_contract():
    # Devin Booker's numbers: a fairly paid star used to have NEGATIVE value.
    star = make_player("Max Star", skill=0.182, age=30, salaries=[57.1 * M, 61.0 * M, 64.1 * M, 69.2 * M])
    owner, _ = judge_trade(team(TeamDirection.RETOOLING), [star], team(TeamDirection.CONTENDING), [], TODAY)
    assert not owner.accepts


def test_tanking_team_sells_a_good_veteran_instead_of_giving_him_away():
    # Lauri Markkanen's situation in Utah: no use to a tanking team, but others would pay for him.
    tanking = team(TeamDirection.TANKING)
    assert value_to_team(OLD_STAR.skills, OLD_STAR.availability, OLD_STAR.salaries, TODAY, tanking) < 0
    owner, _ = judge_trade(tanking, [OLD_STAR], team(TeamDirection.CONTENDING), [], TODAY)
    assert not owner.accepts


# --- extra for the best player in the trade ------------------------------------


def test_giving_up_the_best_player_needs_extra():
    assert net_needed(100 * M, 40 * M) > net_needed(100 * M, 80 * M) > ACCEPT_MARGIN


def test_no_extra_when_the_best_player_comes_back_or_a_bad_contract_leaves():
    assert net_needed(60 * M, 70 * M) == ACCEPT_MARGIN
    assert net_needed(-20 * M, -5 * M) == ACCEPT_MARGIN


def test_a_pile_of_role_players_does_not_get_a_star():
    """The pieces add up to more than he's worth, but none of them is close to him."""
    role_players = [make_player(f"Role Player {n}", skill=0.13, age=25, salaries=[10 * M] * 4) for n in range(3)]
    _, owner = judge_trade(team(TeamDirection.BUYING), role_players, team(TeamDirection.BUYING), [STAR], TODAY)
    assert owner.net > ACCEPT_MARGIN
    assert not owner.accepts
    assert owner.best_given == "Prime Star"


# --- extra for taking back more players than it sends -------------------------


def test_a_team_wants_extra_to_take_back_more_players():
    """Boston gave up Derrick White and a first for three Dallas forwards."""
    one = make_player("One", 0.12, 28, [20 * M] * 2)
    three = [make_player(name, 0.09, 28, [6 * M] * 2) for name in ("A", "B", "C")]
    buying = team(TeamDirection.BUYING)
    gets_three, gets_one = judge_trade(buying, [one], buying, three, TODAY)
    assert (gets_three.crowding, gets_one.crowding) == (2 * EXTRA_PLAYER_COST, 0)
    alone = judge_side(buying, three[:1], [one], TODAY)
    assert gets_three.needs == pytest.approx(alone.needs + 2 * EXTRA_PLAYER_COST)


# --- extra for a player the team just got --------------------------------------


def test_a_team_wants_extra_for_a_player_it_just_got():
    kept = make_player("Kept", skill=0.12, age=24, salaries=[20 * M] * 4)
    new = replace(kept, name="New", just_joined=True)
    upgrade = make_player("Upgrade", skill=0.135, age=24, salaries=[20 * M] * 4)
    _, usual = judge_trade(team(TeamDirection.BUYING), [upgrade], team(TeamDirection.BUYING), [kept], TODAY)
    _, just_got = judge_trade(team(TeamDirection.BUYING), [upgrade], team(TeamDirection.BUYING), [new], TODAY)
    assert just_got.net == pytest.approx(usual.net)
    assert just_got.needs == pytest.approx(usual.needs + 20 * M)
    assert (usual.just_joined, just_got.just_joined) == ([], ["New"])


def test_no_extra_for_a_new_player_on_a_one_year_deal():
    assert new_player_extra(replace(make_player("Rental", 0.12, 30, [15 * M]), just_joined=True), 30 * M) == 0


def test_the_extra_goes_by_the_new_deal_not_this_seasons_salary():
    extended = replace(make_player("Extended", 0.12, 24, [6 * M, 19 * M, 21 * M]), just_joined=True)
    assert new_player_extra(extended, 50 * M) == pytest.approx(20 * M)


@pytest.mark.parametrize("value, extra", [(-8 * M, 0), (4 * M, 20 * M), (90 * M, 20 * M)])
def test_nobody_wants_extra_for_a_player_they_would_like_to_lose(value, extra):
    new = replace(make_player("New", 0.1, 27, [20 * M] * 3), just_joined=True)
    assert new_player_extra(new, value) == extra


def test_a_pick_replaces_a_veteran_but_not_a_young_player():
    """Chicago gave up Matas Buzelis for one first-round pick."""
    pick = PickInputs(1, 2027, 1, "GSW", 1, tradable=True, guaranteed_to="GSW", market_value=60 * M)
    young = make_player("Young", 0.11, 22, [6 * M] * 2)
    veteran = replace(young, name="Veteran", age=27)
    buying = team(TeamDirection.BUYING)
    for_young = judge_side(buying, [], [young], TODAY, picks_in=[pick])
    for_veteran = judge_side(buying, [], [veteran], TODAY, picks_in=[pick])
    assert (for_young.best_given, for_young.needed_back) == ("Young", "player")
    assert for_young.needs > for_veteran.needs == ACCEPT_MARGIN


def test_only_a_star_replaces_a_star_in_his_prime():
    """Indiana gave up Tyrese Haliburton for Jabari Smith Jr., a role player on a fair deal."""
    role_player = make_player("Role Player", 0.12, 26, [15 * M] * 4)
    pick = PickInputs(1, 2027, 1, "GSW", 1, tradable=True, guaranteed_to="GSW", market_value=60 * M)
    assert needed_back(STAR) == "star"
    assert can_replace(OLD_STAR, "star")
    assert not can_replace(role_player, "star") and not can_replace(pick, "star")
    assert needed_back(OLD_STAR) is None  # 33: his team can take a package

    verdict = judge_side(team(TeamDirection.BUYING), [role_player], [STAR], TODAY)
    assert verdict.needed_back == "star" and verdict.needs > ACCEPT_MARGIN
