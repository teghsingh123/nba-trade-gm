"""Download today's rosters, contracts, stats, standings, picks and injuries, and load them all.

Run from the backend folder:  uv run python -m scripts.update_all
Run it on your own computer: the NBA's site doesn't answer servers. The live site's daily
update is update_live.py, which has everything but new players and stats.
The teams must be in the database already (load_teams).

Everything is downloaded and checked before the database is touched. If a site is down
or sends something odd, this stops there and yesterday's data stays.
"""

from collections import Counter
from datetime import datetime, timedelta

from sqlalchemy import select

from app.data_updates import finish, start
from app.db import SessionLocal
from app.models import Player, Team
from scripts import (
    load_contracts,
    load_directions,
    load_draft,
    load_free_agents,
    load_injuries,
    load_picks,
    load_players,
    load_standings,
    load_stats,
)
from scripts.update_live import TEAMS, cap_lab_problems, with_retries

FEWEST_PLAYERS = 12  # on one team; a full roster is 15, plus up to 3 two-way players
FEWEST_STAT_ROWS = 300  # players with stats this season


def find_problems(rosters: list[dict], contracts: dict, stats: list[dict], standings: list[dict], picks: list[dict]) -> list[str]:
    """What looks wrong with the downloads, or an empty list if they're fine."""
    problems = []
    players = Counter(r["TeamID"] for r in rosters)
    if len(players) != TEAMS or min(players.values()) < FEWEST_PLAYERS:
        problems.append(f"rosters: {len(players)} teams, smallest has {min(players.values(), default=0)} players")
    if len(stats) < FEWEST_STAT_ROWS:
        problems.append(f"stats: only {len(stats)} players")
    if len(standings) != TEAMS:
        problems.append(f"standings: {len(standings)} teams")
    return problems + cap_lab_problems(contracts, picks)


def download_all() -> list[str]:
    """Save fresh copies of everything in data/raw. Returns what looks wrong with them."""
    this_season = load_stats.SEASONS[-1]
    rosters = with_retries(lambda: load_players.fetch_rosters(refresh=True))
    contracts = with_retries(lambda: load_contracts.fetch_contracts(refresh=True))
    for season in load_stats.SEASONS:
        for table in load_stats.DOWNLOADS:
            # Past seasons don't change, so their saved copies are fine.
            with_retries(lambda: load_stats.fetch(table, season, refresh=season == this_season))
    stats = load_stats.fetch("advanced", this_season)
    with_retries(lambda: load_free_agents.fetch_infos(load_free_agents.find_free_agent_ids()))
    with_retries(load_draft.fetch_draft_history)
    standings = with_retries(lambda: load_standings.fetch_standings(refresh=True))
    picks = with_retries(lambda: load_picks.fetch_picks(refresh=True))
    with_retries(load_injuries.fetch_injuries)
    return find_problems(rosters, contracts, stats, standings, picks)


def current_teams() -> dict[str, str]:
    """{player: his team's abbreviation, or "free agent"}"""
    with SessionLocal() as session:
        teams = {t.nba_team_id: t.abbreviation for t in session.scalars(select(Team))}
        return {p.name: teams.get(p.nba_team_id, "free agent") for p in session.scalars(select(Player))}


def moves(before: dict[str, str], after: dict[str, str]) -> list[str]:
    """Who changed teams. Example: ["Ty Jerome: MEM -> CHA"]"""
    return [f"{name}: {before[name]} -> {team}" for name, team in sorted(after.items()) if before.get(name, team) != team]


def main() -> None:
    problems = download_all()
    if problems:
        raise SystemExit("Nothing was loaded. The downloads look wrong:\n  " + "\n  ".join(problems))

    before = current_teams()
    with SessionLocal() as session:
        start(session, datetime.now().astimezone(), wait=timedelta(0))
    # The order matters: contracts, stats and injuries point at players, and directions use everything.
    for loader in (
        load_players,
        load_free_agents,
        load_contracts,
        load_stats,
        load_draft,
        load_standings,
        load_picks,
        load_injuries,
        load_directions,
    ):
        print(f"\n== {loader.__name__.removeprefix('scripts.')}")
        loader.main()
    with SessionLocal() as session:
        finish(session, datetime.now().astimezone(), worked=True)

    changed = moves(before, current_teams())
    print(f"\n{len(changed)} players changed teams")
    for line in changed:
        print(f"  {ascii(line)[1:-1]}")


if __name__ == "__main__":
    main()
