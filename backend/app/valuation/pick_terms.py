"""Conditions a team can put on a draft pick when it trades it.

    protected:  "top-5 protected" = the sender keeps the pick if it lands 1st to 5th.
                To keep it simple the other team then gets nothing; real trades often
                try again the next year. In the second round it's written by overall
                pick: "31-45 protected" is the top 15 of the round.
    swap:       the sender gives up no pick, only a choice: the other team may trade its
                own pick that year for this one, and will if this one lands higher.
    pair:       the sender has two picks that year, and sends the better or the worse
                one once it's known where they land.

A pick already has a chance of landing on each spot, so all three are easy to price:

    protected = its value, without the spots the sender keeps
    swap      = the better of the two picks - the pick the other team already has
    pair      = the better (or worse) of the two picks
"""

from dataclasses import replace

from app.valuation.picks import PickInputs, expected_value, ranked_chances

# For first-round picks traded from now on, the NBA bans top-12 to top-15 protections, so that a team
# near the end of the lottery has less to gain from losing.
# https://www.nba.com/news/nba-draft-lottery-explainer
BANNED_PROTECTIONS = range(12, 16)
MOST_PROTECTED = 20  # beyond this there's hardly a pick left to trade
MOST_PROTECTED_SECOND = 25  # 31-55


def protection_problem(top: int, round: int = 1) -> str | None:
    """Why a protection isn't allowed, or None if it is. top counts from the start of the round."""
    if round == 2:
        if 1 <= top <= MOST_PROTECTED_SECOND:
            return None
        return f"A second-round pick can be 31-31 to 31-{30 + MOST_PROTECTED_SECOND} protected"
    if top in BANNED_PROTECTIONS:
        return "The NBA doesn't allow top-12 to top-15 protections"
    if not 1 <= top <= MOST_PROTECTED:
        return f"A pick can be top-1 to top-{MOST_PROTECTED} protected"
    return None


def protect(pick: PickInputs, top: int) -> PickInputs:
    """The same pick, but the sender keeps it if it lands in the top N.

    Example: a pick with an equal chance at all 30 spots, top-10 protected
        -> it changes hands 20 times out of 30, and never as a high pick
    """
    kept = [0.0] * top + pick.chances[top:]
    return replace(
        pick,
        protected_top=top,
        full_value=pick.market_value,
        market_value=expected_value(kept, pick.round),
        chance_used=sum(kept),
    )


def swap(pick: PickInputs, own: PickInputs, team: str) -> PickInputs:
    """Only the right for a team to trade its own pick for this one.

    Example: this pick is worth $40M and theirs $20M, but either could land higher
        -> the better of the two is worth $47M, so the right is worth 47 - 20 = $27M
    """
    better = expected_value(ranked_chances([pick.chances, own.chances], 1), pick.round)
    # The chance this one lands higher: it's at this spot, and theirs comes later.
    higher = sum(chance * sum(own.chances[spot + 1 :]) for spot, chance in enumerate(pick.chances))
    return replace(
        pick,
        swap_pick_id=own.pick_id,
        swap_team=team,
        full_value=pick.market_value,
        market_value=max(better - expected_value(own.chances, own.round), 0.0),
        chance_used=higher,
    )


def pair(pick: PickInputs, other: PickInputs, better: bool) -> PickInputs:
    """The better or the worse of two picks the sender has in the same year and round.

    Example: picks worth $40M and $20M alone. The better of the two is worth $47M and the
    worse $13M: together still $60M.
    """
    chances = ranked_chances([pick.chances, other.chances], 1 if better else 2)
    return replace(
        pick,
        pair_pick_id=other.pick_id,
        pair_better=better,
        pair_origin=other.origin,
        full_value=pick.market_value,
        market_value=expected_value(chances, pick.round),
    )


def own_pick(picks: list[PickInputs], team_id: int, team: str, year: int, round: int) -> PickInputs | None:
    """A team's own pick that year and round, if it still has it with no conditions."""
    return next(
        (
            p
            for p in picks
            if (p.owner_team_id, p.original_team, p.draft_year, p.round) == (team_id, team, year, round) and p.tradable
        ),
        None,
    )
