"""Tests for the web API (app/main.py).

These send real HTTP requests to the app with FastAPI's TestClient: no server
needs to be running, the client calls the app directly. Unlike the other test
files, they read the real database (Docker Postgres with the loaded data), so
they check the whole path: JSON in -> database -> value model -> JSON out.

If the database isn't up, every test here is skipped instead of failing.

The players and teams below are real ones from the loaded data:
"""

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import text

from app.config import settings
from app.db import SessionLocal
from app.main import app

CURRY = 201939  # GSW
LEBRON = 2544  # not on GSW
ANTHONY_DAVIS = 203076  # WAS


@pytest.fixture(scope="module")
def client() -> TestClient:
    """One TestClient for the whole file; skip everything if Postgres is down."""
    try:
        with SessionLocal() as session:
            session.execute(text("select 1"))
    except Exception:
        pytest.skip("database is not running (start it with docker)")
    return TestClient(app)


@pytest.fixture(autouse=True)
def no_claude(monkeypatch):
    """Never call Claude from tests, even if you're signed in or .env has a key:
    it costs money and gives a different sentence every time. With the AI GM
    switched off, the GM uses the template fallback.

    autouse=True: every test in this file gets this without asking for it.
    monkeypatch: changes a value for one test only, then puts it back.
    """
    monkeypatch.setattr(settings, "ai_gm_enabled", False)


def trade(team_a: str, a_sends: list[int], team_b: str, b_sends: list[int]) -> dict:
    """The JSON body for POST /trades."""
    return {"team_a": team_a, "team_a_sends": a_sends, "team_b": team_b, "team_b_sends": b_sends}


# --- read endpoints ---------------------------------------------------------


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_teams_lists_all_30(client):
    teams = client.get("/teams").json()
    assert len(teams) == 30
    assert {"nba_team_id", "abbreviation", "city", "nickname", "direction"} == set(teams[0])


def test_roster_includes_curry(client):
    roster = client.get("/teams/gsw/roster").json()  # lowercase on purpose
    assert CURRY in [p["nba_player_id"] for p in roster]


def test_roster_unknown_team_is_404(client):
    assert client.get("/teams/XYZ/roster").status_code == 404


# --- POST /trades: good trades ----------------------------------------------


def test_trade_response_shape(client):
    response = client.post("/trades", json=trade("GSW", [CURRY], "WAS", [ANTHONY_DAVIS]))
    assert response.status_code == 200
    body = response.json()
    assert body["team_a"]["team"] == "GSW"
    assert body["team_b"]["team"] == "WAS"
    assert [p["name"] for p in body["team_a"]["gives"]] == ["Stephen Curry"]
    assert [p["name"] for p in body["team_a"]["gets"]] == ["Anthony Davis"]
    # what one team gives is exactly what the other gets
    assert [p["name"] for p in body["team_b"]["gets"]] == ["Stephen Curry"]


def test_trade_dollars_are_whole_numbers(client):
    body = client.post("/trades", json=trade("GSW", [CURRY], "WAS", [ANTHONY_DAVIS])).json()
    for verdict in (body["team_a"], body["team_b"]):
        assert isinstance(verdict["net"], int)
        for p in verdict["gets"] + verdict["gives"]:
            assert isinstance(p["value"], int)


def test_net_is_gets_minus_gives(client):
    body = client.post("/trades", json=trade("GSW", [CURRY], "WAS", [ANTHONY_DAVIS])).json()
    for verdict in (body["team_a"], body["team_b"]):
        gets = sum(p["value"] for p in verdict["gets"])
        gives = sum(p["value"] for p in verdict["gives"])
        assert verdict["net"] == pytest.approx(gets - gives, abs=2)  # each value was rounded on its own


def test_giving_away_a_star_for_nothing_is_declined(client):
    body = client.post("/trades", json=trade("gsw", [CURRY], "UTA", [])).json()
    gsw = body["team_a"]
    assert gsw["gets"] == []
    assert gsw["net"] < 0
    assert gsw["accepts"] is False


def test_team_b_gm_replies_with_fallback(client):
    """Only team B has an AI GM; with no key its reply comes from the template."""
    body = client.post("/trades", json=trade("GSW", [CURRY], "UTA", [])).json()
    assert body["gm_source"] == "fallback"
    assert body["gm_message"].startswith("We'll pass")  # UTA declines
    assert "Stephen Curry" in body["gm_message"]


def test_gm_speaks_for_team_b_not_team_a(client):
    """GSW (team A) accepts Davis-for-nothing; WAS (team B) accepts too, and the reply is WAS's."""
    body = client.post("/trades", json=trade("GSW", [], "WAS", [ANTHONY_DAVIS])).json()
    # WAS's salary-dump sentence, not GSW's "Getting Anthony Davis for nothing" one
    assert body["gm_message"].startswith("Deal. We're happy to move Anthony Davis")


# --- POST /trades: bad requests ---------------------------------------------


def test_same_team_on_both_sides_is_400(client):
    response = client.post("/trades", json=trade("GSW", [], "gsw", []))
    assert response.status_code == 400


def test_empty_trade_is_400(client):
    response = client.post("/trades", json=trade("GSW", [], "UTA", []))
    assert response.status_code == 400


def test_unknown_team_is_404(client):
    response = client.post("/trades", json=trade("XYZ", [], "GSW", [CURRY]))  # only ONE thing wrong
    assert response.status_code == 404
    assert "XYZ" in response.json()["detail"]


def test_unknown_player_id_is_400(client):
    response = client.post("/trades", json=trade("GSW", [1], "UTA", []))
    assert response.status_code == 400


def test_player_on_another_team_is_400_and_named(client):
    response = client.post("/trades", json=trade("GSW", [LEBRON], "UTA", []))
    assert response.status_code == 400
    assert "LeBron James" in response.json()["detail"]


def test_player_on_another_team_is_caught_on_team_b_side(client):
    response = client.post("/trades", json=trade("GSW", [], "UTA", [CURRY]))
    assert response.status_code == 400
    assert "Stephen Curry" in response.json()["detail"]


def test_same_player_twice_is_400(client):
    response = client.post("/trades", json=trade("GSW", [CURRY, CURRY], "UTA", []))
    assert response.status_code == 400
    assert "twice" in response.json()["detail"]


@pytest.mark.parametrize(
    "body",
    [
        {"team_a": "GSW", "team_a_sends": ["curry"], "team_b": "UTA", "team_b_sends": []},  # not an int
        {"team_a": "GSW", "team_a_sends": [CURRY], "team_b": "UTA"},  # field missing
        {},
    ],
)
def test_malformed_json_is_422(client, body):
    """Pydantic rejects these before our code even runs."""
    assert client.post("/trades", json=body).status_code == 422
