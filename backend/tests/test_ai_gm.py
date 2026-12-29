"""Tests for the AI GM module (app/ai_gm.py), without calling Claude.

The Claude part can't be unit-tested cheaply (it costs money and words change
every run), so these test everything around it: the fallback sentences, the
player profile Claude reads, and that any failure falls back instead of crashing.
"""

import json
from datetime import date
from dataclasses import replace
from types import SimpleNamespace

import anthropic
import pytest

import app.ai_gm as ai_gm
from app.ai_gm import counter_sentence, fallback_explanation, fallback_reply, gm_reply, player_profile
from app.config import settings
from app.models import TeamDirection
from app.valuation.counter import Counter
from app.valuation.injury_severity import CurrentInjury
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile
from app.valuation.trade import ACCEPT_MARGIN, PlayerValue, TeamVerdict

M = 1_000_000
TODAY = date(2026, 12, 20)
TEAM = TeamProfile("TST", TeamDirection.CONTENDING)


def verdict(gets: list[str], gives: list[str], net: float) -> TeamVerdict:
    """A made-up verdict. Player values don't matter to the sentences, only net does."""
    return TeamVerdict(
        team="TST",
        gets=[PlayerValue(name, 0.0) for name in gets],
        gives=[PlayerValue(name, 0.0) for name in gives],
        net=net,
        accepts=net >= ACCEPT_MARGIN,
    )


# --- fallback_explanation: one test per case --------------------------------


@pytest.mark.parametrize(
    ("gets", "gives", "net", "expected"),
    [
        (["A"], ["B"], 18.4 * M, "Deal. Getting A is worth $18.4M more to us than B."),
        ([], ["B"], 79 * M, "Deal. We're happy to move B; clearing that contract is worth $79.0M to us."),
        (["A"], [], 32 * M, "Deal. Getting A for nothing is worth $32.0M to us."),
        (["A"], ["B"], -25.7 * M, "We'll pass. Giving up B for A would cost us $25.7M in value."),
        ([], ["B"], -13.9 * M, "We'll pass. We'd be giving up B and getting nothing back."),
        (["A"], [], -104.7 * M, "We'll pass, even for free. Taking on A would cost us $104.7M in value."),
    ],
    ids=["accept", "accept_salary_dump", "accept_free_player", "decline", "decline_nothing_back", "decline_even_free"],
)
def test_fallback_sentences(gets, gives, net, expected):
    assert fallback_explanation(verdict(gets, gives, net)) == expected


STAY, NEW = SimpleNamespace(name="Al"), SimpleNamespace(name="Bo")
PICK = PickInputs(1, 2029, 1, "GSW", 1, True, "GSW", 30 * M)


@pytest.mark.parametrize(
    ("add", "keep", "withhold", "expected"),
    [
        ([PICK], [], [], "If you add the GSW 2029 first-round pick, we have a deal."),
        ([NEW], [STAY], [], "If you send Bo instead of Al, we have a deal."),
        ([], [], [STAY], "If you let us keep Al, we have a deal."),
        ([NEW, PICK], [], [STAY], "If you add Bo and the GSW 2029 first-round pick and let us keep Al, we have a deal."),
    ],
)
def test_counter_sentences(add, keep, withhold, expected):
    counter = Counter(offer=None, your_net=0, their_net=0, you_add=add, you_keep=keep, they_keep=withhold)
    assert counter_sentence(counter) == expected
    assert fallback_reply(verdict(["A"], ["B"], -25.7 * M), counter).endswith(" " + expected)


def test_claude_is_told_about_the_counter_only_when_there_is_one():
    no = verdict(["A"], ["B"], -25.7 * M)
    counter = Counter(offer=None, your_net=0, their_net=0, you_add=[PICK], you_keep=[], they_keep=[])
    assert '"counteroffer"' in ai_gm._trade_brief(TEAM, no, [], counter)
    assert "GSW 2029 first-round pick" in ai_gm._trade_brief(TEAM, no, [], counter)
    assert '"counteroffer"' not in ai_gm._trade_brief(TEAM, no, [])


def test_brief_says_which_way_a_bad_contract_goes():
    # The Pelicans once said they were "moving off" Draymond Green's contract in a trade FOR him.
    trade = verdict(["Arriving"], ["Leaving"], 10 * M)
    trade.gets[0].value = trade.gives[0].value = -5 * M
    brief = json.loads(ai_gm._trade_brief(TEAM, trade, []).split("\n", 1)[1])
    assert "TAKE ON" in brief["you_would_get"][0]["meaning"]
    assert "GET RID OF" in brief["you_would_give"][0]["meaning"]


def test_brief_says_how_long_each_contract_is():
    # The Wizards once said Draymond Green's last season was "too much money for too many years".
    player = PlayerInputs(1, "Expiring", 1, 36, [0.08] * 6, [0.7] * 6, {CURRENT_SEASON: 28 * M})
    brief = json.loads(ai_gm._trade_brief(TEAM, verdict(["Expiring"], [], -5 * M), [player]).split("\n", 1)[1])
    assert brief["you_would_get"][0]["seasons_left"] == 1


def test_fallback_joins_names():
    text = fallback_explanation(verdict(["A", "B", "C"], ["D", "E"], 10 * M))
    assert text == "Deal. Getting A, B, and C is worth $10.0M more to us than D and E."


def test_fallback_never_shows_minus_sign():
    assert "-" not in fallback_explanation(verdict(["A"], ["B"], -25.7 * M))


# --- player_profile -----------------------------------------------------------


def make_player(salaries: list[int]) -> PlayerInputs:
    return PlayerInputs(
        nba_player_id=1,
        name="Test Player",
        nba_team_id=1,
        age=30,
        skills=[0.18, 0.12, 0.08, 0.05, 0.05, 0.05],
        availability=[0.77, 1.0, 1.0, 1.0, 1.0, 1.0],
        salaries={CURRENT_SEASON + i: s for i, s in enumerate(salaries)},
    )


def test_profile_stops_when_contract_ends():
    profile = player_profile(make_player([30 * M, 30 * M]), TEAM, TODAY)
    assert [s["season"] for s in profile["seasons"]] == [CURRENT_SEASON, CURRENT_SEASON + 1]
    assert profile["seasons_left"] == 2
    assert profile["restricted_free_agent_after"] is False


def test_profile_is_readable():
    first = player_profile(make_player([30 * M, 30 * M, 30 * M, 30 * M]), TEAM, TODAY)["seasons"]
    assert [s["level"] for s in first] == ["star", "starter", "rotation", "bench"]
    assert first[0]["available"] == 77  # a percent, not 0.77
    assert isinstance(player_profile(make_player([30 * M]), TEAM, TODAY)["value_to_your_team"], int)


def test_profile_tells_the_gm_how_serious_an_injury_is():
    player = make_player([30 * M])
    assert player_profile(player, TEAM, TODAY)["injury"] is None
    player.injury = CurrentInjury("Torn ACL", None)
    assert player_profile(player, TEAM, TODAY)["injury"] == {
        "type": "Torn ACL",
        "severity": "major",
        "expected_return": "unknown",
    }


def test_profile_with_no_contract():
    profile = player_profile(make_player([]), TEAM, TODAY)
    assert profile["seasons"] == []
    assert profile["value_to_your_team"] == 0


# --- gm_reply: when Claude is or isn't available ------------------------------


def test_switched_off_uses_fallback(monkeypatch):
    monkeypatch.setattr(settings, "ai_gm_enabled", False)
    reply = gm_reply(TEAM, verdict(["A"], ["B"], 10 * M), [], TODAY)
    assert reply.source == "fallback"


@pytest.mark.parametrize(
    "error",
    [
        anthropic.APIConnectionError(request=None),  # network down
        anthropic.CredentialsError("not signed in"),  # no `ant auth login` and no key
        ai_gm.AIGMError("stopped with refusal"),  # Claude answered with nothing usable
    ],
)
def test_claude_failure_uses_fallback(monkeypatch, error):
    """Make the Claude call fail: the visitor still gets an answer."""
    monkeypatch.setattr(settings, "ai_gm_enabled", True)

    def broken(*args, **kwargs):
        raise error

    monkeypatch.setattr(ai_gm, "_ask_claude", broken)
    v = verdict(["A"], ["B"], 10 * M)
    reply = gm_reply(TEAM, v, [], TODAY)
    assert reply.source == "fallback"
    assert reply.message == fallback_explanation(v)


def test_claude_answer_is_used(monkeypatch):
    monkeypatch.setattr(settings, "ai_gm_enabled", True)
    monkeypatch.setattr(ai_gm, "_ask_claude", lambda *args: "Love this deal.")
    reply = gm_reply(TEAM, verdict(["A"], ["B"], 10 * M), [], TODAY)
    assert (reply.source, reply.message) == ("ai", "Love this deal.")


def test_daily_limit_reached_uses_fallback(monkeypatch):
    monkeypatch.setattr(settings, "ai_gm_enabled", True)
    monkeypatch.setattr(ai_gm, "_ask_claude", lambda *args: "Love this deal.")
    reply = gm_reply(TEAM, verdict(["A"], ["B"], 10 * M), [], TODAY, ai_allowed=False)
    assert reply.source == "fallback"


def test_fallback_says_so_when_it_wants_more_for_the_best_player():
    v = verdict(gets=["Role Player", "Pick"], gives=["Star"], net=12 * ai_gm.M)
    v.accepts, v.needs, v.best_given = False, 30 * ai_gm.M, "Star"
    text = ai_gm.fallback_explanation(v)
    assert "more for Star" in text
    assert "cost us" not in text  # they'd gain value, just not enough


def test_fallback_says_so_when_they_just_got_him():
    v = verdict(gets=["Pick"], gives=["Newcomer"], net=12 * ai_gm.M)
    v.accepts, v.needs, v.just_joined = False, 25 * ai_gm.M, ["Newcomer"]
    assert "only just committed to Newcomer" in ai_gm.fallback_explanation(v)


def test_counter_can_ask_for_the_pick_without_its_protection():
    offered = replace(PICK, protected_top=5)
    counter = Counter(offer=None, your_net=0, their_net=0, you_add=[PICK], you_keep=[offered], they_keep=[])
    assert counter_sentence(counter) == "If you send the GSW 2029 first-round pick with no conditions, we have a deal."
    assert '"they_drop_the_conditions_on"' in ai_gm._trade_brief(TEAM, verdict(["A"], ["B"], -M), [], counter)
