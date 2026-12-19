"""Print skill ratings and age projections so you can eyeball whether they make sense.

Run from the backend folder:  uv run python -m scripts.show_skill
Optionally name players:      uv run python -m scripts.show_skill "Cooper Flagg" "Stephen Curry"
Named players also get a projection for the next few seasons.
"""

import sys
from collections import defaultdict

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Player, PlayerSeasonStats
from app.valuation.aging import age_in_season, project_skill
from app.valuation.skill import CURRENT_SEASON, SeasonLine, skill_rating

PROJECTION_SEASONS = 5


def main() -> None:
    with SessionLocal() as session:
        players = {p.name: p for p in session.scalars(select(Player))}
        lines_by_player: dict[int, list[SeasonLine]] = defaultdict(list)
        for s in session.scalars(select(PlayerSeasonStats)):
            lines_by_player[s.nba_player_id].append(
                SeasonLine(s.season, s.games_played, s.minutes_per_game, s.pie)
            )

    ratings = {name: skill_rating(lines_by_player[p.nba_player_id]) for name, p in players.items()}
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


if __name__ == "__main__":
    main()
