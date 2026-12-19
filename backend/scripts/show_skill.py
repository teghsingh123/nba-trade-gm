"""Print skill ratings so you can eyeball whether they make sense.

Run from the backend folder:  uv run python -m scripts.show_skill
Optionally name players:      uv run python -m scripts.show_skill "Felix Okpara" "Stephen Curry"
"""

import sys
from collections import defaultdict

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Player, PlayerSeasonStats
from app.valuation.skill import SeasonLine, skill_rating


def main() -> None:
    with SessionLocal() as session:
        players = session.scalars(select(Player)).all()
        lines_by_player: dict[int, list[SeasonLine]] = defaultdict(list)
        for s in session.scalars(select(PlayerSeasonStats)):
            lines_by_player[s.nba_player_id].append(
                SeasonLine(s.season, s.games_played, s.minutes_per_game, s.pie)
            )

    ratings = {p.name: skill_rating(lines_by_player[p.nba_player_id]) for p in players}
    ranked = sorted(ratings.items(), key=lambda kv: kv[1], reverse=True)

    print("Top 15:")
    for rank, (name, rating) in enumerate(ranked[:15], start=1):
        print(f"{rank:>3}. {name:<28} {rating:.3f}")

    for name in sys.argv[1:]:
        print(f"{name}: {ratings[name]:.3f}" if name in ratings else f"{name}: not found")


if __name__ == "__main__":
    main()
