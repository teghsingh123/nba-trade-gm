"""The shapes of the API's JSON, as Pydantic models.

Each class is one JSON object. FastAPI uses them to:
  - check incoming JSON (wrong types or missing fields -> automatic 422 error)
  - turn outgoing Python objects into JSON
  - draw the interactive docs at /docs
"""

import uuid
from datetime import date, datetime

from pydantic import BaseModel, Field

from typing import Literal


class TeamOut(BaseModel):
    nba_team_id: int  # also used for the team's logo address
    abbreviation: str
    city: str
    nickname: str
    direction: str


class InjuryOut(BaseModel):
    injury_type: str
    severity: str  # minor, moderate, major or severe (see valuation/injury_severity.py)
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


class PlayerSearchOut(RosterPlayerOut):
    """A roster player plus their team (inherits every field above)."""

    team: str  # abbreviation, "GSW"


class PickOut(BaseModel):
    pick_id: int
    draft_year: int
    round: int
    origin: str  # whose pick: "SAC", or "least favorable of BOS, MIL, POR"
    name: str  # "SAC 2027 first-round pick"
    tradable: bool  # False = it has swaps, protections or conditions
    note: str | None  # those conditions, as published
    # A condition this trade puts on it (see PickTermsIn). name already says it in words.
    protected_top: int | None = None
    swap: bool = False
    pair_pick_id: int | None = None
    pair_better: bool = False


class FreeAgentOut(BaseModel):
    nba_player_id: int
    name: str
    position: str
    age: int
    last_season: int  # 2025 means 2025-26
    games_played: int  # in that season
    minutes_per_game: float


class FinderRequest(BaseModel):
    """If player_id is on your team, you're shopping him; otherwise you want him."""

    team: str
    player_id: int
    with_players: list[int] = Field(default=[], max_length=3)  # more players from his team, in the same deal
    max_players: int = Field(default=2, ge=1, le=3)  # biggest package to try
    keep: list[int] = []  # your players the finder must not offer
    use_picks: bool = True  # may either team add draft picks to even out a trade?
    use_conditions: bool = True  # may one of those picks be protected, a swap, or one of two?
    save_id: uuid.UUID | None = None  # search your save's league instead of the real one


class IdeaPlayerOut(BaseModel):
    nba_player_id: int
    name: str
    salary_this_season: int | None


class TradeIdeaOut(BaseModel):
    other_team: str
    you_send: list[IdeaPlayerOut]
    you_get: list[IdeaPlayerOut]
    you_send_picks: list[PickOut]
    you_get_picks: list[PickOut]
    your_net: int
    their_net: int
    good_for_you: bool  # would your own team's GM say yes too?


class FinderResult(BaseModel):
    total: int  # how many trades were found; ideas holds only the fairest ones
    ideas: list[TradeIdeaOut]


class PickTermsIn(BaseModel):
    """One condition on a pick in the trade: a protection, a swap, or the better or worse of two."""

    pick_id: int
    protected_top: int | None = None  # 5 = the sender keeps it if it lands in the top 5 of its round
    swap: bool = False  # True = only the right to swap picks that year
    pair_pick_id: int | None = None  # the sender's other pick that year: only one of the two is sent
    pair_better: bool = False  # True = the better of the two, False = the worse

    @property
    def count(self) -> int:
        """How many conditions this asks for."""
        return (self.protected_top is not None) + self.swap + (self.pair_pick_id is not None)


class TradeRequest(BaseModel):
    team_a: str
    team_a_sends: list[int]
    team_b: str
    team_b_sends: list[int]
    team_a_picks: list[int] = []  # pick_ids
    team_b_picks: list[int] = []
    pick_terms: list[PickTermsIn] = []  # picks that aren't listed here have no conditions
    save_id: uuid.UUID | None = None  # your save: its rosters are used instead of the real ones
    complete: bool = False  # False = just ask their GM. True = make the trade, if they still accept


class PlayerValueOut(BaseModel):
    name: str
    value: int


class TeamVerdictOut(BaseModel):
    team: str
    gets: list[PlayerValueOut]
    gives: list[PlayerValueOut]
    net: int
    accepts: bool


class CounterOut(BaseModel):
    """The trade their GM would accept instead: everything both sides send, not just the changes."""

    team_a_sends: list[IdeaPlayerOut]
    team_b_sends: list[IdeaPlayerOut]
    team_a_picks: list[PickOut]
    team_b_picks: list[PickOut]
    team_a_net: int
    team_b_net: int


class TradeResult(BaseModel):
    team_a: TeamVerdictOut
    team_b: TeamVerdictOut
    gm_message: str
    gm_source: Literal["ai", "fallback"]
    counter: CounterOut | None  # None = they said yes, or no small change would fix it
    saved: bool  # True = the trade was completed and is now in your save


class LineOut(BaseModel):
    label: str
    amount: int


class ReasonOut(BaseModel):
    """Why one player or pick is worth what it is. The lines add up to the value."""

    name: str
    value: int
    lines: list[LineOut]
    facts: list[str]


class SideWhyOut(BaseModel):
    team: str
    about: list[str]  # how this team looks at any trade
    gets: list[ReasonOut]
    gives: list[ReasonOut]
    net: int
    needs: int  # the net it takes for a yes
    needs_lines: list[LineOut]  # these add up to needs
    accepts: bool


class TradeWhyOut(BaseModel):
    team_a: SideWhyOut
    team_b: SideWhyOut


class SaveRequest(BaseModel):
    """Start a new save as this team."""

    team: str  # abbreviation, "MEM"


class DataStatusOut(BaseModel):
    updated_at: datetime | None  # null = never
    updating: bool  # one is running now
    failed: bool  # the latest try didn't work, so the data is from updated_at
    can_update: bool  # false = someone just did


class SaveOut(BaseModel):
    save_id: uuid.UUID  # the website remembers this to open the save again
    team: str
