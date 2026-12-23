"""Try a trade between two teams and see each team's verdict.

Run from the backend folder:
    uv run python -m scripts.try_trade TEAM_A "players A sends" TEAM_B "players B sends"

Separate several players with commas; use "" to send nothing. Examples:
    uv run python -m scripts.try_trade GSW "Stephen Curry" UTA ""
    uv run python -m scripts.try_trade GSW "Stephen Curry" WAS "Anthony Davis"
    uv run python -m scripts.try_trade DAL "Kyrie Irving, P.J. Washington" CHA "Kon Knueppel"
"""

import sys
from datetime import date

from app.db import SessionLocal
from app.player_data import load_players, load_teams
from app.valuation.roster_fit import set_roster_fit
from app.valuation.salary_rules import trade_problems
from app.valuation.trade import ACCEPT_MARGIN, TeamVerdict, judge_trade
from scripts.name_matching import normalize_name


def millions(dollars: float) -> str:
    return f"{dollars / 1_000_000:+.1f}M"


def print_verdict(v: TeamVerdict) -> None:
    print(f"{v.team}: {'ACCEPTS' if v.accepts else 'DECLINES'}  (net {millions(v.net)}, needs {millions(ACCEPT_MARGIN)})")
    for label, side in [("gets ", v.gets), ("gives", v.gives)]:
        if not side:
            print(f"  {label}  (nothing)")
        for pv in side:
            print(f"  {label}  {pv.name:<26} {millions(pv.value):>9}")


def main() -> None:
    if len(sys.argv) != 5:
        print(__doc__)
        sys.exit(1)
    abbr_a, names_a, abbr_b, names_b = sys.argv[1:]

    today = date.today()
    with SessionLocal() as session:
        players = load_players(session, today)
        teams_by_id = load_teams(session)
        set_roster_fit(players, teams_by_id)
        teams = {t.abbreviation: (tid, t) for tid, t in teams_by_id.items()}

    def roster_pick(abbr: str, names: str):
        """Look up a team and the named players on its roster; exit with a message on any typo."""
        if abbr.upper() not in teams:
            sys.exit(f"Unknown team: {abbr}")
        team_id, team = teams[abbr.upper()]
        roster = {normalize_name(p.name): p for p in players.values() if p.nba_team_id == team_id}
        picked = []
        for name in filter(None, (n.strip() for n in names.split(","))):
            p = roster.get(normalize_name(name))
            if p is None:
                sys.exit(f"{name} is not on {team.abbreviation}'s roster")
            picked.append(p)
        return team, picked

    team_a, a_sends = roster_pick(abbr_a, names_a)
    team_b, b_sends = roster_pick(abbr_b, names_b)

    print(f"{team_a.abbreviation} ({team_a.direction.value}) <-> {team_b.abbreviation} ({team_b.direction.value})\n")
    for problem in trade_problems(team_a, a_sends, team_b, b_sends):
        print(f"NOT ALLOWED: {problem}\n")
    verdict_a, verdict_b = judge_trade(team_a, a_sends, team_b, b_sends, today)
    print_verdict(verdict_a)
    print()
    print_verdict(verdict_b)


if __name__ == "__main__":
    main()
