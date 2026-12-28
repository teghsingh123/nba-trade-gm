"""Load every rostered NBA player into the players table.

Run from the backend folder:  uv run python -m scripts.load_players
Add --refresh to download fresh rosters instead of using the saved copy.
Run load_teams first: every player points at a team.
"""

import csv
import json
import re
import sys
import time
from datetime import date, datetime, timedelta

from nba_api.stats.endpoints import commonteamroster
from nba_api.stats.static import teams as nba_teams

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import Player

SEASON = "2026-27"
CACHE_FILE = REPO_ROOT / "data" / "raw" / f"rosters_{SEASON}.json"
SECONDS_BETWEEN_REQUESTS = 1.0

# Players who signed again with the team they were already on. By hand: the rosters still show
# how he first got there. Coby White re-signed in July, but his row says "Traded from CHI".
NEW_DEALS_CSV = REPO_ROOT / "data" / "new_deals.csv"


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


def months_later(day: date, months: int) -> date:
    """The same day some months later (or that month's last day, if it's shorter)."""
    month_index = day.month - 1 + months
    year, month = day.year + month_index // 12, month_index % 12 + 1
    next_month = date(year + month // 12, month % 12 + 1, 1)
    return min(date(year, month, 1) + timedelta(days=day.day - 1), next_month - timedelta(days=1))


def trade_dates(how_acquired: str | None) -> tuple[date | None, date | None]:
    """(first day he can be traded, first day his salary can be combined), from the league's rules.

    A signed player waits three months, and at least until December 15.
    A player claimed on waivers waits 30 days.
    A player who came in a trade can be traded again at once, but for two months his salary
    can't be added to a teammate's to match a bigger one. (A trade between December 11 and 16
    only counts until February 10, so he can be combined before the deadline.)

    Players who re-signed or extended can have other dates: see data/new_deals.csv.
    Left out: a player taken into cap room can be combined at once. The data doesn't say who.
    Source: hoopsrumors.com, "Special Trade Eligibility Dates For 2026/27".

    Examples:
        'Signed on 07/06/26'          -> (December 15, None)
        'Signed on 11/25/26'          -> (February 25, None)
        'Traded from LAC on 12/16/26' -> (None, February 10)
    """
    day = parse_joined_on(how_acquired)
    if day is None:
        return None, None
    if how_acquired.startswith("Traded"):
        if day.month == 12 and 11 <= day.day <= 16:
            return None, date(day.year + 1, 2, 10)
        return None, months_later(day, 2)
    if how_acquired.startswith("Awarded"):
        return day + timedelta(days=30), None
    season_start = day.year if day.month >= 7 else day.year - 1
    return max(months_later(day, 3), date(season_start, 12, 15)), None


def read_new_deals() -> dict[str, tuple[str, date | None]]:
    """{player: ("re-signed" or "extended", first day he can be traded)}, from data/new_deals.csv.

    The date is None when he can already be traded.
    """
    with NEW_DEALS_CSV.open(encoding="utf-8", newline="") as f:
        return {
            row["player"]: (row["deal"], date.fromisoformat(row["until"]) if row["until"] else None)
            for row in csv.DictReader(f)
        }


def main() -> None:
    rows = fetch_rosters(refresh="--refresh" in sys.argv)
    new_deals = read_new_deals()
    unknown = set(new_deals) - {r["PLAYER"] for r in rows}
    if unknown:
        raise SystemExit(f"Not on any roster, check the spelling in {NEW_DEALS_CSV.name}: {', '.join(sorted(unknown))}")

    with SessionLocal() as session:
        for r in rows:
            banned_until, alone_until = trade_dates(r["HOW_ACQUIRED"])
            new_deal, deal_ban = new_deals.get(r["PLAYER"], (None, None))

            player = Player(
                nba_player_id=r["PLAYER_ID"],
                nba_team_id=r["TeamID"],
                name=r["PLAYER"],
                birth_date=parse_birth_date(r["BIRTH_DATE"]),
                position=(r["POSITION"] or "").strip() or "unknown",
                joined_on=parse_joined_on(r["HOW_ACQUIRED"]),
                new_deal=new_deal,
                banned_until=deal_ban or banned_until,
                alone_until=alone_until,
            )

            session.merge(player)

        session.commit()

    print(f"Loaded {len(rows)} players")


if __name__ == "__main__":
    main()
