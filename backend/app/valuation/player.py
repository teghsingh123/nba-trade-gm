"""One player, as the value model sees him (plain data, no database)."""

from dataclasses import dataclass


@dataclass
class PlayerInputs:
    """One player, ready for the value model."""

    nba_player_id: int
    name: str
    nba_team_id: int | None
    age: int
    skills: list[float]  # projected skill, one per season from CURRENT_SEASON
    availability: list[float]  # one per season from CURRENT_SEASON
    salaries: dict[int, int]  # {season: salary}; empty = no contract
