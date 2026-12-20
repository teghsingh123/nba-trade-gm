"""Load all 30 NBA teams into the teams table.

Run from the backend folder:  uv run python -m scripts.load_teams
Safe to run again: it updates existing teams instead of duplicating them.
"""

import csv

from nba_api.stats.static import teams as nba_teams

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Team, TeamDirection

STRATEGY_CSV = REPO_ROOT / "data" / "team_directions.csv"


def load_strategies() -> dict[str, dict]:
    """Read data/team_directions.csv into one dict per team, keyed by abbreviation:

    {"ATL": {"direction": TeamDirection.BUYING, "cutting_salary": False, "star_hunting": False}, ...}
    """
    strategies = {}
    with open(STRATEGY_CSV, newline="") as f:
        for row in csv.DictReader(f):  # each row is a dict of strings: {"abbreviation": "ATL", ...}
            strategies[row["abbreviation"]] = {
                "direction": TeamDirection(row["direction"]),
                "cutting_salary": row["cutting_salary"].strip().lower() == "true",
                "star_hunting": row["star_hunting"].strip().lower() == "true"
            }
    return strategies


def main() -> None:
    strategies = load_strategies()

    # A session is your conversation with the database. `with` closes it for you.
    with SessionLocal() as session:
        for t in nba_teams.get_teams():  # 30 dicts, e.g. {"id": 1610612737, "city": "Atlanta", ...}

            strategy = strategies[t["abbreviation"]]

            team = Team(
                nba_team_id=t["id"],
                abbreviation=t["abbreviation"],
                # The name people know, taken from the full name: nba_api's "city" is
                # the real city, which for GSW is "San Francisco", not "Golden State".
                city=t["full_name"].removesuffix(" " + t["nickname"]),
                nickname=t["nickname"],
                direction=strategy["direction"],
                cutting_salary=strategy["cutting_salary"],
                star_hunting=strategy["star_hunting"],
            )

            # merge = "insert this row, or update it if the primary key already exists".
            # That's why running the script twice doesn't create duplicates.
            session.merge(team)

        session.commit()  # nothing is saved until you commit

    print(f"Loaded {len(strategies)} teams")


if __name__ == "__main__":
    main()
