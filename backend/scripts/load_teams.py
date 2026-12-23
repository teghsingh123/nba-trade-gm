"""Load all 30 NBA teams into the teams table.

Run from the backend folder:  uv run python -m scripts.load_teams
Safe to run again: it updates existing teams instead of duplicating them.
A team's direction isn't set here: load_directions works it out from the other data.
"""

import csv

from nba_api.stats.static import teams as nba_teams

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Team, TeamDirection

FLAGS_CSV = REPO_ROOT / "data" / "team_flags.csv"


def load_flags() -> dict[str, dict]:
    """Read data/team_flags.csv into one dict per team, keyed by abbreviation:

    {"ATL": {"cutting_salary": False, "star_hunting": False}, ...}
    """
    flags = {}
    with open(FLAGS_CSV, newline="") as f:
        for row in csv.DictReader(f):  # each row is a dict of strings: {"abbreviation": "ATL", ...}
            flags[row["abbreviation"]] = {
                "cutting_salary": row["cutting_salary"].strip().lower() == "true",
                "star_hunting": row["star_hunting"].strip().lower() == "true"
            }
    return flags


def main() -> None:
    flags = load_flags()

    # A session is your conversation with the database. `with` closes it for you.
    with SessionLocal() as session:
        for t in nba_teams.get_teams():  # 30 dicts, e.g. {"id": 1610612737, "city": "Atlanta", ...}

            team_flags = flags[t["abbreviation"]]
            saved = session.get(Team, t["id"])

            team = Team(
                nba_team_id=t["id"],
                abbreviation=t["abbreviation"],
                # The name people know, taken from the full name: nba_api's "city" is
                # the real city, which for GSW is "San Francisco", not "Golden State".
                city=t["full_name"].removesuffix(" " + t["nickname"]),
                nickname=t["nickname"],
                direction=saved.direction if saved else TeamDirection.RETOOLING,  # until load_directions
                cutting_salary=team_flags["cutting_salary"],
                star_hunting=team_flags["star_hunting"],
            )

            # merge = "insert this row, or update it if the primary key already exists".
            # That's why running the script twice doesn't create duplicates.
            session.merge(team)

        session.commit()  # nothing is saved until you commit

    print(f"Loaded {len(flags)} teams")


if __name__ == "__main__":
    main()
