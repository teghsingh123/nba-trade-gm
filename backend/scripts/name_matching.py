"""Match player names from outside sources to players in the database.

Different sources spell names differently ("Nikola Jokić" vs "Nikola Jokic",
"Derrick Jones Jr." vs "Derrick Jones"), so names are normalized before matching.
"""

import re
import unicodedata

from sqlalchemy import select

from app.models import Player


def normalize_name(name: str) -> str:
    """'Nikola Jokić' -> 'nikola jokic', 'Derrick Jones Jr.' -> 'derrick jones'."""
    name = unicodedata.normalize("NFKD", name).encode("ascii", "ignore").decode().lower()
    name = re.sub(r"[.'\-]", "", name)
    name = re.sub(r"\b(jr|sr|ii|iii|iv)\b", "", name)
    return " ".join(name.split())


def player_ids_by_name(session) -> dict[str, int]:
    """{normalized name: nba_player_id} for every player in the database."""
    rows = session.execute(select(Player.nba_player_id, Player.name))
    return {normalize_name(name): pid for pid, name in rows}
