"""Download today's rosters, contracts, stats, standings, picks and injuries, and load them all.

Run from the backend folder:  uv run python -m scripts.update_all
GitHub runs this every day for the live site (see .github/workflows/update-data.yml).
The teams must be in the database already (load_teams).

Everything is downloaded and checked before the database is touched. If a site is down
or sends something odd, this stops there and yesterday's data stays.
"""

import time
from collections import Counter
from collections.abc import Callable

from sqlalchemy import select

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

TRIES = 3
SECONDS_BETWEEN_TRIES = 30

TEAMS = 30
FEWEST_PLAYERS = 12  # on one team; a full roster is 15, plus up to 3 two-way players
FEWEST_CONTRACTS = 10  # on one team
FEWEST_STAT_ROWS = 300  # players with stats this season
FEWEST_PICKS = 300  # 30 teams x 2 rounds x 7 drafts is 420


def with_retries[T](download: Callable[[], T]) -> T:
    """The NBA's site often times out, so try a few times before giving up."""
    for tries_left in range(TRIES - 1, 0, -1):
        try:
            return download()
        except Exception as error:  # each site fails in its own way, and the last try still raises
            print(f"  {type(error).__name__}, trying again ({tries_left} left)")
            time.sleep(SECONDS_BETWEEN_TRIES)
    return download()


def find_problems(rosters: list[dict], contracts: dict, stats: list[dict], standings: list[dict], picks: list[dict]) -> list[str]:
    """What looks wrong with the downloads, or an empty list if they're fine."""
    problems = []
    players = Counter(r["TeamID"] for r in rosters)
    if len(players) != TEAMS or min(players.values()) < FEWEST_PLAYERS:
        problems.append(f"rosters: {len(players)} teams, smallest has {min(players.values(), default=0)} players")
    signed = [len(entries) for entries in contracts["teams"].values()]
    if len(signed) != TEAMS or min(signed) < FEWEST_CONTRACTS:
        problems.append(f"contracts: {len(signed)} teams, smallest has {min(signed, default=0)}")
    if len(stats) < FEWEST_STAT_ROWS:
        problems.append(f"stats: only {len(stats)} players")
    if len(standings) != TEAMS:
        problems.append(f"standings: {len(standings)} teams")
    if len(picks) < FEWEST_PICKS:
        problems.append(f"picks: only {len(picks)}")
    return problems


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

    changed = moves(before, current_teams())
    print(f"\n{len(changed)} players changed teams")
    for line in changed:
        print(f"  {ascii(line)[1:-1]}")


if __name__ == "__main__":
    main()
