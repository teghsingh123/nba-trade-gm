"""Load every team's wins and losses this season (used to predict draft spots).

Run from the backend folder:  uv run python -m scripts.load_standings
Add --refresh to download today's standings instead of using the saved copy.
Run load_teams first.
"""

import json
import sys

from nba_api.stats.endpoints import leaguestandingsv3
from sqlalchemy import select

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Team

SEASON = "2026-27"
CACHE_FILE = REPO_ROOT / "data" / "raw" / f"standings_{SEASON}.json"


def fetch_standings(refresh: bool = False) -> list[dict]:
    """One dict per team, with TeamID, WINS and LOSSES among its keys."""
    if refresh or not CACHE_FILE.exists():
        response = leaguestandingsv3.LeagueStandingsV3(season=SEASON, timeout=60)
        CACHE_FILE.write_text(json.dumps(response.get_normalized_dict()["Standings"]), encoding="utf-8")
        print(f"Downloaded {CACHE_FILE.name}")
    return json.loads(CACHE_FILE.read_text(encoding="utf-8"))


def main() -> None:
    records = {row["TeamID"]: (row["WINS"], row["LOSSES"]) for row in fetch_standings("--refresh" in sys.argv)}
    with SessionLocal() as session:
        teams = session.scalars(select(Team)).all()
        for team in teams:
            team.wins, team.losses = records[team.nba_team_id]
        session.commit()
        print(f"Records loaded for {len(teams)} teams")


if __name__ == "__main__":
    main()
