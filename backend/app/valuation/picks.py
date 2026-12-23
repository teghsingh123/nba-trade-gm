"""What is a draft pick worth, and which ones may a team trade?

A pick is a chance at a good player who is cheap for four years. Two things
decide its price:

  - WHERE it lands. Value drops fast: the #1 pick is worth several times the #10.
    We predict each team's place in the standings, then use the lottery's odds.
  - HOW FAR AWAY it is. We can guess how good a team is this season, but not in
    2032. So the further away a draft is, the more its pick is priced like an
    average one.

The dollar numbers are set so that a pick costs about what the rookies it turns into
are worth. The first-rounders of 2025 and 2026 average about $35M each in trade value
(RESALE_SHARE of what a typical buyer would pay), counting the ones worth nothing as 0.
The average first here is $32M: a bit less, because Cooper Flagg alone is $5M of that
average, and most drafts don't have a player like him.
"""

import math
from collections.abc import Sequence
from dataclasses import dataclass, field
from statistics import mean, pstdev

from app.valuation.draft_lottery import (
    BEST_SPOT_ALLOWED,
    TEAMS,
    apply_best_spot,
    lottery_chances,
    second_round_chances,
)
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import SEASON_WEIGHTS, TeamProfile

M = 1_000_000
NEXT_DRAFT = CURRENT_SEASON + 1  # the 2026-27 season ends with the 2027 draft

# How much today's standings tell us about a draft: 80% for the next one, then
# less each year. The rest of the price is an average pick's.
STANDINGS_TRUST = 0.8
STANDINGS_TRUST_FADE = 0.7

SEASON_GAMES = 82
WIN_RATE_SPREAD = 0.15  # NBA win rates usually spread about this far from .500

# We can guess about where a team will finish, not the exact place. So we average the
# places around the guess. Without this, one place (16th to 17th) moved a pick by $16M.
PLACES_OFF = 3

# A pick years away helps nobody today, and the GM may be gone by the time it's used, so
# it loses 8% for each year after the next draft. The size is judgment.
# Without this, a 2033 first counted as much as a player who's already good.
WAITING_FADE = 0.92

# The least a pick counts for, even to a team that only cares about winning now. It's more
# than a player's RESALE_SHARE because every team wants picks: no salary, no injuries, no
# fit to worry about. Judgment.
PICK_RESALE_SHARE = 0.85


@dataclass
class PickInputs:
    """One draft pick, ready for the value model (plain data, no database)."""

    pick_id: int
    draft_year: int
    round: int  # 1 or 2
    original_team: str | None  # abbreviation: whose record decides where it lands (None = ranked pick)
    owner_team_id: int
    tradable: bool  # False when it has swaps, protections or other conditions
    guaranteed_to: str | None  # the team sure to have a pick from this slot (for the Stepien rule)
    market_value: float  # dollars, from expected_value()
    note: str | None = None
    # Ranked picks only, like "least favorable of BOS, MIL, POR":
    pool: tuple[str, ...] = ()
    pool_rank: int | None = None  # 1 = the best pick of the pool
    chances: list[float] = field(default_factory=list)  # of landing on each of the 30 spots in its round
    # Only when a trade puts a condition on the pick (see pick_terms.py):
    protected_top: int | None = None  # 5 = the sender keeps it if it lands in the top 5 of its round
    swap_pick_id: int | None = None  # only the right to trade THIS pick for the one above
    swap_team: str | None = None  # who has that right
    pair_pick_id: int | None = None  # the sender's other pick: one of the two is sent, once we know where they land
    pair_better: bool = False  # True = the better of the two, False = the worse
    pair_origin: str | None = None  # whose pick the other one is
    full_value: float = 0.0  # market_value before the condition
    chance_used: float = 1.0  # how likely the pick really changes hands

    @property
    def origin(self) -> str:
        """Whose pick it is: "SAC", or "least favorable of BOS, MIL, POR"."""
        if self.pool_rank is None:
            return self.original_team or ""
        if len(self.pool) == 2:
            which = "more favorable" if self.pool_rank == 1 else "less favorable"
        elif self.pool_rank == len(self.pool):
            which = "least favorable"
        else:
            which = {1: "most favorable", 2: "second most favorable"}.get(self.pool_rank, f"no. {self.pool_rank}")
        return f"{which} of {', '.join(self.pool)}"

    @property
    def has_condition(self) -> bool:
        return any(x is not None for x in (self.protected_top, self.swap_pick_id, self.pair_pick_id))

    @property
    def sure(self) -> bool:
        """Does its new team get a pick for certain?"""
        return self.protected_top is None and self.swap_pick_id is None

    @property
    def name(self) -> str:
        """ "GSW 2028 first-round pick", with its condition if a trade gave it one."""
        if self.protected_top is not None:
            return f"{self.plain_name} ({self.protection})"
        if self.swap_pick_id is not None:
            return f"swap rights on the {self.plain_name}"
        if self.pair_pick_id is not None:
            nth = "first" if self.round == 1 else "second"
            which = "better" if self.pair_better else "worse"
            return f"{which} of the {self.origin} and {self.pair_origin} {self.draft_year} {nth}-round picks"
        return self.plain_name

    @property
    def protection(self) -> str:
        """ "top-5 protected", or "31-45 protected" for a second-round pick."""
        return protection_text(self.protected_top or 0, self.round)

    @property
    def plain_name(self) -> str:
        nth = "first" if self.round == 1 else "second"
        if self.pool_rank is None:
            return f"{self.original_team} {self.draft_year} {nth}-round pick"
        return f"{self.draft_year} {nth}-round pick ({self.origin})"


def protection_text(top: int, round: int) -> str:
    return f"top-{top} protected" if round == 1 else f"31-{TEAMS + top} protected"


def slot_value(slot: int, round: int) -> float:
    """What the pick at this place in its round (1 to 30) is worth, in dollars.

    First round:  #1 $136M, #5 $69M, #10 $31M, #20 $10M, #30 $7M
    Second round: #1 (31st overall) $5M, down to $1M
    """
    if round == 1:
        return (6 + 130 * math.exp(-(slot - 1) / 5.5)) * M
    return (5 - 4 * (slot - 1) / (TEAMS - 1)) * M


def standings_trust(draft_year: int) -> float:
    return STANDINGS_TRUST * STANDINGS_TRUST_FADE ** (draft_year - NEXT_DRAFT)


def predicted_positions(
    draft_year: int, strength: dict[int, float], teams: dict[int, TeamProfile]
) -> dict[int, int]:
    """{team id: place in the standings}, 1 = the worst record.

    strength is how good each roster looks to our player model. A team's expected win
    rate is halfway between its record this season and what its roster suggests: the
    model can be wrong about a roster, and winning teams tend to keep winning.

    Later drafts go by that win rate. The next draft also counts the wins a team
    already has:

        wins so far + games left * expected win rate

    Example: 4-23 with a roster that suggests 40% wins:
        4 + 55 * (0.15 + 0.40) / 2 = 19 wins
    """
    score = strength
    if all(t.wins + t.losses > 0 for t in teams.values()):
        average, spread = mean(strength.values()), pstdev(strength.values()) or 1.0
        score = {}
        for tid, team in teams.items():
            played = team.wins + team.losses
            roster_rate = 0.5 + WIN_RATE_SPREAD * (strength[tid] - average) / spread
            rate = (team.wins / played + roster_rate) / 2
            score[tid] = team.wins + (SEASON_GAMES - played) * rate if draft_year == NEXT_DRAFT else rate
    worst_first = sorted(teams, key=lambda tid: score[tid])
    return {tid: position for position, tid in enumerate(worst_first, start=1)}


def chances_around(position: int) -> list[float]:
    """Lottery chances averaged over the places near this one, the closest counting most.

    Example: 16th counts four times, 15th and 17th three times, ... 13th and 19th once.
    """
    places = range(max(position - PLACES_OFF, 1), min(position + PLACES_OFF, TEAMS) + 1)
    weights = [PLACES_OFF + 1 - abs(place - position) for place in places]
    options = [lottery_chances(place) for place in places]
    return [sum(w * o[spot] for w, o in zip(weights, options)) / sum(weights) for spot in range(TEAMS)]


def spot_chances(draft_year: int, round: int, position: int, team: str = "") -> list[float]:
    """The chance that a team's pick lands on each of the 30 spots in its round.

    position is its predicted place in the standings (1 = worst). We trust that
    prediction with standings_trust(), then run the lottery from there; otherwise
    every spot is equally likely.
    """
    trust = standings_trust(draft_year)
    chances = [trust * c + (1 - trust) / TEAMS for c in chances_around(position)]
    chances = apply_best_spot(chances, BEST_SPOT_ALLOWED.get((draft_year, team), 1))
    return chances if round == 1 else second_round_chances(chances)


def ranked_chances(picks: Sequence[list[float]], rank: int) -> list[float]:
    """Spot chances for the rank-th best (1 = best) of several picks.

    The rank-th best is at spot s or better when at least `rank` of the picks are.
    We treat the picks as independent, so two could land on the same spot. That
    can't really happen, but it keeps the math simple and changes little.
    """
    result = []
    so_far = [0.0] * len(picks)  # each pick's chance to be at this spot or better
    chance_before = 0.0
    for s in range(TEAMS):
        so_far = [total + pick[s] for total, pick in zip(so_far, picks)]
        # counts[n] = the chance that exactly n of the picks are at this spot or better
        counts = [1.0]
        for p in so_far:
            counts = [a * (1 - p) + b * p for a, b in zip(counts + [0.0], [0.0] + counts)]
        chance = sum(counts[rank:])
        result.append(chance - chance_before)
        chance_before = chance
    return result


def expected_value(chances: list[float], round: int) -> float:
    """A pick's price before any team's own preferences: each spot's value times its chance.

    Examples (first round): worst team's 2027 pick -> $48M, 5th-worst -> $53M (more lottery
    balls), best team's -> $12M. By 2033 all three are $30M to $34M.
    """
    return sum(chance * slot_value(spot, round) for spot, chance in enumerate(chances, start=1))


def team_share(pick: PickInputs, team: TeamProfile) -> float:
    """How much of a pick's price counts for this team, before the wait (see pick_value)."""
    weights = SEASON_WEIGHTS[team.direction]
    first_season = pick.draft_year - CURRENT_SEASON  # his rookie year, as a position in weights
    good_years = [weights[min(first_season + n, len(weights) - 1)] for n in (1, 2, 3)]
    return max(mean(good_years), PICK_RESALE_SHARE)


def pick_value(pick: PickInputs, team: TeamProfile) -> float:
    """What a pick is worth to THIS team.

    Rookies need time, so a pick helps most in years two to four after the draft.
    We average the team's season weights over those years: a rebuilding team counts
    a pick almost in full, an all-in team much less. Like a player, it's never worth
    less than PICK_RESALE_SHARE of its price, because the team can always trade it.
    Then it loses WAITING_FADE for each year of waiting.

    Example: a $34M pick in 2033, six drafts after the next one
        -> a rebuilding team counts it at 34 * 0.92^6 = $20M
    """
    return pick.market_value * team_share(pick, team) * WAITING_FADE ** (pick.draft_year - NEXT_DRAFT)


def pick_cost(pick: PickInputs, team: TeamProfile) -> float:
    """What it costs THIS team to give a pick up: at least what other teams would pay.

    pick_value() counts a pick for less if the team only cares about winning now, or if the
    draft is years away. That's fair for a team GETTING one. But no GM gives a first away
    for less than its price just because he won't be there to use it. Without this, Golden
    State counted its $29M 2033 first as $17M and spent it on backup centers.
    """
    return max(pick_value(pick, team), pick.market_value)


def stepien_problem(
    team: str, picks: list[PickInputs], sends: list[PickInputs], gets: list[PickInputs]
) -> str | None:
    """The Stepien rule: a team can't leave itself without a first-round pick two drafts in a row.

    (Named after Ted Stepien, a Cleveland owner who traded away years of firsts.)

    picks is every pick in the league. Only first-rounders a team is SURE to have
    count, no matter whose they were. A gap that was already there before this
    trade isn't this trade's fault.

    A protected pick isn't sure for either team. Swap rights take no pick away: both
    teams still end up with one of the two. A team that sends the better or worse of
    two picks still has the other one.
    """
    sent = {p.pick_id for p in sends if p.swap_pick_id is None and p.pair_pick_id is None}
    before = {p.draft_year for p in picks if p.round == 1 and p.guaranteed_to == team}
    after = {p.draft_year for p in picks if p.round == 1 and p.guaranteed_to == team and p.pick_id not in sent}
    after |= {p.draft_year for p in gets if p.round == 1 and p.sure}

    years = sorted({p.draft_year for p in picks})
    for year, next_year in zip(years, years[1:]):
        had_one = year in before or next_year in before
        if had_one and year not in after and next_year not in after:
            return f"{team} would have no sure first-round pick in {year} or {next_year}, and teams can't go two drafts in a row without one."
    return None
