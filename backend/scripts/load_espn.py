"""Load who's on every team, and every team's record, from ESPN.

Run from the backend folder:  uv run python -m scripts.load_espn
Run load_players first: this only moves players who are in the database already.

The NBA's own site has more (new players, how a team got someone, stats), but it doesn't
answer servers like GitHub's. ESPN does, so the live site gets its daily moves from here.

Data from ESPN (https://www.espn.com/nba). Read at run time; not saved or redistributed.
"""

import json
import urllib.request
from dataclasses import dataclass
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Player, Team
from scripts.load_players import parse_joined_on, trade_dates
from scripts.name_matching import normalize_name

SITE = "https://site.api.espn.com/apis"
ROSTER_URL = SITE + "/site/v2/sports/basketball/nba/teams/{}/roster"
STANDINGS_URL = SITE + "/v2/sports/basketball/nba/standings"

# ESPN's number for each team
ESPN_IDS = {
    "ATL": 1, "BOS": 2, "BKN": 17, "CHA": 30, "CHI": 4, "CLE": 5, "DAL": 6, "DEN": 7, "DET": 8, "GSW": 9,
    "HOU": 10, "IND": 11, "LAC": 12, "LAL": 13, "MEM": 29, "MIA": 14, "MIL": 15, "MIN": 16, "NOP": 3, "NYK": 18,
    "OKC": 25, "ORL": 19, "PHI": 20, "PHX": 21, "POR": 22, "SAC": 23, "SAS": 24, "TOR": 28, "UTA": 26, "WAS": 27,
}  # fmt: skip

FEWEST_PLAYERS = 12  # on one team; a full roster is 15, plus up to 3 two-way players
FEWEST_KNOWN = 0.9  # share of ESPN's players we should recognize; fewer means something changed


@dataclass
class Espn:
    rosters: dict[str, list[str]]  # {"GSW": ["Stephen Curry", ...]}
    records: dict[str, tuple[int, int]]  # {"GSW": (15, 16)}, wins and losses


def get_json(url: str) -> dict:
    with urllib.request.urlopen(url, timeout=30) as response:
        return json.loads(response.read())


def fetch_espn() -> Espn:
    rosters = {
        team: [player["displayName"] for player in get_json(ROSTER_URL.format(espn_id))["athletes"]]
        for team, espn_id in ESPN_IDS.items()
    }
    small = [team for team, names in rosters.items() if len(names) < FEWEST_PLAYERS]
    if small:
        raise ValueError(f"ESPN's rosters look wrong for {', '.join(small)}")

    abbreviations = {str(espn_id): team for team, espn_id in ESPN_IDS.items()}
    records = {}
    for conference in get_json(STANDINGS_URL)["children"]:
        for entry in conference["standings"]["entries"]:
            stats = {s["name"]: s.get("value") for s in entry["stats"]}
            records[abbreviations[entry["team"]["id"]]] = (int(stats["wins"]), int(stats["losses"]))
    if len(records) != len(ESPN_IDS):
        raise ValueError(f"ESPN's standings have {len(records)} teams")
    return Espn(rosters, records)


def how_acquired(old_team: str | None, today: date) -> str:
    """The same words the NBA's rosters use, so trade_dates can read them.

    ESPN doesn't say how he moved, so we guess: from another team is a trade, from
    free agency is a signing. The next load_players has the real answer.
    """
    day = f"{today:%m/%d/%y}"
    return f"Traded from {old_team} on {day}" if old_team else f"Signed on {day}"


def move_players(players: list[Player], teams: dict[str, int], rosters: dict[str, list[str]], today: date) -> list[str]:
    """Put everyone on the team ESPN has him on, or make him a free agent. Returns who moved."""
    new_team = {normalize_name(name): team for team, names in rosters.items() for name in names}
    known = {normalize_name(p.name) for p in players}
    unknown = [name for names in rosters.values() for name in names if normalize_name(name) not in known]
    if len(unknown) > (1 - FEWEST_KNOWN) * len(new_team):
        raise ValueError(f"{len(unknown)} of ESPN's players aren't in the database")
    if unknown:
        print(f"Not in the database yet, load_players adds them: {', '.join(ascii(n)[1:-1] for n in unknown)}")

    abbreviations = {team_id: team for team, team_id in teams.items()}
    moved = []
    for player in players:
        old = abbreviations.get(player.nba_team_id)
        new = new_team.get(normalize_name(player.name))
        if new == old:
            continue
        player.nba_team_id = teams[new] if new else None
        player.joined_on = player.new_deal = player.banned_until = player.alone_until = None
        if new:
            words = how_acquired(old, today)
            player.joined_on = parse_joined_on(words)
            player.banned_until, player.alone_until = trade_dates(words)
        moved.append(f"{player.name}: {old or 'free agent'} -> {new or 'free agent'}")
    return moved


def main() -> None:
    espn = fetch_espn()
    with SessionLocal() as session:
        teams = {t.abbreviation: t for t in session.scalars(select(Team))}
        ids = {abbreviation: t.nba_team_id for abbreviation, t in teams.items()}
        moved = move_players(list(session.scalars(select(Player))), ids, espn.rosters, date.today())
        for abbreviation, (wins, losses) in espn.records.items():
            teams[abbreviation].wins, teams[abbreviation].losses = wins, losses
        session.commit()

    print(f"{len(moved)} players changed teams")
    for line in moved:
        print(f"  {ascii(line)[1:-1]}")


if __name__ == "__main__":
    main()
