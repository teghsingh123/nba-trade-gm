"""What does a young player's draft spot say about how good he is?

A rookie has only played a few weeks, so his stats are mostly luck. Teams watched
him for years before they picked him, and that still tells us something.

So a drafted player's first two seasons start from what his draft spot suggests
instead of the same below-average guess for everyone. Real games then take over:
after DRAFT_PRIOR_MINUTES minutes, his stats count as much as his draft spot.

Checked on 150 first- and second-year players: starting from the draft spot
predicted their next season better (typical miss 0.0317, down from 0.0330). Most of the
gain came from the top seven picks. From year three on it added nothing.

His minutes work the same way. Everyone else starts from a bench player's 12 a night,
which guessed 86 rookies' next season 2.8 minutes too low, and top-10 picks 4.8 too
low. Starting from the draft spot cut the typical miss from 6.5 minutes to 6.0.
"""

import math

from app.valuation.skill import CURRENT_SEASON, PRIOR_GAMES, PRIOR_MINUTES, PRIOR_MPG, PRIOR_PIE

DRAFT_SEASONS = 2  # his first two seasons
DRAFT_PRIOR_MINUTES = 500  # how strongly to pull toward the draft spot's guess
TOP_PICK_BONUS = 0.09  # how far above PRIOR_PIE the #1 pick starts
SPOTS_TO_FADE = 6  # how fast the bonus shrinks: it's down to about a third at #7

DRAFT_PRIOR_GAMES = 20  # how strongly to pull his minutes toward the draft spot's guess
TOP_PICK_EXTRA_MPG = 17  # the #1 pick starts from 12 + 17 = 29 minutes a game
MPG_SPOTS_TO_FADE = 12  # playing time fades more slowly than skill: late firsts play too


def uses_draft_spot(draft_year: int | None, draft_pick: int | None) -> bool:
    """Is he a drafted player in his first two seasons?"""
    return draft_year is not None and draft_pick is not None and CURRENT_SEASON - draft_year < DRAFT_SEASONS


def starting_guess(draft_year: int | None, draft_pick: int | None) -> tuple[float, float]:
    """(skill, minutes): the prior skill_rating() should use for this player.

    draft_pick counts through both rounds: 1 to 60. None = undrafted.

    Examples, drafted in 2026:
        #1 -> 0.170, #5 -> 0.126, #10 -> 0.100, #20 -> 0.084, #45 -> 0.080
    """
    if not uses_draft_spot(draft_year, draft_pick):
        return PRIOR_PIE, PRIOR_MINUTES
    bonus = TOP_PICK_BONUS * math.exp(-(draft_pick - 1) / SPOTS_TO_FADE)
    return PRIOR_PIE + bonus, DRAFT_PRIOR_MINUTES


def starting_role(draft_year: int | None, draft_pick: int | None) -> tuple[float, float]:
    """(minutes a game, games): the prior minutes_share() should use for this player.

    Examples, drafted in 2026:
        #1 -> 29, #6 -> 23, #15 -> 17, #30 -> 14, #60 -> 12
    """
    if not uses_draft_spot(draft_year, draft_pick):
        return PRIOR_MPG, PRIOR_GAMES
    extra = TOP_PICK_EXTRA_MPG * math.exp(-(draft_pick - 1) / MPG_SPOTS_TO_FADE)
    return PRIOR_MPG + extra, DRAFT_PRIOR_GAMES
