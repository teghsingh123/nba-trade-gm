"""Load today's injuries from ESPN into the injuries table.

Run from the backend folder:  uv run python -m scripts.load_injuries
Injuries change every day, so run it whenever you want fresh ones. It always
downloads the list again; if ESPN can't be reached, it uses the last copy.
Run load_players first: every injury points at a player.

ESPN is often vague ("Knee surgery" for a torn ACL), and how serious an injury is
matters a lot to the value model. data/injury_corrections.csv fixes those by hand:

  player        his name
  espn_type     what ESPN calls it ("Knee"). The correction only counts while ESPN
                lists him with this, so an old ACL note can't stick to a new ankle sprain.
  injury_type   the better description
  no_return     "yes" = nobody knows if or when he'll be back, whatever date ESPN guesses
  source        for you; it isn't stored

Data from ESPN's injury page (https://www.espn.com/nba/injuries). Downloaded at run
time into data/raw (git-ignored); not redistributed here.
"""

import csv
import json
import urllib.request
from datetime import date, timedelta

from sqlalchemy import delete

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Injury, InjuryStatus
from app.valuation.availability import season_dates
from app.valuation.skill import CURRENT_SEASON
from scripts.name_matching import normalize_name, player_ids_by_name

SOURCE_URL = "https://site.api.espn.com/apis/site/v2/sports/basketball/nba/injuries"
CACHE_FILE = REPO_ROOT / "data" / "raw" / "injuries.json"
CORRECTIONS_CSV = REPO_ROOT / "data" / "injury_corrections.csv"

NOT_INJURIES = {"Rest", "Personal"}  # reasons to miss a game that say nothing about his health
STATUSES = {
    "Out": InjuryStatus.OUT,
    "Doubtful": InjuryStatus.DOUBTFUL,
    "Questionable": InjuryStatus.QUESTIONABLE,
    "Day-To-Day": InjuryStatus.DAY_TO_DAY,
}
LONG_ABSENCE = timedelta(days=60)


def fetch_injuries() -> list[dict]:
    """ESPN's list, one dict per injured player."""
    try:
        with urllib.request.urlopen(SOURCE_URL, timeout=30) as response:
            text = response.read().decode("utf-8")
        entries = read_entries(text)
        CACHE_FILE.write_text(text, encoding="utf-8")
    except (OSError, ValueError, KeyError) as error:  # no internet, or not the JSON we expect
        if not CACHE_FILE.exists():
            raise
        print(f"Couldn't get today's list from ESPN ({error}). Using the last copy.")
        entries = read_entries(CACHE_FILE.read_text(encoding="utf-8"))
    return entries


def read_entries(text: str) -> list[dict]:
    entries = [entry for team in json.loads(text)["injuries"] for entry in team["injuries"]]
    if not entries:  # never true during a season, and it would wipe every injury we have
        raise ValueError("the list is empty")
    return entries


def read_corrections() -> dict[str, dict]:
    """{normalized player name: his row in the CSV}"""
    with open(CORRECTIONS_CSV, newline="", encoding="utf-8") as f:
        return {normalize_name(row["player"]): row for row in csv.DictReader(f)}


def describe(details: dict) -> str:
    """ESPN's body part + detail, as one description.

    Examples: Ankle + Sprain -> "Ankle sprain", Pectoral + Ruptured -> "Ruptured pectoral",
              Knee + nothing -> "Knee"
    """
    part, detail = details.get("type") or "Undisclosed", details.get("detail")
    if detail in (None, "Not Specified"):
        return part
    if detail == "Ruptured":
        return f"Ruptured {part.lower()}"
    return f"{part} {detail.lower()}"


def build_injury(nba_player_id: int, entry: dict, correction: dict | None) -> Injury | None:
    """One ESPN entry -> an Injury, or None if it isn't really an injury."""
    details = entry.get("details") or {}
    if details.get("type") in NOT_INJURIES:
        return None

    back = date.fromisoformat(details["returnDate"]) if details.get("returnDate") else None
    status = STATUSES.get(entry["status"], InjuryStatus.OUT)
    season_end = season_dates(CURRENT_SEASON)[1]
    if back and back >= season_end:
        status = InjuryStatus.OUT_FOR_SEASON

    return Injury(
        nba_player_id=nba_player_id,
        injury_type=correction["injury_type"] if correction else describe(details),
        status=status,
        expected_return_date=None if correction and correction["no_return"] == "yes" else back,
    )


def worth_checking(entry: dict, today: date) -> bool:
    """Might this be more serious than ESPN's short description says?"""
    details = entry.get("details") or {}
    back = details.get("returnDate")
    long = back is not None and date.fromisoformat(back) - today >= LONG_ABSENCE
    return long or details.get("detail") == "Surgery"


def main() -> None:
    entries = fetch_injuries()
    corrections = read_corrections()
    today = date.today()

    with SessionLocal() as session:
        ids = player_ids_by_name(session)
        injuries: dict[int, Injury] = {}
        unmatched, to_check = [], []
        for entry in entries:
            name = entry["athlete"]["displayName"]
            pid = ids.get(normalize_name(name))
            if pid is None:
                unmatched.append(name)
                continue
            correction = corrections.get(normalize_name(name))
            if correction and correction["espn_type"] != (entry.get("details") or {}).get("type"):
                correction = None  # a different injury now
            injury = build_injury(pid, entry, correction)
            if injury is None:
                continue
            injuries[pid] = injury
            if correction is None and worth_checking(entry, today):
                to_check.append(f"  {name} ({injury.injury_type}): {entry.get('shortComment', '')}")

        # Same approach as contracts: replace everything inside one transaction.
        session.execute(delete(Injury))
        session.add_all(injuries.values())
        session.commit()

    print(f"Loaded {len(injuries)} injuries")
    if unmatched:
        print(f"No matching player ({len(unmatched)}): {', '.join(unmatched)}")
    if to_check:
        print("Long absences or surgeries with no correction. If one is a torn ACL, Achilles or")
        print("patellar tendon, add it to data/injury_corrections.csv:")
        print("\n".join(to_check))


if __name__ == "__main__":
    main()
