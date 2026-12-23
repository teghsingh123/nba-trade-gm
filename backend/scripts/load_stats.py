"""Load the last seven seasons' player stats into player_season_stats.

Run from the backend folder:  uv run python -m scripts.load_stats
Add --refresh to download fresh stats instead of using the saved copies.
Run load_players first: every stats row points at a player.

The ratings use three seasons: in December a season is only ~25 games old, so this season
alone is noisy. And a star who missed all of last season (Tyrese Haliburton)
would look like an unknown player without the one before it. The four before those are only used to see how
many games a player usually misses (see durability in availability.py).
"""

import json
import sys
import time

from nba_api.stats.endpoints import (
    leaguedashplayerstats,
    leaguedashptdefend,
    leaguedashteamstats,
    leaguehustlestatsplayer,
)
from sqlalchemy import select

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Player, PlayerSeasonStats

SEASONS = ["2020-21", "2021-22", "2022-23", "2023-24", "2024-25", "2025-26", "2026-27"]  # nba_api's season names
RAW_DIR = REPO_ROOT / "data" / "raw"
SECONDS_BETWEEN_REQUESTS = 1.0


# ---------------------------------------------------------------------------
# Downloads. Each season needs four tables from the NBA's stats site, each with
# a saved copy on disk (same caching idea as load_players).
# ---------------------------------------------------------------------------


def download_advanced(season: str):
    """One row per player: GP, MIN (per game, even though we ask for totals), PIE, USG_PCT, DEF_RATING, ..."""
    return leaguedashplayerstats.LeagueDashPlayerStats(
        season=season, measure_type_detailed_defense="Advanced", per_mode_detailed="Totals", timeout=60
    )


def download_defend(season: str):
    """One row per defender: how shooters did against him, compared to how they usually do."""
    return leaguedashptdefend.LeagueDashPtDefend(
        season=season, defense_category="Overall", per_mode_simple="PerGame", timeout=60
    )


def download_hustle(season: str):
    """One row per player: deflections, charges drawn, loose balls, ..."""
    return leaguehustlestatsplayer.LeagueHustleStatsPlayer(season=season, per_mode_time="PerGame", timeout=60)


def download_team(season: str):
    """One row per team: its offensive and defensive rating over the whole season."""
    return leaguedashteamstats.LeagueDashTeamStats(
        season=season, measure_type_detailed_defense="Advanced", per_mode_detailed="PerGame", timeout=60
    )


DOWNLOADS = {
    "advanced": download_advanced,
    "defend": download_defend,
    "hustle": download_hustle,
    "team": download_team,
}


def fetch(table: str, season: str, refresh: bool = False) -> list[dict]:
    """One table for one season as a list of dicts, from the saved copy if we have it."""
    cache_file = RAW_DIR / f"stats_{table}_{season}.json"
    if cache_file.exists() and not refresh:
        return json.loads(cache_file.read_text(encoding="utf-8"))

    print(f"Downloading {season} {table} stats...")
    df = DOWNLOADS[table](season).get_data_frames()[0]
    rows = json.loads(df.to_json(orient="records"))
    cache_file.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    time.sleep(SECONDS_BETWEEN_REQUESTS)  # be polite between requests
    return rows


def season_start_year(season: str) -> int:
    """'2026-27' -> 2026 (same convention as contracts.season)."""
    return int(season[:4])


# ---------------------------------------------------------------------------
# Turn each raw dict into a PlayerSeasonStats row and save it.
# ---------------------------------------------------------------------------


def deflections_per_36(hustle: dict | None) -> float | None:
    """The table is per game; per 36 minutes is fair to players with small roles."""
    if hustle is None or not hustle["MIN"]:
        return None
    return hustle["DEFLECTIONS"] / hustle["MIN"] * 36


def shot_defense_per_36(defend: dict | None, minutes_per_game: float) -> float | None:
    """Points he saves per 36 minutes by making shooters miss more than usual.

    PCT_PLUSMINUS is their shooting against him minus their usual: -0.05 means
    they make 5% fewer. Example: 14 shots faced a game in 36 minutes
        -> 0.05 * 14 * 2 points = 1.4 points saved
    """
    if defend is None or defend["PCT_PLUSMINUS"] is None or not minutes_per_game:
        return None
    return -defend["PCT_PLUSMINUS"] * defend["D_FGA"] * 2 / minutes_per_game * 36


def on_off(row: dict, team: dict, column: str) -> float | None:
    """The team's rating with him on the court minus its rating with him off it.

    The site gives "on" and the whole season, but not "off". The season is the
    average of on and off, weighted by minutes, so we can work off out:
        season = share * on + (1 - share) * off
        off    = (season - share * on) / (1 - share)

    None for a player who changed teams: his row mixes both teams.
    """
    if row["TEAM_COUNT"] != 1:
        return None
    share = min(row["GP"] * row["MIN"] / (team["GP"] * 48), 0.9)
    on = row[column]
    off = (team[column] - share * on) / (1 - share)
    return on - off


def build_stats(row: dict, season: int, defend: dict | None, hustle: dict | None, team: dict) -> PlayerSeasonStats:
    """One player's rows from the four tables -> a PlayerSeasonStats."""
    on_off_defense = on_off(row, team, "DEF_RATING")
    return PlayerSeasonStats(
        nba_player_id=row["PLAYER_ID"],
        season=season,
        games_played=row["GP"],
        minutes_per_game=row["MIN"],
        pie=row["PIE"],
        usage=row["USG_PCT"] or 0.0,
        true_shooting=row["TS_PCT"] or 0.0,
        deflections=deflections_per_36(hustle),
        shot_defense=shot_defense_per_36(defend, row["MIN"]),
        # A defensive rating is points ALLOWED, so lower is better: flip the sign.
        on_off_defense=None if on_off_defense is None else -on_off_defense,
        on_off_offense=on_off(row, team, "OFF_RATING"),
    )


def main() -> None:
    refresh = "--refresh" in sys.argv

    with SessionLocal() as session:
        # Last season includes players who have since retired or left the
        # league. They aren't in our players table, so we skip them.
        known_ids = set(session.scalars(select(Player.nba_player_id)))

        for season_name in SEASONS:
            season = season_start_year(season_name)
            rows = fetch("advanced", season_name, refresh)
            defend = {r["CLOSE_DEF_PERSON_ID"]: r for r in fetch("defend", season_name, refresh)}
            hustle = {r["PLAYER_ID"]: r for r in fetch("hustle", season_name, refresh)}
            teams = {r["TEAM_ID"]: r for r in fetch("team", season_name, refresh)}

            loaded = 0
            for r in rows:
                if r["PLAYER_ID"] not in known_ids:
                    continue
                # merge = insert, or update if (player, season) already exists,
                # so re-running is safe.
                pid = r["PLAYER_ID"]
                session.merge(build_stats(r, season, defend.get(pid), hustle.get(pid), teams[r["TEAM_ID"]]))
                loaded += 1

            print(f"{season_name}: loaded {loaded}, skipped {len(rows) - loaded} not on a roster")

        session.commit()


if __name__ == "__main__":
    main()
