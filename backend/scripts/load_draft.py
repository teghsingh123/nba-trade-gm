"""Load when and where each player was drafted (used to rate rookies).

Run from the backend folder:  uv run python -m scripts.load_draft
Add --refresh to download the draft history again instead of using the saved copy.
Run load_players and load_free_agents first. Undrafted players stay empty.
"""

import json
import sys

from nba_api.stats.endpoints import drafthistory
from sqlalchemy import select

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Player

CACHE_FILE = REPO_ROOT / "data" / "raw" / "draft_history.json"


def fetch_draft_history(refresh: bool = False) -> list[dict]:
    """One dict per drafted player, with PERSON_ID, SEASON ("2026") and OVERALL_PICK among its keys."""
    if refresh or not CACHE_FILE.exists():
        response = drafthistory.DraftHistory(timeout=60)
        CACHE_FILE.write_text(json.dumps(response.get_normalized_dict()["DraftHistory"]), encoding="utf-8")
        print(f"Downloaded {CACHE_FILE.name}")
    return json.loads(CACHE_FILE.read_text(encoding="utf-8"))


def draft_spots(rows: list[dict]) -> dict[int, tuple[int, int]]:
    """{nba_player_id: (draft year, overall pick)}. Skips old rows with no pick number."""
    return {r["PERSON_ID"]: (int(r["SEASON"]), r["OVERALL_PICK"]) for r in rows if r["OVERALL_PICK"]}


def main() -> None:
    spots = draft_spots(fetch_draft_history("--refresh" in sys.argv))
    with SessionLocal() as session:
        players = session.scalars(select(Player)).all()
        for player in players:
            player.draft_year, player.draft_pick = spots.get(player.nba_player_id, (None, None))
        session.commit()
        drafted = sum(p.draft_pick is not None for p in players)
        print(f"Draft spots loaded for {drafted} of {len(players)} players")


if __name__ == "__main__":
    main()
