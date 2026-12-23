"""How much of each season will a player actually be on the court? Injuries.

A player's skill only helps on nights he plays. If he's out until his
expected return date, the team loses that part of the season.

"Availability" is a fraction for each season: 1.0 = healthy all season,
0.0 = misses all of it, 0.5 = misses half.

For this season only the part from *today* on counts: the games already
played are over, and a trade can't change them.
"""

from datetime import date

from app.valuation.skill import CURRENT_SEASON, SEASON_WEIGHTS, SeasonLine

# Even healthy players miss games. Measured on 2024-25 to 2026-27: the average
# regular plays about 76% of games. Playing a lot last season helps a little
# (+0.2 for each extra 1.0), and each year past 30 costs about 1%.
AVERAGE_GAMES_SHARE = 0.76
GAMES_SHARE_CARRYOVER = 0.2
GAMES_LOST_PER_YEAR = 0.011
GAMES_DECLINE_AGE = 30


def season_dates(season: int) -> tuple[date, date]:
    """Approximate regular season start and end. season 2026 = 2026-27.

    The real schedule moves by a few days each year; close enough for value.
    """
    return date(season, 10, 21), date(season + 1, 4, 12)


def fraction_available(expected_return: date | None, start: date, end: date) -> float:
    """Fraction of the days from start to end when the player is healthy.

    He's out until expected_return, then healthy.

    Examples, with start = Jan 1 and end = Jan 31 (30 days):
        expected_return None (not injured)    -> 1.0
        expected_return Dec 20 (before start) -> 1.0
        expected_return Jan 16 (halfway)      -> 0.5
        expected_return Mar 1 (after end)     -> 0.0
    """
    
    if expected_return is None or expected_return <= start:
        return 1.0
    elif expected_return >= end:
        return 0.0
    else:
        days_healthy = (end - expected_return).days
        days_total = (end - start).days
        return days_healthy / days_total




def expected_games_share(lines: list[SeasonLine], season_games: dict[int, int], age: int, seasons: int) -> list[float]:
    """The share of games he'll probably play in each season, current injury aside.

    lines         his stats, one per season he played
    season_games  how many games each season has had so far: {2025: 82, 2026: 29}
    age           his age this season

    Examples, first season only:
        no stats, age 22                      -> 0.76
        played 95% of his games, age 25       -> 0.80
        played half of his games, age 38      -> 0.62
    """
    played = possible = 0.0
    for line in lines:
        weight = SEASON_WEIGHTS.get(CURRENT_SEASON - line.season, 0.0)
        played += weight * line.games_played
        possible += weight * season_games[line.season]
    past_share = min(played / possible, 1.0) if possible else AVERAGE_GAMES_SHARE

    share_now = AVERAGE_GAMES_SHARE + GAMES_SHARE_CARRYOVER * (past_share - AVERAGE_GAMES_SHARE)
    return [
        max(share_now - GAMES_LOST_PER_YEAR * max(age + i - GAMES_DECLINE_AGE, 0), 0.0)
        for i in range(seasons)
    ]


# A GM worries about a player who is always hurt, even in a year when he's healthy.
#
# This is about what GMs will pay, NOT a better prediction. Checked on 1,175 seasons:
# once you know his last three seasons, older ones barely help predict the next. But no
# GM would trade Jalen Williams for Zion Williamson, who has missed about half his games.
NORMAL_DURABILITY = 0.70  # playing less than this over the years starts to cost him
# Only count seasons in the rotation: a benched player isn't a hurt one. At 24 minutes this
# skipped every sixth man, so Ty Jerome and Robert Williams III looked perfectly healthy.
REGULAR_MPG = 18
HISTORY_SEASONS = 6  # this season and the five before it
MIN_GAMES_BEFORE_A_GAP = 41  # half a season: see durability()
MIN_HISTORY_GAMES = 160  # about two seasons; less says too little


def durability(lines: list[SeasonLine], season_games: dict[int, int]) -> float:
    """1.0 = no worries, lower = he has missed a lot of games over the last six seasons.

    A season he missed completely has no stats line. It counts as 0 games if he was a
    regular who played at least half of the season before it. Otherwise he was probably
    out of the league, not hurt.

    Examples:
        played 80% of his games over the years -> 1.0
        played 49%                             -> 0.49 / 0.70 = 0.7
    """
    by_season = {line.season: line for line in lines}
    played = possible = 0
    regular = had_a_job = False
    for season in sorted(season_games):
        line = by_season.get(season)
        if line is not None:
            regular = line.minutes_per_game >= REGULAR_MPG
            had_a_job = regular and line.games_played >= MIN_GAMES_BEFORE_A_GAP
        counts = regular if line is not None else had_a_job
        if counts and season > CURRENT_SEASON - HISTORY_SEASONS:
            played += min(line.games_played, season_games[season]) if line else 0
            possible += season_games[season]
    if possible < MIN_HISTORY_GAMES:
        return 1.0
    return min(played / possible / NORMAL_DURABILITY, 1.0)


def availability_by_season(expected_return: date | None, today: date, seasons: int) -> list[float]:
    """Availability for this season and the next ones (a list of `seasons` numbers).

    Example on Dec 19, 2026, for a torn Achilles back Oct 1, 2027:
        -> [0.0, 1.0, 1.0]   (out the rest of this season, healthy by next season)
    """
    result = []
    for i in range(seasons):
        start, end = season_dates(CURRENT_SEASON + i)
        if i == 0:
            start = max(start, today)  # this season: only what's left counts
        if start >= end:
            result.append(1.0)  # nothing left of this season (e.g. it's summer)
        else:
            result.append(fraction_available(expected_return, start, end))
    return result
