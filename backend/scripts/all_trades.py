"""Shop every player on all 30 teams through the Trade Finder, and save every trade to one text file.

Run from the backend folder:  uv run python -m scripts.all_trades
Get up to 3 players back:     uv run python -m scripts.all_trades 3     (2 if you leave it out)

The trades go in all-trades.txt in the project folder, written the same way as the
site's copy button. It uses the real rosters, changes nothing and never calls the AI.
"""

import sys
import time
from concurrent.futures import ProcessPoolExecutor
from datetime import date
from pathlib import Path

from app.db import SessionLocal
from app.saves import load_league, load_league_picks
from app.valuation.finder import TradeIdea, pick_packages, shop_player
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.roster_fit import set_roster_fit
from app.valuation.skill import CURRENT_SEASON

OUTPUT = Path(__file__).resolve().parents[2] / "all-trades.txt"
WORKERS = 4  # teams searched at the same time, each in its own process

type Shopped = tuple[PlayerInputs, list[TradeIdea]]  # a player and every trade found for him


def shop_team(team_id: int, max_players: int, today: date) -> tuple[str, list[Shopped]]:
    """The team's abbreviation, and the fairest trade with each other team for every player it has."""
    with SessionLocal() as session:
        players, teams = load_league(session, today)
        set_roster_fit(players, teams)
        picks = list(load_league_picks(session, players, teams).values())

    me = teams[team_id]
    rosters: dict[int, list[PlayerInputs]] = {tid: [] for tid in teams}
    for player in players.values():
        if player.nba_team_id is not None:
            rosters[player.nba_team_id].append(player)
    picks_of: dict[int, list[PickInputs]] = {tid: [p for p in picks if p.owner_team_id == tid] for tid in teams}

    others = [(team, rosters[tid]) for tid, team in teams.items() if tid != team_id]
    # The picks each side could add are the same for every player on the team, so work them out once.
    packages = {
        team.abbreviation: (
            pick_packages(me, team, picks_of[team_id], picks, picks_of[tid], conditions=True),
            pick_packages(team, me, picks_of[tid], picks, picks_of[team_id], conditions=True),
        )
        for tid, team in teams.items()
        if tid != team_id
    }
    # No contract in our data means he's worth $0 to everyone, so there is nothing to shop.
    mine = sorted((p for p in rosters[team_id] if p.salaries), key=lambda p: p.salaries.get(CURRENT_SEASON, 0), reverse=True)
    return me.abbreviation, [(p, shop_player(me, [p], others, max_players, today, packages)) for p in mine]


def money(dollars: float) -> str:
    return f"{'-' if dollars < 0 else '+'}${abs(dollars) / 1_000_000:.1f}M"


def assets(players: list[PlayerInputs], picks: list[PickInputs]) -> str:
    names = [f"{p.name} (${p.salaries.get(CURRENT_SEASON, 0) / 1_000_000:.1f}M)" for p in players]
    return ", ".join(names + [p.name for p in picks]) or "-"


def trade_text(idea: TradeIdea, me: str) -> str:
    """The same lines as the site's copy button (tradeText in frontend/src/format.ts)."""
    return "\n".join(
        [
            f"{me} sends: {assets(idea.you_send, idea.you_send_picks)}",
            f"{idea.other_team} sends: {assets(idea.you_get, idea.you_get_picks)}",
            f"Value to {me}: {money(idea.your_net)}",
            f"Value to {idea.other_team}: {money(idea.their_net)}",
        ]
    )


def main() -> None:
    max_players = int(sys.argv[1]) if len(sys.argv) > 1 else 2
    started, today = time.time(), date.today()
    with SessionLocal() as session:
        _, teams = load_league(session, today)
    team_ids = sorted(teams, key=lambda tid: teams[tid].abbreviation)

    sections, good, number, shopped = [], [], 0, 0
    with ProcessPoolExecutor(WORKERS) as pool:
        results = pool.map(shop_team, team_ids, [max_players] * len(team_ids), [today] * len(team_ids))
        for me, found in results:
            print(f"{me}: {sum(len(ideas) for _, ideas in found)} trades", flush=True)
            for player, ideas in found:
                shopped += 1
                lines = [f"=== {me}: {player.name} ({len(ideas)} {'trade' if len(ideas) == 1 else 'trades'}) ==="]
                for idea in ideas:
                    number += 1
                    text = f"{number}. {trade_text(idea, me)}"
                    lines.append(text)
                    if idea.good_for_you:
                        good.append(text)
                sections.append("\n\n".join(lines))

    top = (
        f"Every player through the Trade Finder, {today}, up to {max_players} players back.\n"
        f"{shopped} players, {number} trades. The other team says yes to all of them; "
        f"{len(good)} are good for the team trading him away too, and those are listed first."
    )
    both = "\n\n".join(["=== Good for both teams ===", *good])
    OUTPUT.write_text("\n\n\n".join([top, both, *sections]) + "\n", encoding="utf-8")
    print(f"\n{top}\nSaved to {OUTPUT} in {time.time() - started:.0f} seconds.")


if __name__ == "__main__":  # needed: each worker process imports this file again
    main()
