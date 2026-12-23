"""Work out every team's direction and save it in the teams table.

Run from the backend folder:  uv run python -m scripts.load_directions
Run it last: it uses the players, stats, contracts, injuries, standings and picks.
Run it again whenever any of those change.
"""

from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models import DraftPick, Team
from app.player_data import load_players
from app.valuation.direction import core_age, expected_win_rate, roster_value, team_direction
from app.valuation.picks import NEXT_DRAFT


def main() -> None:
    with SessionLocal() as session:
        teams = session.scalars(select(Team)).all()
        players = load_players(session, date.today()).values()
        rosters = {t.nba_team_id: [p for p in players if p.nba_team_id == t.nba_team_id] for t in teams}
        values = {team_id: roster_value(roster) for team_id, roster in rosters.items()}
        keeps_own_first = set(
            session.scalars(
                select(DraftPick.original_team_id).where(
                    DraftPick.draft_year == NEXT_DRAFT,
                    DraftPick.round == 1,
                    DraftPick.owner_team_id == DraftPick.original_team_id,
                )
            )
        )

        rows = []
        for team in teams:
            tid = team.nba_team_id
            rate = expected_win_rate(team.wins, team.losses, values[tid], list(values.values()))
            age = core_age(rosters[tid])
            new = team_direction(rate, age, tid in keeps_own_first)
            changed = "" if new is team.direction else f"  (was {team.direction.value})"
            rows.append((rate, f"{team.abbreviation}  {team.wins:>2}-{team.losses:<2}  {rate:.2f}  {age:.1f}  {new.value}{changed}"))
            team.direction = new
        session.commit()

    print("team record  rate  age   direction")
    for _, row in sorted(rows, reverse=True):
        print(row)


if __name__ == "__main__":
    main()
