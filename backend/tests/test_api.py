"""Tests for the web API (app/main.py).

These send real HTTP requests to the app with FastAPI's TestClient: no server
needs to be running, the client calls the app directly. Unlike the other test
files, they read the real database (Docker Postgres with the loaded data), so
they check the whole path: JSON in -> database -> value model -> JSON out.

If the database isn't up, every test here is skipped instead of failing.

The players and teams below are real ones from the loaded data:
"""

import uuid

from datetime import date

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import delete, select, text

from app.config import settings
from app.db import SessionLocal
from app.main import app
from app.models import Save, Team, Trade, TradeAsset

CURRY = 201939  # GSW; he signed an extension, so he can't be traded this season
PORZINGIS = 204001  # GSW
MOODY = 1630541  # GSW
SARR = 1642259  # Alex Sarr, WAS
LEBRON = 2544  # not on GSW
ANTHONY_DAVIS = 203076  # WAS
WILLIAMS = 1630172  # Patrick Williams, CHI; the model sees his long contract as a bad one
HOLMGREN = 1631096  # OKC
SCHRODER = 203471  # Dennis Schröder, CHA; his salary is close enough to Williams's to be a legal swap
GRANT = 203924  # Jerami Grant, MEM; a big contract that isn't worth much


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


# --- GET /players: search ---------------------------------------------------


def search(client, **filters) -> list[dict]:
    response = client.get("/players", params=filters)
    assert response.status_code == 200
    return response.json()


def test_search_without_filters_covers_every_team(client):
    assert len({p["team"] for p in search(client)}) == 30


def test_search_by_part_of_a_name(client):
    [curry] = [p for p in search(client, name="CURRY") if p["nba_player_id"] == CURRY]
    assert curry["team"] == "GSW"


def test_search_ignores_accents(client):
    assert "Luka Dončić" in [p["name"] for p in search(client, name="doncic")]


@pytest.mark.parametrize("position", ["G", "F", "C"])
def test_search_by_position_includes_mixed_positions(client, position):
    positions = {p["position"] for p in search(client, position=position)}
    assert all(position in p.split("-") for p in positions)
    assert any("-" in p for p in positions)  # "G-F" players too, not only "G"


def test_search_limits_are_inclusive(client):
    [curry] = [p for p in search(client, name="stephen curry")]
    age, salary = curry["age"], curry["salary_this_season"]
    assert search(client, name="stephen curry", max_age=age, max_salary=salary) == [curry]
    assert search(client, name="stephen curry", max_age=age - 1) == []
    assert search(client, name="stephen curry", max_salary=salary - 1) == []


def test_search_max_salary_leaves_out_unknown_salaries(client):
    players = search(client, max_salary=5_000_000)
    assert players
    assert all(p["salary_this_season"] is not None and p["salary_this_season"] <= 5_000_000 for p in players)


def test_search_healthy_only(client):
    everyone = search(client)
    healthy = search(client, healthy_only=True)
    assert healthy == [p for p in everyone if p["injury"] is None]


def test_search_is_sorted_by_salary(client):
    salaries = [p["salary_this_season"] or 0 for p in search(client)]
    assert salaries == sorted(salaries, reverse=True)


def test_search_no_match_is_an_empty_list(client):
    assert search(client, name="zzzz") == []


@pytest.mark.parametrize("filters", [{"position": "QB"}, {"max_age": "old"}, {"max_salary": -1}])
def test_search_bad_filter_is_422(client, filters):
    assert client.get("/players", params=filters).status_code == 422


# --- GET /free-agents -------------------------------------------------------


def test_free_agents_are_on_no_team(client):
    free_agents = client.get("/free-agents").json()
    if not free_agents:
        pytest.skip("free agents not loaded (run scripts.load_free_agents)")
    ids = [p["nba_player_id"] for p in free_agents]
    assert len(ids) == len(set(ids))  # two seasons of stats must not list a player twice
    assert not set(ids) & {p["nba_player_id"] for p in search(client)}


# --- POST /trade-finder -----------------------------------------------------


def find(client, team: str, player_id: int, **options) -> dict:
    response = client.post("/trade-finder", json={"team": team, "player_id": player_id, **options})
    assert response.status_code == 200
    return response.json()


def ids_of(players: list[dict]) -> list[int]:
    return [p["nba_player_id"] for p in players]


def terms_of(idea: dict) -> list[dict]:
    """The conditions on an idea's picks, the way /trades wants them."""
    keys = ("pick_id", "protected_top", "swap", "pair_pick_id", "pair_better")
    picks = idea["you_send_picks"] + idea["you_get_picks"]
    has_terms = [p for p in picks if p["swap"] or p["protected_top"] is not None or p["pair_pick_id"] is not None]
    return [{k: p[k] for k in keys} for p in has_terms]


def test_finder_can_leave_conditions_out(client):
    assert not any(terms_of(i) for i in find(client, "GSW", PORZINGIS, use_conditions=False)["ideas"])


def test_finder_ideas_are_accepted_by_the_real_trade_endpoint(client):
    """The promise of the whole screen: propose an idea and their GM says yes."""
    ideas = find(client, "GSW", ANTHONY_DAVIS, max_players=3)["ideas"]
    assert ideas
    with_terms = [i for i in find(client, "GSW", PORZINGIS)["ideas"] + ideas if terms_of(i)]
    for idea in ideas[:3] + with_terms[:3]:
        body = trade("GSW", ids_of(idea["you_send"]), idea["other_team"], ids_of(idea["you_get"]))
        body["team_a_picks"] = [p["pick_id"] for p in idea["you_send_picks"]]
        body["team_b_picks"] = [p["pick_id"] for p in idea["you_get_picks"]]
        body["pick_terms"] = terms_of(idea)
        assert client.post("/trades", json=body).json()["team_b"]["accepts"] is True


def test_finder_never_offers_players_you_keep(client):
    ideas = find(client, "GSW", ANTHONY_DAVIS, max_players=3, keep=[PORZINGIS])["ideas"]
    assert all(PORZINGIS not in ids_of(i["you_send"]) for i in ideas)


def test_finder_shops_your_own_player_to_other_teams(client):
    ideas = find(client, "GSW", PORZINGIS)["ideas"]
    assert ideas
    teams = [i["other_team"] for i in ideas]
    assert "GSW" not in teams and len(teams) == len(set(teams))
    assert all(ids_of(i["you_send"]) == [PORZINGIS] for i in ideas)


@pytest.mark.parametrize(
    "body, status",
    [
        ({"team": "XYZ", "player_id": CURRY}, 404),
        ({"team": "GSW", "player_id": 1}, 404),
        ({"team": "GSW", "player_id": CURRY, "max_players": 9}, 422),
        ({"team": "GSW", "player_id": CURRY, "with_players": [ANTHONY_DAVIS]}, 400),  # different teams
    ],
)
def test_finder_bad_requests(client, body, status):
    assert client.post("/trade-finder", json=body).status_code == status


def test_finder_trades_a_package_together(client):
    ideas = find(client, "GSW", PORZINGIS, with_players=[MOODY])["ideas"]
    assert ideas
    assert all(set(ids_of(i["you_send"])) == {PORZINGIS, MOODY} for i in ideas)


def test_finder_can_leave_picks_out(client):
    ideas = find(client, "GSW", ANTHONY_DAVIS, max_players=3, use_picks=False)["ideas"]
    assert all(i["you_send_picks"] == i["you_get_picks"] == [] for i in ideas)


# --- draft picks --------------------------------------------------------------


def picks_of(client, team: str) -> list[dict]:
    return client.get(f"/teams/{team}/picks").json()


def test_every_pick_has_one_owner(client):
    ids = [p["pick_id"] for t in client.get("/teams").json() for p in picks_of(client, t["abbreviation"])]
    if not ids:
        pytest.skip("picks not loaded (run scripts.load_picks)")
    assert len(ids) == len(set(ids)) == 30 * 2 * 7  # teams * rounds * drafts


def test_picks_unknown_team_is_404(client):
    assert client.get("/teams/XYZ/picks").status_code == 404


def pick_trade(client, team_a: str, picks: list[dict], team_b: str):
    return client.post("/trades", json=trade(team_a, [], team_b, []) | {"team_a_picks": [p["pick_id"] for p in picks]})


def test_free_pick_is_accepted_and_named(client):
    first = next(p for p in picks_of(client, "GSW") if p["round"] == 1 and p["tradable"])
    body = pick_trade(client, "GSW", [first], "UTA").json()
    assert body["team_b"]["accepts"] is True
    assert body["team_b"]["gets"][0]["name"] == first["name"]
    assert first["name"] in body["gm_message"]


def test_least_favorable_pick_can_be_traded(client):
    """Portland owns the best and worst of three 2029 firsts; Washington owns the middle one."""
    ranked = [p for p in picks_of(client, "POR") if p["origin"] == "least favorable of BOS, MIL, POR"]
    if not ranked:
        pytest.skip("that pick has changed hands")
    body = pick_trade(client, "POR", ranked, "UTA").json()
    assert body["team_b"]["accepts"] is True
    assert body["team_b"]["gets"][0]["name"] == "2029 first-round pick (least favorable of BOS, MIL, POR)"


def test_picks_that_cannot_be_traded_are_400(client):
    gsw = picks_of(client, "GSW")
    clean = [p for p in gsw if p["tradable"]]
    conditional = next(p for p in picks_of(client, "OKC") if not p["tradable"])
    assert "conditions" in pick_trade(client, "OKC", [conditional], "UTA").json()["detail"]
    assert "belong" in pick_trade(client, "UTA", clean[:1], "OKC").json()["detail"]
    assert "twice" in pick_trade(client, "GSW", [clean[0], clean[0]], "UTA").json()["detail"]
    firsts = [p for p in clean if p["round"] == 1]
    assert "two drafts in a row" in pick_trade(client, "GSW", firsts, "UTA").json()["detail"]


# --- POST /trades: good trades ----------------------------------------------


def test_trade_response_shape(client):
    response = client.post("/trades", json=trade("GSW", [PORZINGIS], "WAS", [SARR]))
    assert response.status_code == 200
    body = response.json()
    assert body["team_a"]["team"] == "GSW"
    assert body["team_b"]["team"] == "WAS"
    assert [p["name"] for p in body["team_a"]["gives"]] == ["Kristaps Porziņģis"]
    assert [p["name"] for p in body["team_a"]["gets"]] == ["Alex Sarr"]
    # what one team gives is exactly what the other gets
    assert [p["name"] for p in body["team_b"]["gets"]] == ["Kristaps Porziņģis"]


def test_a_player_who_just_signed_cannot_be_traded(client):
    if date.today() >= date(2027, 2, 12):
        pytest.skip("Curry's wait is over")
    response = client.post("/trades", json=trade("GSW", [CURRY], "WAS", [ANTHONY_DAVIS]))
    assert response.status_code == 400
    assert "Stephen Curry just signed" in response.json()["detail"]


def test_trade_dollars_are_whole_numbers(client):
    body = client.post("/trades", json=trade("GSW", [PORZINGIS], "WAS", [SARR])).json()
    for verdict in (body["team_a"], body["team_b"]):
        assert isinstance(verdict["net"], int)
        for p in verdict["gets"] + verdict["gives"]:
            assert isinstance(p["value"], int)


def test_net_is_gets_minus_gives(client):
    body = client.post("/trades", json=trade("GSW", [PORZINGIS], "WAS", [SARR])).json()
    for verdict in (body["team_a"], body["team_b"]):
        gets = sum(p["value"] for p in verdict["gets"])
        gives = sum(p["value"] for p in verdict["gives"])
        assert verdict["net"] == pytest.approx(gets - gives, abs=2)  # each value was rounded on its own


def test_giving_away_a_star_for_a_bad_contract_is_declined(client):
    body = client.post("/trades", json=trade("okc", [HOLMGREN], "MEM", [GRANT])).json()
    okc = body["team_a"]
    assert okc["net"] < 0
    assert okc["accepts"] is False


def test_their_counteroffer_is_a_trade_they_accept(client):
    """CHI offers Patrick Williams for Dennis Schröder. CHA wants something extra; give them exactly that."""
    body = client.post("/trades", json=trade("CHI", [WILLIAMS], "CHA", [SCHRODER])).json()
    counter = body["counter"]
    assert counter is not None
    assert body["gm_message"].endswith("we have a deal.")

    again = trade("CHI", ids_of(counter["team_a_sends"]), "CHA", ids_of(counter["team_b_sends"]))
    again["team_a_picks"] = [p["pick_id"] for p in counter["team_a_picks"]]
    again["team_b_picks"] = [p["pick_id"] for p in counter["team_b_picks"]]
    answer = client.post("/trades", json=again).json()
    assert answer["team_b"]["accepts"] is True
    assert answer["counter"] is None  # nothing left to ask for
    assert (answer["team_a"]["net"], answer["team_b"]["net"]) == (counter["team_a_net"], counter["team_b_net"])


def test_the_reasons_add_up_to_the_real_numbers(client, monkeypatch):
    def not_allowed(*args):
        raise AssertionError("explaining a trade asked for an AI call")

    monkeypatch.setattr("app.main.may_use_ai", not_allowed)
    offer = trade("CHI", [WILLIAMS], "CHA", [SCHRODER])
    offer["team_a_picks"] = [next(p["pick_id"] for p in picks_of(client, "CHI") if p["tradable"])]
    why = client.post("/trades/explain", json=offer).json()
    monkeypatch.undo()
    monkeypatch.setattr(settings, "ai_gm_enabled", False)
    answer = client.post("/trades", json=offer).json()

    for side in ("team_a", "team_b"):
        assert why[side]["net"] == answer[side]["net"]
        assert why[side]["accepts"] == answer[side]["accepts"]
        assert sum(line["amount"] for line in why[side]["needs_lines"]) == pytest.approx(why[side]["needs"], abs=5)
        for way in ("gets", "gives"):
            assert [(r["name"], r["value"]) for r in why[side][way]] == [(p["name"], p["value"]) for p in answer[side][way]]


def test_explaining_a_trade_that_breaks_the_rules_is_400(client):
    assert client.post("/trades/explain", json=trade("GSW", [], "CHI", [WILLIAMS])).status_code == 400


def test_no_counter_for_a_hopeless_offer(client):
    """Nothing small makes Josh Giddey and Tre Jones a fair price for Shai Gilgeous-Alexander."""
    giddey, jones, shai = (ids_of(search(client, name=n))[0] for n in ("giddey", "tre jones", "gilgeous-alexander"))
    body = client.post("/trades", json=trade("CHI", [giddey, jones], "OKC", [shai])).json()
    assert body["team_b"]["accepts"] is False
    assert body["counter"] is None


def test_team_b_gm_replies_with_fallback(client):
    """Only team B has an AI GM; with no key its reply comes from the template."""
    body = client.post("/trades", json=trade("CHI", [WILLIAMS], "CHA", [SCHRODER])).json()
    assert body["gm_source"] == "fallback"
    assert body["gm_message"].startswith("We'll pass")  # CHA declines
    assert "Patrick Williams" in body["gm_message"]


def test_gm_speaks_for_team_b_not_team_a(client):
    """CHI (team B) dumps a bad contract on CHA (team A): the reply is CHI's yes, not CHA's no."""
    body = client.post("/trades", json=trade("CHA", [SCHRODER], "CHI", [WILLIAMS])).json()
    assert body["team_a"]["accepts"] is False
    assert body["gm_message"].startswith("Deal")


# --- POST /trades: bad requests ---------------------------------------------


def test_trade_the_salary_rules_block_is_400_and_explained(client):
    response = client.post("/trades", json=trade("GSW", [], "CHI", [WILLIAMS]))  # no cap room for him
    assert response.status_code == 400
    assert "GSW would take back" in response.json()["detail"]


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


# --- POST /saves ------------------------------------------------------------


def test_new_save_is_stored_with_its_team(client):
    response = client.post("/saves", json={"team": "mem"})  # lowercase on purpose
    assert response.status_code == 201
    assert response.json()["team"] == "MEM"

    with SessionLocal() as session:
        save = session.get(Save, uuid.UUID(response.json()["save_id"]))
        assert save is not None
        try:
            assert session.get(Team, save.team_id).abbreviation == "MEM"
        finally:
            session.delete(save)  # this is the real database, so clean up
            session.commit()


def test_save_for_an_unknown_team_is_404(client):
    response = client.post("/saves", json={"team": "XYZ"})
    assert response.status_code == 404
    assert "XYZ" in response.json()["detail"]


# --- trades in a save -------------------------------------------------------


@pytest.fixture
def chi_save(client):
    """A new CHI save. After the test, it and its trades are deleted (this is the real database)."""
    save_id = client.post("/saves", json={"team": "CHI"}).json()["save_id"]
    yield save_id
    with SessionLocal() as session:
        trade_ids = select(Trade.trade_id).where(Trade.save_id == uuid.UUID(save_id))
        session.execute(delete(TradeAsset).where(TradeAsset.trade_id.in_(trade_ids)))
        session.execute(delete(Trade).where(Trade.save_id == uuid.UUID(save_id)))
        session.execute(delete(Save).where(Save.save_id == uuid.UUID(save_id)))
        session.commit()


def saved_assets(save_id: str) -> list[TradeAsset]:
    with SessionLocal() as session:
        query = select(TradeAsset).join(Trade).where(Trade.save_id == uuid.UUID(save_id))
        return list(session.scalars(query))


def test_only_a_completed_and_accepted_trade_is_stored(client, chi_save):
    # CHA wants more than Williams, so nothing is stored, even when we ask to complete it...
    offer = trade("CHI", [WILLIAMS], "CHA", [SCHRODER]) | {"save_id": chi_save, "complete": True}
    declined = client.post("/trades", json=offer).json()
    assert declined["saved"] is False
    assert saved_assets(chi_save) == []

    # ...until CHI offers what they asked for...
    counter = declined["counter"]
    players_a = [p["nba_player_id"] for p in counter["team_a_sends"]]
    players_b = [p["nba_player_id"] for p in counter["team_b_sends"]]
    picks_a = [p["pick_id"] for p in counter["team_a_picks"]]
    picks_b = [p["pick_id"] for p in counter["team_b_picks"]]
    better = trade("CHI", players_a, "CHA", players_b)
    better |= {"team_a_picks": picks_a, "team_b_picks": picks_b, "save_id": chi_save}
    proposed = client.post("/trades", json=better).json()
    assert proposed["team_b"]["accepts"] is True
    assert proposed["saved"] is False
    assert saved_assets(chi_save) == []  # only asking changes nothing

    # ...and completes the trade.
    assert client.post("/trades", json=better | {"complete": True}).json()["saved"] is True

    with SessionLocal() as session:
        ids = {t.abbreviation: t.nba_team_id for t in session.scalars(select(Team))}
    to_cha, to_chi = (ids["CHI"], ids["CHA"]), (ids["CHA"], ids["CHI"])
    moved = {(a.nba_player_id, a.pick_id, a.from_team_id, a.to_team_id) for a in saved_assets(chi_save)}
    assert moved == (
        {(p, None, *to_cha) for p in players_a}
        | {(p, None, *to_chi) for p in players_b}
        | {(None, p, *to_cha) for p in picks_a}
        | {(None, p, *to_chi) for p in picks_b}
    )


def test_completing_a_trade_without_a_save_is_400(client):
    response = client.post("/trades", json=trade("GSW", [CURRY], "MEM", []) | {"complete": True})
    assert response.status_code == 400
    assert "save" in response.json()["detail"]


def test_completing_a_trade_never_uses_an_ai_call(client, chi_save, monkeypatch):
    def not_allowed(*args):
        raise AssertionError("completing a trade asked for an AI call")

    monkeypatch.setattr("app.main.may_use_ai", not_allowed)
    offer = trade("CHI", [WILLIAMS], "CHA", [SCHRODER]) | {"save_id": chi_save, "complete": True}
    assert client.post("/trades", json=offer).json()["gm_source"] == "fallback"


def test_trade_as_another_team_than_the_save_is_400(client, chi_save):
    response = client.post("/trades", json=trade("GSW", [CURRY], "MEM", []) | {"save_id": chi_save})
    assert response.status_code == 400
    assert "GSW" in response.json()["detail"]


def test_trade_in_a_save_that_does_not_exist_is_404(client):
    response = client.post("/trades", json=trade("GSW", [CURRY], "MEM", []) | {"save_id": str(uuid.uuid4())})
    assert response.status_code == 404


def test_a_save_shows_its_own_trades_and_the_real_league_does_not(client, chi_save):
    # Store a trade directly, so this doesn't depend on what a GM would accept.
    with SessionLocal() as session:
        ids = {t.abbreviation: t.nba_team_id for t in session.scalars(select(Team))}
        saved = Trade(save_id=uuid.UUID(chi_save), other_team_id=ids["GSW"])
        session.add(saved)
        session.flush()
        session.add(
            TradeAsset(trade_id=saved.trade_id, nba_player_id=CURRY, from_team_id=ids["GSW"], to_team_id=ids["CHI"])
        )
        session.commit()

    def roster(team: str, **params) -> list[int]:
        return [p["nba_player_id"] for p in client.get(f"/teams/{team}/roster", params=params).json()]

    assert CURRY in roster("CHI", save_id=chi_save)
    assert CURRY not in roster("GSW", save_id=chi_save)
    assert CURRY in roster("GSW")  # everyone else still sees the real league

    [found] = search(client, name="Stephen Curry", save_id=chi_save)
    assert found["team"] == "CHI"

    # GSW can't trade him away again.
    again = client.post("/trades", json=trade("CHI", [], "GSW", [CURRY]) | {"save_id": chi_save})
    assert again.status_code == 400
    assert "Stephen Curry is not on GSW" in again.json()["detail"]


@pytest.mark.parametrize("path", ["/teams/GSW/roster", "/teams/GSW/picks", "/players"])
def test_reading_a_save_that_does_not_exist_is_404(client, path):
    assert client.get(path, params={"save_id": str(uuid.uuid4())}).status_code == 404


# --- protections and swaps ------------------------------------------------------


def firsts_of(client, team: str) -> dict[int, dict]:
    """{year: the team's own first-round pick}, only the ones it may trade."""
    return {p["draft_year"]: p for p in picks_of(client, team) if p["round"] == 1 and p["tradable"] and p["origin"] == team}


def shared_year(client, team_a: str, team_b: str) -> tuple[dict, dict]:
    a, b = firsts_of(client, team_a), firsts_of(client, team_b)
    year = min(a.keys() & b.keys())
    return a[year], b[year]


def give_pick(pick: dict, **terms) -> dict:
    """CHI gives MEM a pick for nothing."""
    return trade("CHI", [], "MEM", []) | {
        "team_a_picks": [pick["pick_id"]],
        "pick_terms": [{"pick_id": pick["pick_id"], **terms}] if terms else [],
    }


def test_more_protection_makes_a_pick_cheaper(client):
    pick, _ = shared_year(client, "CHI", "MEM")

    def value(**terms) -> int:
        [got] = client.post("/trades", json=give_pick(pick, **terms)).json()["team_b"]["gets"]
        return got["value"]

    assert value() > value(protected_top=1) > value(protected_top=5) > value(protected_top=20) > 0
    assert value() > value(swap=True) > 0


def test_conditions_show_in_the_name_and_the_reasons(client):
    pick, _ = shared_year(client, "CHI", "MEM")
    why = client.post("/trades/explain", json=give_pick(pick, protected_top=5)).json()
    [got] = why["team_b"]["gets"]
    assert got["name"].endswith("(top-5 protected)")
    assert "The protection" in [line["label"] for line in got["lines"]]
    assert sum(line["amount"] for line in got["lines"]) == pytest.approx(got["value"], abs=200_000)


@pytest.mark.parametrize(
    ("terms", "message"),
    [
        ({"protected_top": 14}, "top-12 to top-15"),
        ({"protected_top": 0}, "top-1 to top-20"),
        ({"protected_top": 5, "swap": True}, "only have one condition"),
    ],
)
def test_bad_conditions_are_400(client, terms, message):
    pick, _ = shared_year(client, "CHI", "MEM")
    response = client.post("/trades", json=give_pick(pick, **terms))
    assert response.status_code == 400
    assert message in response.json()["detail"]


def test_a_team_cannot_swap_a_pick_it_is_sending(client):
    mine, theirs = shared_year(client, "CHI", "MEM")
    response = client.post("/trades", json=give_pick(mine, swap=True) | {"team_b_picks": [theirs["pick_id"]]})
    assert response.status_code == 400
    assert "free to swap" in response.json()["detail"]


@pytest.mark.parametrize("terms", [{"protected_top": 5}, {"swap": True}])
def test_a_completed_trade_keeps_the_condition(client, chi_save, terms):
    pick, own = shared_year(client, "CHI", "MEM")
    offer = give_pick(pick, **terms) | {"save_id": chi_save, "complete": True}
    assert client.post("/trades", json=offer).json()["saved"] is True

    in_save = {p["pick_id"]: p for p in client.get("/teams/MEM/picks", params={"save_id": chi_save}).json()}
    assert not in_save[pick["pick_id"]]["tradable"]
    assert ("Swap rights" if "swap" in terms else "Top-5 protected") in in_save[pick["pick_id"]]["note"]
    assert in_save[own["pick_id"]]["tradable"] is ("swap" not in terms)


def two_in_one_year(client, team: str, round: int) -> list[dict]:
    """Two picks a team may trade in the same year and round."""
    by_year: dict[int, list[dict]] = {}
    for p in picks_of(client, team):
        if p["round"] == round and p["tradable"]:
            by_year.setdefault(p["draft_year"], []).append(p)
    found = next((group[:2] for group in by_year.values() if len(group) > 1), None)
    return found or pytest.skip(f"{team} has no two picks in one year")


@pytest.mark.parametrize("round", [1, 2])
def test_better_or_worse_of_two_picks(client, chi_save, round):
    one, two = two_in_one_year(client, "MEM", round)

    def offer(**terms) -> dict:
        return trade("CHI", [], "MEM", []) | {
            "team_b_picks": [one["pick_id"]],
            "pick_terms": [{"pick_id": one["pick_id"], "pair_pick_id": two["pick_id"], **terms}],
        }

    def value(body: dict) -> int:
        return client.post("/trades", json=body).json()["team_a"]["gets"][0]["value"]

    assert value(offer(pair_better=True)) > value(offer(pair_better=False)) > 0

    both = offer() | {"team_b_picks": [one["pick_id"], two["pick_id"]]}
    assert client.post("/trades", json=both).status_code == 400  # the other pick is already in the trade


def test_a_pair_needs_two_picks_from_the_same_year(client):
    firsts = list(firsts_of(client, "CHI").values())
    response = client.post("/trades", json=give_pick(firsts[0], pair_pick_id=firsts[1]["pick_id"]))
    assert response.status_code == 400
    assert "same round" in response.json()["detail"]


def test_second_round_picks_can_have_conditions(client):
    second = next(p for p in picks_of(client, "CHI") if p["round"] == 2 and p["tradable"])
    [got] = client.post("/trades", json=give_pick(second, protected_top=15)).json()["team_b"]["gets"]
    assert got["name"].endswith("(31-45 protected)")
