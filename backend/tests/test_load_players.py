"""Tests for reading the NBA's roster rows (scripts/load_players.py)."""

from datetime import date

import pytest

from scripts.load_players import parse_joined_on


@pytest.mark.parametrize(
    ("text", "expected"),
    [
        ("Traded from DEN on 08/20/26", date(2026, 8, 20)),
        ("Signed on 07/06/26", date(2026, 7, 6)),
        ("Awarded on Waivers on 11/02/26", date(2026, 11, 2)),
        ("#5 Pick in 2024 Draft", None),
        ("Draft Rights Traded from ATL on 06/25/26", None),
        (None, None),
    ],
)
def test_parse_joined_on(text, expected):
    assert parse_joined_on(text) == expected
