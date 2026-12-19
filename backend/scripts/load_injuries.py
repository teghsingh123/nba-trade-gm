"""Load injuries from data/injuries.csv (maintained by hand) into the injuries table.

Run from the backend folder:  uv run python -m scripts.load_injuries
Run load_players first: every injury points at a player.

CSV columns: player, team, injury_type, status, injury_date,
expected_return_date, actual_return_date, source
  - dates are YYYY-MM-DD; leave expected/actual return blank if unknown
  - status is one of: out, doubtful, questionable, day_to_day, out_for_season
  - team and source are for you (checking and citing); they aren't stored
"""

import csv
from datetime import date

from sqlalchemy import delete

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Injury, InjuryStatus
from scripts.name_matching import normalize_name, player_ids_by_name

INJURIES_CSV = REPO_ROOT / "data" / "injuries.csv"

def parse_date(text: str) -> date | None:
    if not text or not text.strip():
        return None
    else:
        return date.fromisoformat(text.strip())



def build_injury(nba_player_id: int, row: dict) -> Injury:
    """One CSV row (a dict of strings) -> an Injury.

    row looks like:
        {"player": "...", "team": "...", "injury_type": "Achilles", "status": "out_for_season",
         "injury_date": "2026-12-02", "expected_return_date": "", "actual_return_date": "", ...}
    """

    return Injury(
        nba_player_id=nba_player_id,
        injury_type=row["injury_type"].strip(),
        status=InjuryStatus(row["status"].strip()),
        injury_date=parse_date(row["injury_date"]),
        expected_return_date=parse_date(row["expected_return_date"]),
        actual_return_date=parse_date(row["actual_return_date"]),
    )


def main() -> None:
    with open(INJURIES_CSV, newline="", encoding="utf-8") as f:
        rows = list(csv.DictReader(f))

    with SessionLocal() as session:
        ids = player_ids_by_name(session)

        # Same approach as contracts: replace everything inside one transaction.
        session.execute(delete(Injury))

        unmatched = []
        for line_no, row in enumerate(rows, start=2):  # line 1 is the header
            pid = ids.get(normalize_name(row["player"]))
            if pid is None:
                unmatched.append(f"line {line_no}: {row['player']}")
                continue
            session.add(build_injury(pid, row))

        session.commit()

    print(f"Loaded {len(rows) - len(unmatched)} injuries")
    if unmatched:
        print(f"No matching player ({len(unmatched)}): {', '.join(unmatched)}")


if __name__ == "__main__":
    main()
