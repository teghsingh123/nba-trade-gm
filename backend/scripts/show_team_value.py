"""Print what one player is worth to each of the 30 teams, in $M.

Run from the backend folder:  uv run python -m scripts.show_team_value "Stephen Curry"
Several players work too:     uv run python -m scripts.show_team_value "Cooper Flagg" "LeBron James"
"""

import sys
from datetime import date

from app.db import SessionLocal
from app.player_data import load_players, load_teams
from app.valuation.team_lens import value_to_team


def main() -> None:
    today = date.today()
    with SessionLocal() as session:
        players = {p.name: p for p in load_players(session, today).values()}
        teams = load_teams(session)

    for name in sys.argv[1:] or ["Stephen Curry"]:
        p = players.get(name)
        if p is None:
            print(f"{name}: not found\n")
            continue
        if not p.salaries:
            print(f"{name}: no contract in our data\n")
            continue
        owner = teams[p.nba_team_id].abbreviation if p.nba_team_id in teams else "FA"
        print(f"{name} ({owner}, age {p.age}) - value to each team, $M:")

        rows = sorted(
            ((value_to_team(p.skills, p.availability, p.salaries, today, t), t) for t in teams.values()),
            key=lambda row: row[0],
            reverse=True,
        )
        for value, t in rows:
            flags = " ".join(f for f, on in [("cutting_salary", t.cutting_salary), ("star_hunting", t.star_hunting)] if on)
            print(f"  {t.abbreviation}  {t.direction.value:<11} {value / 1e6:+7.1f}  {flags}")
        print()


if __name__ == "__main__":
    main()
