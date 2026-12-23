"""Print skill ratings and age projections so you can eyeball whether they make sense.

Run from the backend folder:  uv run python -m scripts.show_skill
Optionally name players:      uv run python -m scripts.show_skill "Cooper Flagg" "Stephen Curry"
Named players also get a projection for the next few seasons, and, if
injured, how much of each season they're available.
"""

import sys
from collections import defaultdict
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Injury, Player, PlayerSeasonStats
from app.player_data import season_line
from app.valuation.aging import age_in_season, project_skill
from app.valuation.availability import availability_by_season
from app.valuation.draft_signal import starting_guess
from app.valuation.skill import CURRENT_SEASON, SeasonLine, skill_rating

PROJECTION_SEASONS = 5


def main() -> None:
    with SessionLocal() as session:
        players = {p.name: p for p in session.scalars(select(Player))}
        lines_by_player: dict[int, list[SeasonLine]] = defaultdict(list)
        for s in session.scalars(select(PlayerSeasonStats)):
            lines_by_player[s.nba_player_id].append(
                season_line(s)
            )
        # Current injuries only (no actual return yet).
        injuries = {
            i.nba_player_id: i
            for i in session.scalars(select(Injury).where(Injury.actual_return_date.is_(None)))
        }

    ratings = {
        name: skill_rating(
            lines_by_player[p.nba_player_id],
            *starting_guess(p.draft_year, p.draft_pick),
            age_in_season(p.birth_date, CURRENT_SEASON) if p.birth_date else None,
        )
        for name, p in players.items()
    }
    ranked = sorted(ratings.items(), key=lambda kv: kv[1], reverse=True)

    print("Top 15:")
    for rank, (name, rating) in enumerate(ranked[:15], start=1):
        print(f"{rank:>3}. {name:<28} {rating:.3f}")

    if sys.argv[1:]:
        seasons = range(CURRENT_SEASON, CURRENT_SEASON + PROJECTION_SEASONS)
        print(f"\n{'':<28} age  " + "  ".join(f"{s}-{(s + 1) % 100:02}" for s in seasons))
    for name in sys.argv[1:]:
        player = players.get(name)
        if player is None:
            print(f"{name}: not found")
            continue
        if player.birth_date is None:
            print(f"{name:<28} no birth date: skill now {ratings[name]:.3f}")
            continue
        age = age_in_season(player.birth_date, CURRENT_SEASON)
        projection = project_skill(ratings[name], age, PROJECTION_SEASONS)
        print(f"{name:<28} {age:>3}  " + "  ".join(f"  {v:.3f}" for v in projection))

        injury = injuries.get(player.nba_player_id)
        if injury is not None:
            available = availability_by_season(
                injury.expected_return_date, date.today(), PROJECTION_SEASONS
            )
            label = f"  {injury.injury_type}, back {injury.expected_return_date}"
            print(f"{label:<33}" + "  ".join(f"  {v:.2f} " for v in available))


if __name__ == "__main__":
    main()
