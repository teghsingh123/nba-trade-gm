"""The shapes of the API's JSON, as Pydantic models.

Each class is one JSON object. FastAPI uses them to:
  - check incoming JSON (wrong types or missing fields -> automatic 422 error)
  - turn outgoing Python objects into JSON
  - draw the interactive docs at /docs
"""

from datetime import date

from pydantic import BaseModel

from typing import Literal


class TeamOut(BaseModel):
    nba_team_id: int  # also used for the team's logo address
    abbreviation: str
    city: str
    nickname: str
    direction: str


class InjuryOut(BaseModel):
    injury_type: str
    status: str
    expected_return_date: date | None


class RosterPlayerOut(BaseModel):
    nba_player_id: int
    name: str
    position: str
    age: int
    salary_this_season: int | None  # None = no contract in our data
    contract_years_left: int
    injury: InjuryOut | None  # None = healthy


class TradeRequest(BaseModel):
    team_a: str
    team_a_sends: list[int]
    team_b: str
    team_b_sends: list[int]


class PlayerValueOut(BaseModel):
    name: str
    value: int


class TeamVerdictOut(BaseModel):
    team: str
    gets: list[PlayerValueOut]
    gives: list[PlayerValueOut]
    net: int
    accepts: bool


class TradeResult(BaseModel):
    team_a: TeamVerdictOut
    team_b: TeamVerdictOut
    gm_message: str
    gm_source: Literal["ai", "fallback"]