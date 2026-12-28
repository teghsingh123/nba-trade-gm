"""One player, as the value model sees him (plain data, no database)."""

from dataclasses import dataclass, field
from datetime import date

from app.models import ContractOption
from app.valuation.injury_severity import CurrentInjury


@dataclass
class PlayerInputs:
    """One player, ready for the value model."""

    nba_player_id: int
    name: str
    nba_team_id: int | None
    age: int
    skills: list[float]  # projected skill, one per season from CURRENT_SEASON
    availability: list[float]  # share of games he'll play, one per season from CURRENT_SEASON
    salaries: dict[int, int]  # {season: salary}; empty = no contract
    minutes_share: float = 1.0  # his role: 1.0 = a starter's 34 minutes a night, 0.5 = half that
    durability: float = 1.0  # below 1.0 = a long history of missed games, so GMs pay less
    restricted: bool = False  # his team can match any offer when his contract ends (rookie deals)
    position: str = ""  # "G", "F", "C" or a mix like "G-F"
    just_joined: bool = False  # his team drafted him or took on his big contract since the summer
    guaranteed: dict[int, int] = field(default_factory=dict)  # {season: what he's owed if waived before it}, when it isn't all
    options: dict[int, ContractOption] = field(default_factory=dict)  # {season: who decides if it happens}
    injury: CurrentInjury | None = None  # already counted in skills and availability
    banned_until: date | None = None  # just signed, so he can't be traded yet (None = he can)
    matching_salary: int | None = None  # what he counts as for the team getting him, if not his salary (salary_rules.py)
    alone_until: date | None = None  # just traded for, so his salary can't be combined yet (None = it can)
