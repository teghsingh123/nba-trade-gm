"""The web API.

Run from the backend folder:  uv run uvicorn app.main:app --reload
Then open http://localhost:8000/docs to try every endpoint in the browser.
"""

from collections.abc import Iterator
from datetime import date

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import settings
from app.db import SessionLocal
from app.models import Injury, Player, Team
from app.player_data import load_players, load_teams
from app.schemas import (
    InjuryOut,
    RosterPlayerOut,
    TeamOut,
    TradeRequest,
    PlayerValueOut,
    TeamVerdictOut,
    TradeResult,  
)
from app.valuation.skill import CURRENT_SEASON
from app.valuation.trade import TeamVerdict, judge_trade
from app.valuation.player import PlayerInputs
from app.ai_gm import gm_reply


app = FastAPI(title="NBA Trade GM", version="0.1.0")

# CORS: a browser only lets a page call an API on a DIFFERENT address (the React
# page on :5173 calling this API on :8000) if the API says that page is allowed.
# This middleware adds that permission to every response.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

def get_session() -> Iterator[Session]:
    """One database session per request, closed when the request is done.

    Endpoints ask for it with `session: Session = Depends(get_session)`.
    FastAPI calls this for them: that's "dependency injection".
    """
    with SessionLocal() as session:
        yield session


@app.get("/health")
def health() -> dict:
    """Is the server up? (Hosting platforms call this to check.)"""
    return {"status": "ok"}


@app.get("/teams", response_model=list[TeamOut])
def list_teams(session: Session = Depends(get_session)):
    """All 30 teams, with their direction."""
    teams = session.scalars(select(Team).order_by(Team.abbreviation))
    return [
        TeamOut(nba_team_id=t.nba_team_id, abbreviation=t.abbreviation, city=t.city, nickname=t.nickname, direction=t.direction.value)
        for t in teams
    ]


@app.get("/teams/{abbreviation}/roster", response_model=list[RosterPlayerOut])
def team_roster(abbreviation: str, session: Session = Depends(get_session)):
    """One team's players, with contract and injury, for building a trade."""
    team = session.scalar(select(Team).where(Team.abbreviation == abbreviation.upper()))
    if team is None:
        raise HTTPException(status_code=404, detail=f"Unknown team: {abbreviation}")

    inputs = load_players(session, date.today())
    injuries = {
        i.nba_player_id: i
        for i in session.scalars(select(Injury).where(Injury.actual_return_date.is_(None)))
    }
    players = session.scalars(
        select(Player).where(Player.nba_team_id == team.nba_team_id).order_by(Player.name)
    )

    roster = []
    for p in players:
        salaries = inputs[p.nba_player_id].salaries
        injury = injuries.get(p.nba_player_id)
        roster.append(
            RosterPlayerOut(
                nba_player_id=p.nba_player_id,
                name=p.name,
                position=p.position,
                age=inputs[p.nba_player_id].age,
                salary_this_season=salaries.get(CURRENT_SEASON),
                contract_years_left=len(salaries),
                injury=InjuryOut(
                    injury_type=injury.injury_type,
                    status=injury.status.value,
                    expected_return_date=injury.expected_return_date,
                ) if injury else None,
            )
        )
    return roster


@app.post("/trades", response_model=TradeResult)
def create_trade_request(trade: TradeRequest, session: Session = Depends(get_session)) -> TradeResult:
    today = date.today()
    
    players = load_players(session, today)
    teams_by_abbreviation = {t.abbreviation: (tid, t) for tid, t in load_teams(session).items()}

    # team checks

    a_abbr = trade.team_a.upper()
    b_abbr = trade.team_b.upper()

    if a_abbr == b_abbr:
        raise HTTPException(status_code=400, detail="A team can't trade with itself")

    #empty trade check
    if not trade.team_a_sends and not trade.team_b_sends:
        raise HTTPException(status_code=400, detail="A trade cannot be empty")

    for abbr in (a_abbr, b_abbr):
        if abbr not in teams_by_abbreviation:
            raise HTTPException(status_code=404, detail=str(abbr) + " is not a valid team name")

    # player checks

    #helper function to check players and compile a list of PlayerValueOut
    def pick_players(ids: list[int], team_id: int, abbr: str) -> list[PlayerInputs]:

        sends = []

        seen = set()

        for pid in ids:
            if pid not in players:
                raise HTTPException(status_code=400, detail="No player with id " + str(pid))

            p = players[pid]

            if pid in seen:
                raise HTTPException(status_code=400, detail=f"{p.name} is listed twice")
            seen.add(pid)

            if p.nba_team_id != team_id:
                raise HTTPException(status_code=400, detail=f"{p.name} is not on {abbr}")

            sends.append(p)

        return sends

    a_id, team_a = teams_by_abbreviation[a_abbr]
    b_id, team_b = teams_by_abbreviation[b_abbr]

    a_sends = pick_players(trade.team_a_sends, a_id, a_abbr)
    b_sends = pick_players(trade.team_b_sends, b_id, b_abbr)

    #helper function to turn one TeamVerdict into one TeamVerdictOut
    def to_out(verdict:TeamVerdict) -> TeamVerdictOut:
        return TeamVerdictOut(
            team=verdict.team,
            gets=[PlayerValueOut(name=pv.name, value=round(pv.value)) for pv in verdict.gets],
            gives=[PlayerValueOut(name=pv.name, value=round(pv.value)) for pv in verdict.gives],
            net=round(verdict.net),
            accepts=verdict.accepts
        )

    verdict_a, verdict_b = judge_trade(team_a, a_sends, team_b, b_sends, today)
    
    reply = gm_reply(team_b, verdict_b, a_sends + b_sends, today)

    return TradeResult(
        team_a=to_out(verdict_a),
        team_b=to_out(verdict_b),
        gm_message=reply.message,
        gm_source=reply.source,
    )