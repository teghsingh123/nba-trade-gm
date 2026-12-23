"""Tests for reading contracts (scripts/load_contracts.py)."""

from scripts.load_contracts import dead_money


def test_waived_players_still_count_against_the_cap():
    entries = [
        {"player": "On the team", "years": [30_000_000.0, 0.0]},
        {"player": "Waived", "years": [17_000_000.0, 5_000_000.0], "waived": True},
        {"player": "Waived too", "years": [500_000.0, 0.0], "waived": True},
    ]
    assert dead_money(entries) == 17_500_000
