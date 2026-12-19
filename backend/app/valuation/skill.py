"""How good is a player right now? One number on the PIE scale.

The problem: raw PIE is wild for small samples. A player with 2 minutes can
show PIE -3.0 or 0.343, and Wembanyama's is 0.254.

The fix is "shrinkage": pretend every player also played PRIOR_MINUTES
minutes at PRIOR_PIE (a bit below average). A player with few real minutes
lands near PRIOR_PIE; a player with thousands of minutes barely moves.

Recent seasons count more: each season's minutes are multiplied by a weight
from SEASON_WEIGHTS before averaging.
"""

from dataclasses import dataclass

CURRENT_SEASON = 2026  # 2026-27

PRIOR_PIE = 0.08  # where unknown players start: a bit below average (~0.10)
PRIOR_MINUTES = 250  # how strongly to pull toward PRIOR_PIE (500 pulled proven stars down too much)

# How much one minute counts, by how many seasons ago it was played.
# 0 = this season, 1 = last season. Older seasons aren't used.
SEASON_WEIGHTS = {0: 1.0, 1: 0.7}


@dataclass
class SeasonLine:
    """One season of stats for one player (plain data, no database)."""

    season: int
    games_played: int
    minutes_per_game: float
    pie: float


def skill_rating(lines: list[SeasonLine]) -> float:
    """Blend a player's seasons into one shrunk PIE.

    A weighted average, where each season's "weight" is its total minutes
    times its season weight, and the prior counts as PRIOR_MINUTES at PRIOR_PIE:

                  PRIOR_MINUTES * PRIOR_PIE  +  sum(weight * pie)
        rating = ------------------------------------------------
                  PRIOR_MINUTES              +  sum(weight)

    Examples (with the constants above):
        no seasons at all                      -> 0.08 (just the prior)
        2 minutes at PIE 0.343 this season     -> about 0.081
        850 minutes at PIE 0.254 this season   -> about 0.189
    """
    
    top = PRIOR_MINUTES * PRIOR_PIE

    bottom = PRIOR_MINUTES

    for line in lines:
        seasons_ago = CURRENT_SEASON - line.season
        if seasons_ago not in SEASON_WEIGHTS:
            continue

        total_minutes = line.games_played * line.minutes_per_game
        
        weight = (total_minutes) * (SEASON_WEIGHTS[seasons_ago])

        top += weight * line.pie
        bottom += weight

    return top / bottom
