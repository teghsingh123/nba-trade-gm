"""The daily update must refuse bad downloads instead of loading them."""

import pytest

from scripts import update_live
from scripts.update_all import find_problems, moves
from scripts.update_live import with_retries


def downloads(**changes) -> dict:
    good = {
        "rosters": [{"TeamID": team} for team in range(30) for _ in range(15)],
        "contracts": {"teams": {str(team): [{}] * 14 for team in range(30)}},
        "stats": [{}] * 450,
        "standings": [{}] * 30,
        "picks": [{}] * 420,
    }
    return good | changes


def test_good_downloads_have_no_problems():
    assert find_problems(**downloads()) == []


@pytest.mark.parametrize(
    "changes",
    [
        {"rosters": []},
        {"rosters": [{"TeamID": team} for team in range(29) for _ in range(15)]},  # a team is missing
        {"contracts": {"teams": {}}},
        {"stats": []},
        {"standings": [{}] * 29},
        {"picks": []},
    ],
)
def test_missing_data_is_a_problem(changes):
    assert len(find_problems(**downloads(**changes))) == 1


def test_moves_lists_only_players_who_changed_teams():
    before = {"A": "GSW", "B": "CHA", "C": "MEM"}
    after = {"A": "CHI", "B": "CHA", "C": "free agent", "New Guy": "LAL"}
    assert moves(before, after) == ["A: GSW -> CHI", "C: MEM -> free agent"]


def test_a_download_that_times_out_is_tried_again(monkeypatch):
    monkeypatch.setattr(update_live, "SECONDS_BETWEEN_TRIES", 0)
    results = iter([TimeoutError(), "rosters"])

    def download():
        result = next(results)
        if isinstance(result, Exception):
            raise result
        return result

    assert with_retries(download) == "rosters"


def test_a_download_that_never_works_still_fails(monkeypatch):
    monkeypatch.setattr(update_live, "SECONDS_BETWEEN_TRIES", 0)

    def download():
        raise TimeoutError

    with pytest.raises(TimeoutError):
        with_retries(download)
