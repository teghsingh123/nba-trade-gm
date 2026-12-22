"""Tests for turning ESPN's injury list into our injuries (scripts/load_injuries.py)."""

from datetime import date

import pytest

from app.models import InjuryStatus
from app.valuation.injury_severity import Severity, severity_of
from scripts.load_injuries import build_injury, describe, read_corrections, read_entries, worth_checking


def entry(part, detail=None, back="2027-01-15", status="Out"):
    return {"status": status, "details": {"type": part, "detail": detail, "returnDate": back}}


@pytest.mark.parametrize(
    ("part", "detail", "expected"),
    [
        ("Ankle", "Sprain", "Ankle sprain"),
        ("Pectoral", "Ruptured", "Ruptured pectoral"),
        ("Knee", None, "Knee"),
        ("Knee", "Not Specified", "Knee"),
        (None, None, "Undisclosed"),
    ],
)
def test_describe(part, detail, expected):
    assert describe({"type": part, "detail": detail}) == expected


def test_builds_an_injury_from_espn():
    injury = build_injury(1, entry("Ankle", "Sprain", status="Day-To-Day"), None)
    assert (injury.injury_type, injury.status) == ("Ankle sprain", InjuryStatus.DAY_TO_DAY)
    assert injury.expected_return_date == date(2027, 1, 15)


@pytest.mark.parametrize("reason", ["Rest", "Personal"])
def test_resting_is_not_an_injury(reason):
    assert build_injury(1, entry(reason), None) is None


def test_back_after_the_season_means_out_for_the_season():
    assert build_injury(1, entry("Pectoral", "Ruptured", "2027-10-01"), None).status is InjuryStatus.OUT_FOR_SEASON


def test_a_correction_replaces_the_description_but_keeps_espns_date():
    fix = {"injury_type": "Torn ACL", "no_return": ""}
    injury = build_injury(1, entry("Knee", "Surgery"), fix)
    assert (injury.injury_type, injury.expected_return_date) == ("Torn ACL", date(2027, 1, 15))


def test_a_correction_can_drop_a_made_up_return_date():
    fix = {"injury_type": "Stepped away from basketball (health)", "no_return": "yes"}
    assert build_injury(1, entry("Illness"), fix).expected_return_date is None


def test_worth_checking():
    today = date(2026, 12, 21)
    assert worth_checking(entry("Knee", "Surgery"), today)
    assert worth_checking(entry("Foot", None, "2027-03-02"), today)
    assert not worth_checking(entry("Ankle", "Sprain", "2026-12-28"), today)


def test_an_empty_list_is_an_error_not_a_healthy_league():
    with pytest.raises(ValueError):
        read_entries('{"injuries": []}')


def test_corrections_file():
    fixes = read_corrections()
    assert severity_of(fixes["donte divincenzo"]["injury_type"]) is Severity.SEVERE
    assert fixes["kristaps porzingis"]["no_return"] == "yes"
