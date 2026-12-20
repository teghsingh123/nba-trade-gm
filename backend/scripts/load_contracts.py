"""Load current and future contracts into the contracts table.

Run from the backend folder:  uv run python -m scripts.load_contracts
Add --refresh to re-download the source file.
Run load_teams and load_players first: every contract points at a player.

Contract data courtesy of cap-lab by lblommesteyn
(https://github.com/lblommesteyn/cap-lab), compiled from Basketball-Reference.
Downloaded at run time into data/raw (git-ignored); not redistributed here.
"""

import json
import sys
import urllib.request

from sqlalchemy import delete

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Contract, ContractOption
from scripts.name_matching import normalize_name, player_ids_by_name

SOURCE_URL = (
    "https://raw.githubusercontent.com/lblommesteyn/cap-lab/main/sources/"
    "contracts_full_2026_27.json"
)
CACHE_FILE = REPO_ROOT / "data" / "raw" / "contracts_2026_27.json"

# Same player, spelled differently by the two sources: {cap-lab name: nba_api name}
NAME_ALIASES = {
    "Ron Holland": "Ronald Holland II",
}


# ---------------------------------------------------------------------------
# Download.
# ---------------------------------------------------------------------------


def fetch_contracts(refresh: bool = False) -> dict:
    if refresh or not CACHE_FILE.exists():
        urllib.request.urlretrieve(SOURCE_URL, CACHE_FILE)
        print(f"Downloaded {CACHE_FILE.name}")
    return json.loads(CACHE_FILE.read_text(encoding="utf-8"))


# ---------------------------------------------------------------------------
# Turn one cap-lab entry into Contract rows.
# ---------------------------------------------------------------------------


def build_contracts(nba_player_id: int, entry: dict, first_season: int) -> list[Contract]:
    """One cap-lab entry -> one Contract per season with a salary.

    entry looks like:
        {"player": "Stephen Curry",
         "years":   [62587158.0, 55700000.0, 60156000.0, 0.0, 0.0, 0.0],
         "options": [null,       null,       "player",   null, null, null], ...}
    Position 0 is the 2026-27 season (first_season = 2026), position 1 is 2027-28, ...
    """
    contracts = []
    for position, (salary, option) in enumerate(zip(entry["years"], entry["options"])):
        if salary == 0.0:
            continue

        contracts.append(Contract(
            nba_player_id=nba_player_id,
            season=first_season+position,
            salary=round(salary),
            option_type=ContractOption(option) if option else None,
        ))

    return contracts


def main() -> None:
    data = fetch_contracts(refresh="--refresh" in sys.argv)
    first_season = int(data["seasons"][0][:4])  # "2026-27" -> 2026

    with SessionLocal() as session:
        ids = player_ids_by_name(session)

        # Contracts have auto-numbered ids, so merge can't spot duplicates.
        # Instead: delete every contract, then insert fresh, in ONE transaction.
        # If anything fails before commit, the delete is rolled back too.
        session.execute(delete(Contract))

        loaded, unmatched, waived = 0, [], 0
        for team, entries in data["teams"].items():
            for entry in entries:
                if entry.get("waived"):  # dead money, not a tradable player
                    waived += 1
                    continue
                name = NAME_ALIASES.get(entry["player"], entry["player"])
                pid = ids.get(normalize_name(name)) # type: ignore
                if pid is None:
                    unmatched.append(f"{entry['player']} ({team})")
                    continue
                session.add_all(build_contracts(pid, entry, first_season))
                loaded += 1

        session.commit()

    print(f"Players with contracts: {loaded} | skipped waived: {waived}")
    if unmatched:
        print(f"No matching player ({len(unmatched)}): {', '.join(unmatched)}")


if __name__ == "__main__":
    main()
