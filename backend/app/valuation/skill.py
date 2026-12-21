"""How good is a player right now? One number on the PIE scale.

It starts from PIE and adds a scoring bonus (see season_skill), because PIE
counts rebounds well but underrates players who create shots.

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
SEASON_WEIGHTS = {0: 1.0, 1: 0.7, 2: 0.3}

# Scoring bonus. PIE alone rated Booker and Brunson below Robert Williams.
# usage * 2 * true shooting = points a player scores per team play while he's on
# the court. Being above average there adds to his skill, below average subtracts.
# 0.3 is where the rating best matched what teams really pay veterans; going
# higher barely helped.
SCORING_WEIGHT = 0.3
AVERAGE_USAGE = 0.20
AVERAGE_TRUE_SHOOTING = 0.5625
AVERAGE_SCORING = 2 * AVERAGE_USAGE * AVERAGE_TRUE_SHOOTING  # 0.225

# Minutes. 1.0 = a full-time starter's 34 a night. Like PRIOR_PIE, everyone
# starts from a guess (a bench player's 12) that real games then outweigh.
STARTER_MINUTES = 34
PRIOR_MPG = 12
PRIOR_GAMES = 10


@dataclass
class SeasonLine:
    """One season of stats for one player (plain data, no database)."""

    season: int
    games_played: int
    minutes_per_game: float
    pie: float
    usage: float = AVERAGE_USAGE
    true_shooting: float = AVERAGE_TRUE_SHOOTING


def season_skill(line: SeasonLine) -> float:
    """One season's PIE plus the scoring bonus.

    Examples:
        average scorer (0.20 usage, 0.5625 shooting), PIE 0.12 -> 0.12, no change
        star scorer    (0.32 usage, 0.65 shooting),   PIE 0.18 -> 0.18 + 0.3 * 0.191 = 0.237
        low usage big  (0.13 usage, 0.66 shooting),   PIE 0.14 -> 0.14 - 0.3 * 0.053 = 0.124
    """
    scoring = 2 * line.usage * line.true_shooting
    return line.pie + SCORING_WEIGHT * (scoring - AVERAGE_SCORING)


def skill_rating(lines: list[SeasonLine]) -> float:
    """Blend a player's seasons into one shrunk skill number.

    A weighted average, where each season's "weight" is its total minutes
    times its season weight, and the prior counts as PRIOR_MINUTES at PRIOR_PIE:

                  PRIOR_MINUTES * PRIOR_PIE  +  sum(weight * season_skill)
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

        top += weight * season_skill(line)
        bottom += weight

    return top / bottom


def minutes_share(lines: list[SeasonLine]) -> float:
    """How big is his role? Minutes per game as a share of a starter's 34.

    PIE measures how well he plays WHILE he's on the court. A backup with a
    great PIE in 17 minutes still helps for only half as long as a star.

    Averages his seasons by games played (recent seasons count more), and pulls
    players with few games toward PRIOR_MPG.

    Examples:
        no games at all            -> 0.35 (12 / 34)
        60 games at 34 minutes     -> 0.91
        60 games at 17 minutes     -> 0.48
    """
    top = PRIOR_GAMES * PRIOR_MPG
    bottom = PRIOR_GAMES

    for line in lines:
        games = line.games_played * SEASON_WEIGHTS.get(CURRENT_SEASON - line.season, 0.0)
        top += games * line.minutes_per_game
        bottom += games

    return top / bottom / STARTER_MINUTES
