"""Print each player's surplus value (on-court value minus salary), in $M.

Run from the backend folder:  uv run python -m scripts.show_value
Optionally name players:      uv run python -m scripts.show_value "Cooper Flagg" "Ben Simmons"
Named players get a season-by-season breakdown.
"""

import sys
from collections import defaultdict
from datetime import date

from sqlalchemy import select

from app.db import SessionLocal
from app.models import Contract, Injury, Player, PlayerSeasonStats
from app.player_data import season_line
from app.valuation.aging import age_in_season, project_skill
from app.valuation.availability import availability_by_season
from app.valuation.draft_signal import starting_guess, starting_role
from app.valuation.skill import CURRENT_SEASON, minutes_share, skill_rating
from app.valuation.value import surplus_by_season

SEASONS = 6  # contracts in the data run through 2031-32
DEFAULT_AGE = 27  # for the rare player with no birth date


def millions(dollars: float) -> str:
    return f"{dollars / 1_000_000:+7.1f}"


def main() -> None:
    today = date.today()

    with SessionLocal() as session:
        players = {p.nba_player_id: p for p in session.scalars(select(Player))}
        lines = defaultdict(list)
        for s in session.scalars(select(PlayerSeasonStats)):
            lines[s.nba_player_id].append(season_line(s))
        salaries = defaultdict(dict)
        for c in session.scalars(select(Contract)):
            salaries[c.nba_player_id][c.season] = c.salary
        injury_return = {
            i.nba_player_id: i.expected_return_date
            for i in session.scalars(select(Injury).where(Injury.actual_return_date.is_(None)))
        }

    values: dict[str, dict[int, float]] = {}
    for pid, player in players.items():
        if pid not in salaries:
            continue  # no contract in our data: nothing to trade
        age = age_in_season(player.birth_date, CURRENT_SEASON) if player.birth_date else DEFAULT_AGE
        skills = project_skill(
            skill_rating(lines[pid], *starting_guess(player.draft_year, player.draft_pick), age), age, SEASONS
        )
        available = availability_by_season(injury_return.get(pid), today, SEASONS)
        values[player.name] = surplus_by_season(
            skills, available, salaries[pid], today, minutes_share(lines[pid], *starting_role(player.draft_year, player.draft_pick))
        )

    ranked = sorted(values.items(), key=lambda kv: sum(kv[1].values()), reverse=True)
    print("Total surplus, all contract seasons ($M)")
    print("Top 10:")
    for name, by_season in ranked[:10]:
        print(f"  {name:<28} {millions(sum(by_season.values()))}")
    print("Bottom 5:")
    for name, by_season in ranked[-5:]:
        print(f"  {name:<28} {millions(sum(by_season.values()))}")

    if sys.argv[1:]:
        header = "  ".join(f"{s}-{(s + 1) % 100:02}" for s in range(CURRENT_SEASON, CURRENT_SEASON + SEASONS))
        print(f"\nBy season ($M){'':<15}  total   {header}")
    for name in sys.argv[1:]:
        if name not in values:
            print(f"{name}: not found, or no contract")
            continue
        by_season = values[name]
        cells = "  ".join(
            f"{millions(by_season[s])}" if s in by_season else "      -"
            for s in range(CURRENT_SEASON, CURRENT_SEASON + SEASONS)
        )
        print(f"{name:<28} {millions(sum(by_season.values()))}   {cells}")


if __name__ == "__main__":
    main()
