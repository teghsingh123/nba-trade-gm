"""Load today's moves, records, contracts, picks and injuries.

Run from the backend folder:  uv run python -m scripts.update_live
GitHub runs this every day for the live site (see .github/workflows/update-data.yml).

It leaves out player stats and brand-new players, because the NBA's site doesn't answer
servers. To get those too, run update_all from your own computer.
"""

from collections.abc import Callable
from time import sleep

from scripts import load_contracts, load_directions, load_espn, load_injuries, load_picks

TRIES = 3
SECONDS_BETWEEN_TRIES = 30

TEAMS = 30
FEWEST_CONTRACTS = 10  # on one team
FEWEST_PICKS = 300  # 30 teams x 2 rounds x 7 drafts is 420


def with_retries[T](download: Callable[[], T]) -> T:
    """Sites time out sometimes, so try a few times before giving up."""
    for tries_left in range(TRIES - 1, 0, -1):
        try:
            return download()
        except Exception as error:  # each site fails in its own way, and the last try still raises
            print(f"  {type(error).__name__}, trying again ({tries_left} left)")
            sleep(SECONDS_BETWEEN_TRIES)
    return download()


def cap_lab_problems(contracts: dict, picks: list[dict]) -> list[str]:
    """What looks wrong with the contracts and picks, or an empty list if they're fine."""
    problems = []
    signed = [len(entries) for entries in contracts["teams"].values()]
    if len(signed) != TEAMS or min(signed) < FEWEST_CONTRACTS:
        problems.append(f"contracts: {len(signed)} teams, smallest has {min(signed, default=0)}")
    if len(picks) < FEWEST_PICKS:
        problems.append(f"picks: only {len(picks)}")
    return problems


def main() -> None:
    # Download and check these before changing anything. The other two check their own.
    contracts = with_retries(lambda: load_contracts.fetch_contracts(refresh=True))
    picks = with_retries(lambda: load_picks.fetch_picks(refresh=True))
    problems = cap_lab_problems(contracts, picks)
    if problems:
        raise SystemExit("Nothing was loaded. The downloads look wrong:\n  " + "\n  ".join(problems))

    # The order matters: directions use everything else.
    with_retries(load_espn.main)
    load_contracts.main()
    load_picks.main()
    with_retries(load_injuries.main)
    load_directions.main()


if __name__ == "__main__":
    main()
