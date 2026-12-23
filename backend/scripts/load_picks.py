"""Load who owns every draft pick for the next seven drafts.

Run from the backend folder:  uv run python -m scripts.load_picks
Add --refresh to re-download the source file.
Run load_teams first: every pick points at two teams.

Pick data courtesy of cap-lab by lblommesteyn
(https://github.com/lblommesteyn/cap-lab), compiled from SalarySwish.
Downloaded at run time into data/raw (git-ignored); not redistributed here.

Some picks depend on several teams: "the least favorable of BOS, MIL and POR".
The source describes those in sentences, so RANKED_GROUPS below is our own reading
of them. Only groups with complete, simple terms are listed. Protections, swaps
that depend on other swaps, and notes that disagree stay as conditional picks.
"""

import json
import sys
import urllib.request
from dataclasses import dataclass

from sqlalchemy import select

from app.config import REPO_ROOT
from app.db import SessionLocal
from app.models import DraftPick, PickTerms, Team, TradeAsset

SOURCE_URL = "https://raw.githubusercontent.com/lblommesteyn/cap-lab/main/sources/picks.json"
CACHE_FILE = REPO_ROOT / "data" / "raw" / "draft_picks.json"

TERMS = {
    "own": PickTerms.CLEAN,  # never traded
    "owned": PickTerms.CLEAN,  # traded, no conditions
    "prot": PickTerms.PROTECTED,
    "swap": PickTerms.SWAP,
    "cond": PickTerms.CONDITIONAL,
}


@dataclass
class RankedGroup:
    """Teams whose picks are shared out by where they land, best pick first."""

    draft_year: int
    round: int
    teams: tuple[str, ...]  # whose picks go in
    owners: tuple[str, ...]  # who gets the best one, the second best, ...


RANKED_GROUPS = [
    RankedGroup(2027, 1, ("BKN", "HOU"), ("HOU", "BKN")),
    RankedGroup(2027, 1, ("CLE", "MIN", "UTA"), ("MEM", "UTA", "PHX")),
    RankedGroup(2028, 1, ("DAL", "OKC"), ("OKC", "DAL")),
    RankedGroup(2029, 1, ("BOS", "MIL", "POR"), ("POR", "WAS", "POR")),
    RankedGroup(2029, 1, ("DAL", "HOU", "PHX"), ("HOU", "HOU", "NOP")),
    RankedGroup(2030, 1, ("LAL", "UTA"), ("UTA", "LAL")),
    RankedGroup(2031, 1, ("SAC", "SAS"), ("SAS", "SAC")),
    RankedGroup(2028, 2, ("GSW", "MIL", "OKC"), ("BOS", "PHI", "PHI")),
    RankedGroup(2029, 2, ("ATL", "MIA"), ("CHA", "OKC")),
    RankedGroup(2030, 2, ("DEN", "HOU", "MIA"), ("MEM", "OKC", "OKC")),
    RankedGroup(2030, 2, ("NOP", "ORL"), ("ORL", "NOP")),
    RankedGroup(2031, 2, ("BOS", "CLE"), ("UTA", "BOS")),
    RankedGroup(2031, 2, ("NOP", "ORL"), ("ORL", "OKC")),
]


def fetch_picks(refresh: bool = False) -> list[dict]:
    if refresh or not CACHE_FILE.exists():
        urllib.request.urlretrieve(SOURCE_URL, CACHE_FILE)
        print(f"Downloaded {CACHE_FILE.name}")
    return json.loads(CACHE_FILE.read_text(encoding="utf-8"))["picks"]


def build_pick(entry: dict, team_ids: dict[str, int]) -> DraftPick:
    """One source entry -> a DraftPick.

    entry looks like:
        {"y": 2027, "r": 1, "orig": "DAL", "holder": "CHA", "kind": "prot", "notes": ["Protected Details: Top 2"]}
    """
    notes = " ".join(entry.get("notes", []))
    terms = TERMS[entry["kind"]]
    if terms is PickTerms.CLEAN and notes:
        # "Clean" but with small print, like "ESPN: top-16 protected": don't trust it.
        terms = PickTerms.CONDITIONAL
    return DraftPick(
        draft_year=entry["y"],
        round=entry["r"],
        original_team_id=team_ids[entry["orig"]],
        owner_team_id=team_ids[entry["holder"]],
        terms=terms,
        note=notes or None,
    )


def still_matches(group: RankedGroup, entries: list[dict]) -> bool:
    """Does the source still agree with our reading? False once one of these picks is traded again."""
    rows = [e for e in entries if (e["y"], e["r"]) == (group.draft_year, group.round) and e["orig"] in group.teams]
    return len(rows) == len(group.teams) and all(e["kind"] != "own" and e["holder"] in group.owners for e in rows)


def build_ranked_picks(group: RankedGroup, team_ids: dict[str, int]) -> list[DraftPick]:
    """One pick per place in the group, so three teams' picks become best, second and worst."""
    return [
        DraftPick(
            draft_year=group.draft_year,
            round=group.round,
            pool_team_ids=[team_ids[t] for t in group.teams],
            pool_rank=rank,
            owner_team_id=team_ids[owner],
            terms=PickTerms.CLEAN,  # which slot it is isn't known yet, but who gets it is
        )
        for rank, owner in enumerate(group.owners, start=1)
    ]


def build_all(entries: list[dict], team_ids: dict[str, int]) -> list[DraftPick]:
    picks = []
    ranked_slots = set()
    for group in RANKED_GROUPS:
        if not still_matches(group, entries):
            print(f"Skipped {group.draft_year} round {group.round} {'/'.join(group.teams)}: the source changed")
            continue
        picks += build_ranked_picks(group, team_ids)
        ranked_slots |= {(group.draft_year, group.round, team) for team in group.teams}
    picks += [build_pick(e, team_ids) for e in entries if (e["y"], e["r"], e["orig"]) not in ranked_slots]
    return picks


def same_pick_key(p: DraftPick) -> tuple:
    """What makes a pick the same pick, whoever owns it now."""
    return (p.draft_year, p.round, p.original_team_id, tuple(p.pool_team_ids or ()), p.pool_rank)


def update_picks(old: list[DraftPick], new: list[DraftPick]) -> tuple[list[DraftPick], list[DraftPick]]:
    """Update the old picks to match the new ones. Returns (picks to add, picks to delete).

    Trades in a save point at pick_id. So a pick we already have keeps its row and
    its id, and only its owner and conditions change.
    """
    existing = {same_pick_key(p): p for p in old}
    to_add = []
    for pick in new:
        match = existing.pop(same_pick_key(pick), None)
        if match is None:
            to_add.append(pick)
            continue
        match.owner_team_id = pick.owner_team_id
        match.terms = pick.terms
        match.note = pick.note
    return to_add, list(existing.values())


def main() -> None:
    entries = fetch_picks(refresh="--refresh" in sys.argv)
    with SessionLocal() as session:
        team_ids = {t.abbreviation: t.nba_team_id for t in session.scalars(select(Team))}
        picks = build_all(entries, team_ids)
        to_add, to_delete = update_picks(list(session.scalars(select(DraftPick))), picks)
        in_saves = set(session.scalars(select(TradeAsset.pick_id).where(TradeAsset.pick_id.is_not(None))))
        stuck = [p.pick_id for p in to_delete if p.pick_id in in_saves]
        if stuck:
            sys.exit(f"Nothing changed: picks {stuck} are gone from the source, but trades in saves use them.")
        # All in one transaction, like load_contracts.
        for pick in to_delete:
            session.delete(pick)
        session.add_all(to_add)
        session.commit()
        clean = sum(p.terms is PickTerms.CLEAN for p in picks)
        print(f"Picks loaded: {len(picks)} | new: {len(to_add)} | removed: {len(to_delete)}")
        print(f"Free to trade: {clean} | with conditions: {len(picks) - clean}")


if __name__ == "__main__":
    main()
