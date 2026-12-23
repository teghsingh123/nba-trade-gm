"""Load every rostered NBA player into the players table.

Run from the backend folder:  uv run python -m scripts.load_players
Add --refresh to download fresh rosters instead of using the saved copy.
Run load_teams first: every player points at a team.
"""

import json
import re
import sys
import time
from datetime import date, datetime

from nba_api.stats.endpoints import commonteamroster
from nba_api.stats.static import teams as nba_teams

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Player

SEASON = "2026-27"
CACHE_FILE = REPO_ROOT / "data" / "raw" / f"rosters_{SEASON}.json"
SECONDS_BETWEEN_REQUESTS = 1.0


# ---------------------------------------------------------------------------
# Download rosters, with a saved copy on disk.
#
# The NBA stats site is slow and blocks clients that send requests too fast.
# So we pause between the 30 requests, and save the result to a "cache" file.
# Re-runs read the file instead, which is instant and doesn't hit the site.
# ---------------------------------------------------------------------------


def fetch_rosters(refresh: bool = False) -> list[dict]:
    """Return one dict per rostered player, e.g.
    {"TeamID": 1610612744, "PLAYER": "Stephen Curry", "PLAYER_ID": 201939,
     "POSITION": "G", "BIRTH_DATE": "MAR 14, 1988", ...}
    """
    if CACHE_FILE.exists() and not refresh:
        print(f"Using saved rosters from {CACHE_FILE.name} (pass --refresh to re-download)")
        return json.loads(CACHE_FILE.read_text())

    rows = []
    all_teams = nba_teams.get_teams()
    for i, team in enumerate(all_teams, start=1):
        print(f"[{i}/{len(all_teams)}] {team['abbreviation']}")
        roster = commonteamroster.CommonTeamRoster(
            team_id=team["id"], season=SEASON, timeout=60
        ).get_data_frames()[0]
        rows.extend(json.loads(roster.to_json(orient="records")))
        time.sleep(SECONDS_BETWEEN_REQUESTS)  # be polite: don't get rate-limited

    CACHE_FILE.write_text(json.dumps(rows, indent=1))
    print(f"Saved {len(rows)} players to {CACHE_FILE.name}")
    return rows


# ---------------------------------------------------------------------------
# Turn each raw dict into a Player and save it.
# ---------------------------------------------------------------------------


def parse_birth_date(text: str) -> date | None:
    """'MAR 14, 1988' -> date(1988, 3, 14). Blank -> None."""
   
    fmt = "%b %d, %Y"

    if not text or not text.strip():
        return None
    else:
        return datetime.strptime(text, fmt).date()


def parse_joined_on(text: str | None) -> date | None:
    """When a team signed or traded for a player, or None if it drafted him.

    'Traded from DEN on 08/20/26' -> date(2026, 8, 20)
    'Signed on 07/06/26'          -> date(2026, 7, 6)
    '#5 Pick in 2024 Draft'       -> None (and the same if a rookie's draft rights were traded)
    """
    match = re.match(r"(?:Signed|Traded from \w+|Awarded on Waivers) on (\d\d/\d\d/\d\d)$", (text or "").strip())
    return datetime.strptime(match[1], "%m/%d/%y").date() if match else None


def main() -> None:
    rows = fetch_rosters(refresh="--refresh" in sys.argv)

    with SessionLocal() as session:
        for r in rows:

            player = Player(
                nba_player_id=r["PLAYER_ID"],
                nba_team_id=r["TeamID"],
                name=r["PLAYER"],
                birth_date=parse_birth_date(r["BIRTH_DATE"]),
                position=(r["POSITION"] or "").strip() or "unknown",
                joined_on=parse_joined_on(r["HOW_ACQUIRED"]),
            )

            session.merge(player)

        session.commit()

    print(f"Loaded {len(rows)} players")


if __name__ == "__main__":
    main()
