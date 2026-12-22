"""What does a young player's draft spot say about how good he is?

A rookie has only played a few weeks, so his stats are mostly luck. Teams watched
him for years before they picked him, and that still tells us something.

So a drafted player's first two seasons start from what his draft spot suggests
instead of the same below-average guess for everyone. Real games then take over:
after DRAFT_PRIOR_MINUTES minutes, his stats count as much as his draft spot.

Checked on 150 first- and second-year players: starting from the draft spot
predicted their next season better (typical miss 0.0317, down from 0.0330). Most of the
gain came from the top seven picks. From year three on it added nothing.
"""

import math

from app.valuation.skill import CURRENT_SEASON, PRIOR_MINUTES, PRIOR_PIE

DRAFT_SEASONS = 2  # his first two seasons
DRAFT_PRIOR_MINUTES = 500  # how strongly to pull toward the draft spot's guess
TOP_PICK_BONUS = 0.09  # how far above PRIOR_PIE the #1 pick starts
SPOTS_TO_FADE = 6  # the bonus shrinks at the same speed as a pick's price (picks.slot_value)


def starting_guess(draft_year: int | None, draft_pick: int | None) -> tuple[float, float]:
    """(skill, minutes): the prior skill_rating() should use for this player.

    draft_pick counts through both rounds: 1 to 60. None = undrafted.

    Examples, drafted in 2026:
        #1 -> 0.170, #5 -> 0.126, #10 -> 0.100, #20 -> 0.084, #45 -> 0.080
    """
    if draft_year is None or draft_pick is None or CURRENT_SEASON - draft_year >= DRAFT_SEASONS:
        return PRIOR_PIE, PRIOR_MINUTES
    bonus = TOP_PICK_BONUS * math.exp(-(draft_pick - 1) / SPOTS_TO_FADE)
    return PRIOR_PIE + bonus, DRAFT_PRIOR_MINUTES
