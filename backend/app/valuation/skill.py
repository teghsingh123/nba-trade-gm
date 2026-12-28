"""How good is a player right now? One number on the PIE scale.

It starts from PIE and adds three things PIE misses (see season_skill):
  - scoring: it underrates players who create shots
  - defense: a player's PIE says nothing about how his team defends next season
  - on/off: does the team actually play better when he's on the court?

The problem: raw PIE is wild for small samples. A player with 2 minutes can
show PIE -3.0 or 0.343, and Wembanyama's is 0.254.

The fix is "shrinkage": pretend every player also played PRIOR_MINUTES
minutes at PRIOR_PIE (a bit below average). A player with few real minutes
lands near PRIOR_PIE; a player with thousands of minutes barely moves.

Recent seasons count more: each season's minutes are multiplied by a weight
from SEASON_WEIGHTS before averaging.
"""

from dataclasses import dataclass

from app.valuation.aging import age_change

CURRENT_SEASON = 2026  # 2026-27

PRIOR_PIE = 0.08  # where unknown players start: a bit below average (~0.10)
PRIOR_MINUTES = 250  # how strongly to pull toward PRIOR_PIE (500 pulled proven stars down too much)

# How much one minute counts, by how many seasons ago it was played.
# 0 = this season, 1 = last season. Older seasons aren't used.
SEASON_WEIGHTS = {0: 1.0, 1: 0.7, 2: 0.3}

# Scoring bonus. PIE alone rated Booker and Brunson below Robert Williams.
# usage * 2 * true shooting = points a player scores per team play while he's on
# the court. Creating shots is rare, so being above average earns a lot. Not
# shooting much costs little: it's how good defenders like Cason Wallace play.
SCORING_REWARD = 0.6  # weight when above average
SCORING_PENALTY = 0.15  # weight when below average
AVERAGE_USAGE = 0.20
AVERAGE_TRUE_SHOOTING = 0.5625
AVERAGE_SCORING = 2 * AVERAGE_USAGE * AVERAGE_TRUE_SHOOTING  # 0.225

# Defense and on/off: skill added per unit above the league average.
#
# Where these come from: for 655 player-seasons, how well did each stat predict
# how his team did with him on the court the NEXT season? Adding these raised
# that correlation from about 0.29 to 0.33. Steals, blocks, rebounds, assists
# and turnovers were tried too and added nothing on top. The weights are a bit
# under half of the best fit: at full strength bench players ranked with stars,
# and scorers with weak defense (Booker, Brunson) looked worthless.
DEFLECTION_WEIGHT = 0.009  # per deflection per 36 minutes
AVERAGE_DEFLECTIONS = 2.56
SHOT_DEFENSE_WEIGHT = 0.0055  # per point saved per 36 minutes
AVERAGE_SHOT_DEFENSE = 0.04
ON_OFF_DEFENSE_WEIGHT = 0.0034  # per point per 100 possessions
AVERAGE_ON_OFF_DEFENSE = 2.17
ON_OFF_OFFENSE_WEIGHT = 0.0021
AVERAGE_ON_OFF_OFFENSE = -1.21
# On/off is noisy: it also depends on teammates and luck. Count it in full only
# with a lot of minutes: a third at 1000 minutes, half at 2000. Checked on 536
# pairs of seasons: 2000 predicted a player's next on/off better than 1000 did.
# These are his minutes from every season we use, added up: a number that repeats year after
# year isn't luck. Checked on 1,296 pairs of seasons: that predicted the next on/off better
# than judging each season alone, in all five years where players had more than one to add up.
ON_OFF_TRUST_MINUTES = 2000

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
    # None = not measured, which counts as average
    deflections: float | None = None
    shot_defense: float | None = None
    on_off_defense: float | None = None
    on_off_offense: float | None = None

    @property
    def total_minutes(self) -> float:
        return self.games_played * self.minutes_per_game


def above_average(value: float | None, average: float) -> float:
    """How far above average, or 0 when the stat wasn't measured."""
    return 0.0 if value is None else value - average


def defense_bonus(line: SeasonLine) -> float:
    """Skill added (or taken away) for defense a player does himself.

    Example: 4.5 deflections and 1.5 points saved per 36 minutes
        -> 0.009 * 1.94 + 0.0055 * 1.46 = +0.025
    """
    return DEFLECTION_WEIGHT * above_average(line.deflections, AVERAGE_DEFLECTIONS) + (
        SHOT_DEFENSE_WEIGHT * above_average(line.shot_defense, AVERAGE_SHOT_DEFENSE)
    )


def on_off_bonus(line: SeasonLine, measured_minutes: float | None = None) -> float:
    """Skill added (or taken away) for how the team plays with him on the court.

    measured_minutes is his minutes over all the seasons we have on/off for. Without it,
    only this season's count.
    """
    minutes = line.total_minutes if measured_minutes is None else measured_minutes
    trust = minutes / (minutes + ON_OFF_TRUST_MINUTES)
    return trust * (
        ON_OFF_DEFENSE_WEIGHT * above_average(line.on_off_defense, AVERAGE_ON_OFF_DEFENSE)
        + ON_OFF_OFFENSE_WEIGHT * above_average(line.on_off_offense, AVERAGE_ON_OFF_OFFENSE)
    )


def season_skill(line: SeasonLine, measured_minutes: float | None = None) -> float:
    """One season's PIE plus the scoring, defense and on/off bonuses.

    Examples, with average defense and on/off:
        average scorer (0.20 usage, 0.5625 shooting), PIE 0.12 -> 0.12, no change
        star scorer    (0.32 usage, 0.65 shooting),   PIE 0.18 -> 0.18 + 0.6 * 0.191 = 0.295
        low usage big  (0.13 usage, 0.66 shooting),   PIE 0.14 -> 0.14 - 0.15 * 0.053 = 0.132
    """
    scoring = 2 * line.usage * line.true_shooting - AVERAGE_SCORING
    scoring_bonus = scoring * (SCORING_REWARD if scoring > 0 else SCORING_PENALTY)
    return line.pie + scoring_bonus + defense_bonus(line) + on_off_bonus(line, measured_minutes)


# When we look back, no year counts as a bigger drop than age 34's, the oldest we've measured.
# The steeper drops in AGE_CHANGE include players who fell out of the league. Someone still
# playing at 38 didn't. On 26 seasons by players 37 and up, using the full drops rated them
# far too low.
BIGGEST_PAST_DROP = -0.012


def aged_to_now(skill: float, season: int, age: int | None) -> float:
    """What a past season says about him today: add the age curve for the years since.

    James Harden's season at 35 says less about him at 37, and a 20-year-old's says he's
    better by 22. Without this, old players kept credit for years they've aged out of.
    Checked on 1,347 player-seasons since 2020: this predicted the next season better in
    all six years, and most for players under 24 and over 32.

    Example: 0.211 two seasons ago, now 37 -> 0.211 - 0.012 - 0.012 = 0.187
    """
    if age is None:
        return skill
    return skill + sum(
        max(age_change(age - years_ago), BIGGEST_PAST_DROP) for years_ago in range(1, CURRENT_SEASON - season + 1)
    )


def skill_rating(
    lines: list[SeasonLine],
    prior_pie: float = PRIOR_PIE,
    prior_minutes: float = PRIOR_MINUTES,
    age: int | None = None,
) -> float:
    """Blend a player's seasons into one shrunk skill number.

    Two steps:

    1. Average his seasons. Each season's "weight" is its total minutes times its
       season weight, so recent seasons count more. With his age, older seasons
       are first brought up to today (see aged_to_now).
    2. Pull that toward the prior, which counts as prior_minutes at prior_pie
       (first- and second-year players get their own: see draft_signal.py):

                  prior_minutes * prior_pie  +  real minutes * average
        rating = ------------------------------------------------------
                  prior_minutes              +  real minutes

    Step 2 uses the minutes he REALLY played. Season weights say which seasons matter
    most, not how well we know him: Jalen Williams missed most of a year and was pulled
    toward a bench player as if we'd barely seen him. Checked on 2,223 player-seasons
    since 2019: this predicted the next season better every time we re-checked.

    Examples (with the constants above):
        no seasons at all                      -> 0.08 (just the prior)
        2 minutes at PIE 0.343 this season     -> about 0.081
        850 minutes at PIE 0.254 this season   -> about 0.214
    """
    total = weights = real_minutes = 0.0
    measured_minutes = sum(
        line.total_minutes
        for line in lines
        if CURRENT_SEASON - line.season in SEASON_WEIGHTS and line.on_off_defense is not None
    )

    for line in lines:
        weight = line.total_minutes * SEASON_WEIGHTS.get(CURRENT_SEASON - line.season, 0.0)
        if weight == 0:
            continue
        total += weight * aged_to_now(season_skill(line, measured_minutes), line.season, age)
        weights += weight
        real_minutes += line.total_minutes

    if weights == 0:
        return prior_pie
    return (prior_minutes * prior_pie + real_minutes * total / weights) / (prior_minutes + real_minutes)


def minutes_share(lines: list[SeasonLine], prior_mpg: float = PRIOR_MPG, prior_games: float = PRIOR_GAMES) -> float:
    """How big is his role? Minutes per game as a share of a starter's 34.

    PIE measures how well he plays WHILE he's on the court. A backup with a
    great PIE in 17 minutes still helps for only half as long as a star.

    Averages his seasons by games played (recent seasons count more), and pulls
    players with few real games toward prior_mpg (first- and second-year players get their
    own: see draft_signal.py).

    Examples:
        no games at all            -> 0.35 (12 / 34)
        60 games at 34 minutes     -> 0.91
        60 games at 17 minutes     -> 0.48
    """
    total = weights = real_games = 0.0

    for line in lines:
        weight = line.games_played * SEASON_WEIGHTS.get(CURRENT_SEASON - line.season, 0.0)
        if weight == 0:
            continue
        total += weight * line.minutes_per_game
        weights += weight
        real_games += line.games_played

    if weights == 0:
        return prior_mpg / STARTER_MINUTES
    return (prior_games * prior_mpg + real_games * total / weights) / (prior_games + real_games) / STARTER_MINUTES
