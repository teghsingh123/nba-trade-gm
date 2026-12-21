"""Load the last three seasons' player stats into player_season_stats.

Run from the backend folder:  uv run python -m scripts.load_stats
Add --refresh to download fresh stats instead of using the saved copies.
Run load_players first: every stats row points at a player.

Why three seasons: in December a season is only ~25 games old, so this season
alone is noisy. And a star who missed all of last season (Tyrese Haliburton)
would look like an unknown player without the one before it.
"""

import json
import sys
import time

from nba_api.stats.endpoints import leaguedashplayerstats
from sqlalchemy import select

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Player, PlayerSeasonStats

SEASONS = ["2024-25", "2025-26", "2026-27"]  # nba_api's season names
RAW_DIR = REPO_ROOT / "data" / "raw"
SECONDS_BETWEEN_REQUESTS = 1.0


# ---------------------------------------------------------------------------
# Download one season's advanced stats, with a saved copy on disk
# (same caching idea as load_players).
# ---------------------------------------------------------------------------


def fetch_season(season: str, refresh: bool = False) -> list[dict]:
    """Return one dict per player who played that season, e.g.
    {"PLAYER_ID": 201939, "PLAYER_NAME": "Stephen Curry", "GP": 15,
     "MIN": 27.8, "PIE": 0.211, ...}

    Note: "MIN" is minutes PER GAME here, even though we ask for totals.
    """
    cache_file = RAW_DIR / f"stats_advanced_{season}.json"
    if cache_file.exists() and not refresh:
        print(f"Using saved stats from {cache_file.name} (pass --refresh to re-download)")
        return json.loads(cache_file.read_text(encoding="utf-8"))

    print(f"Downloading {season} stats...")
    df = leaguedashplayerstats.LeagueDashPlayerStats(
        season=season,
        measure_type_detailed_defense="Advanced",
        per_mode_detailed="Totals",
        timeout=60,
    ).get_data_frames()[0]
    rows = json.loads(df.to_json(orient="records"))

    cache_file.write_text(json.dumps(rows, indent=1), encoding="utf-8")
    print(f"Saved {len(rows)} players to {cache_file.name}")
    time.sleep(SECONDS_BETWEEN_REQUESTS)  # be polite between seasons
    return rows


def season_start_year(season: str) -> int:
    """'2026-27' -> 2026 (same convention as contracts.season)."""
    return int(season[:4])


# ---------------------------------------------------------------------------
# Turn each raw dict into a PlayerSeasonStats row and save it.
# ---------------------------------------------------------------------------


def build_stats(row: dict, season: int) -> PlayerSeasonStats:
    """One nba_api row -> a PlayerSeasonStats.

    row looks like the example in fetch_season() above.
    """
    
    return PlayerSeasonStats(
        nba_player_id=row["PLAYER_ID"],
        season=season,
        games_played=row["GP"],
        minutes_per_game=row["MIN"],
        pie=row["PIE"],
        usage=row["USG_PCT"] or 0.0,
        true_shooting=row["TS_PCT"] or 0.0,
    )


def main() -> None:
    refresh = "--refresh" in sys.argv

    with SessionLocal() as session:
        # Last season includes players who have since retired or left the
        # league. They aren't in our players table, so we skip them.
        known_ids = set(session.scalars(select(Player.nba_player_id)))

        for season_name in SEASONS:
            season = season_start_year(season_name)
            rows = fetch_season(season_name, refresh)

            loaded = 0
            for r in rows:
                if r["PLAYER_ID"] not in known_ids:
                    continue
                # merge = insert, or update if (player, season) already exists,
                # so re-running is safe.
                session.merge(build_stats(r, season))
                loaded += 1

            print(f"{season_name}: loaded {loaded}, skipped {len(rows) - loaded} not on a roster")

        session.commit()


if __name__ == "__main__":
    main()
