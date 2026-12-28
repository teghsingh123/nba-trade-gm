"""Tests for reading the NBA's roster rows (scripts/load_players.py)."""

from datetime import date

import pytest

from scripts.load_players import months_later, parse_joined_on, read_new_deals, trade_dates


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


@pytest.mark.parametrize(
    ("text", "banned_until", "alone_until"),
    [
        ("Signed on 07/06/26", date(2026, 12, 15), None),  # three months is sooner than December 15
        ("Signed on 11/25/26", date(2027, 2, 25), None),
        ("Signed on 02/01/26", date(2026, 5, 1), None),
        ("Awarded on Waivers on 12/01/26", date(2026, 12, 31), None),
        ("Traded from PHX on 12/03/26", None, date(2027, 2, 3)),
        ("Traded from LAC on 12/16/26", None, date(2027, 2, 10)),  # just in time for the deadline
        ("#5 Pick in 2024 Draft", None, None),
        (None, None, None),
    ],
)
def test_trade_dates(text, banned_until, alone_until):
    assert trade_dates(text) == (banned_until, alone_until)


def test_months_later_stops_at_the_end_of_a_short_month():
    assert months_later(date(2026, 11, 30), 3) == date(2027, 2, 28)
    assert months_later(date(2026, 9, 15), 3) == date(2026, 12, 15)


def test_new_deals_file():
    deals = read_new_deals()
    assert deals["Coby White"] == ("re-signed", date(2027, 1, 15))
    assert deals["Kawhi Leonard"] == ("extended", None)  # he can be traded now
    assert {deal for deal, _ in deals.values()} == {"re-signed", "extended"}
