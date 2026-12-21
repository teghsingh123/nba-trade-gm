"""Load free agents: players who played recently but are on no roster now.

Run from the backend folder:  uv run python -m scripts.load_free_agents
Add --refresh to look every player up again instead of using the saved copy.
Run load_players and load_stats first (this reads their saved files), then run
load_stats again afterwards so the free agents get their stats rows.

nba_api has no "free agents" list, so we work it out:
    everyone in the stats files  -  everyone on a roster
Some of these players may have retired or be playing overseas; the NBA's data
doesn't tell us which.
"""

import json
import sys
import time
from datetime import date

from nba_api.stats.endpoints import commonplayerinfo

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Player

RAW_DIR = REPO_ROOT / "data" / "raw"
CACHE_FILE = RAW_DIR / "free_agents.json"
SECONDS_BETWEEN_REQUESTS = 1.0

# Rosters say "G-F"; this endpoint says "Guard-Forward". Same thing, shorter.
SHORT_POSITION = {"Guard": "G", "Forward": "F", "Center": "C"}


def read_raw(name: str) -> list[dict]:
    return json.loads((RAW_DIR / name).read_text(encoding="utf-8"))


def find_free_agent_ids() -> list[int]:
    """Ids of players in either season's stats who are on no roster."""
    rostered = {r["PLAYER_ID"] for r in read_raw("rosters_2026-27.json")}
    played = {
        r["PLAYER_ID"]
        for season in ("2025-26", "2026-27")
        for r in read_raw(f"stats_advanced_{season}.json")
    }
    return sorted(played - rostered)


def fetch_infos(ids: list[int], refresh: bool = False) -> list[dict]:
    """One dict per player (name, position, birth date), using the saved copy when we have it."""
    saved = {}
    if CACHE_FILE.exists() and not refresh:
        saved = {r["PERSON_ID"]: r for r in read_raw(CACHE_FILE.name)}

    missing = [i for i in ids if i not in saved]
    for n, player_id in enumerate(missing, start=1):
        info = commonplayerinfo.CommonPlayerInfo(player_id=player_id, timeout=60)
        row = info.get_normalized_dict()["CommonPlayerInfo"][0]
        saved[player_id] = row
        print(f"[{n}/{len(missing)}] {ascii(row['DISPLAY_FIRST_LAST'])}")
        # Save after every player: if the site cuts us off, the next run continues from here.
        CACHE_FILE.write_text(json.dumps(list(saved.values()), indent=1), encoding="utf-8")
        time.sleep(SECONDS_BETWEEN_REQUESTS)  # be polite: don't get rate-limited

    return [saved[i] for i in ids]


def short_position(text: str) -> str:
    """'Guard-Forward' -> 'G-F'. Blank -> 'unknown'."""
    return "-".join(SHORT_POSITION.get(part, part) for part in text.split("-")) or "unknown"


def main() -> None:
    rows = fetch_infos(find_free_agent_ids(), refresh="--refresh" in sys.argv)

    with SessionLocal() as session:
        for r in rows:
            birth = r["BIRTHDATE"]  # "1988-11-12T00:00:00"
            session.merge(
                Player(
                    nba_player_id=r["PERSON_ID"],
                    nba_team_id=None,  # NULL = free agent
                    name=r["DISPLAY_FIRST_LAST"],
                    birth_date=date.fromisoformat(birth[:10]) if birth else None,
                    position=short_position((r["POSITION"] or "").strip()),
                )
            )
        session.commit()

    print(f"Loaded {len(rows)} free agents")


if __name__ == "__main__":
    main()
