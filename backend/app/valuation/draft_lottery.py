"""The NBA draft lottery: from a team's place in the standings to its draft spot.

The "3-2-1" lottery, new for the 2027 draft. A computer draws 37 balls for the
first 16 picks, and the three worst teams get FEWER balls than the teams just
above them, so losing on purpose doesn't pay:

    3 worst records                     2 balls each, but can't fall below #12
    the other 7 that miss the play-in   3 balls each
    the 9th and 10th seeds (4 teams)    2 balls each
    losers of the 7-vs-8 games (2)      1 ball each

Picks 17 to 30 go by record. The second round starts with those 16 teams in the
opposite order: whoever got #16 picks 31st, and whoever got #1 picks 46th.

Rules: https://www.nba.com/news/nba-board-governors-approve-new-draft-lottery-system
They cover 2027 to 2029. Nobody knows the rules after that, so we assume the same.
"""

LOTTERY_PICKS = 16
TEAMS = 30
RELEGATED_FLOOR = 12  # the three worst teams pick 12th or better

# (teams, balls each), from the worst records up
GROUPS = [(3, 2), (7, 3), (4, 2), (2, 1)]

# No team's own pick can be #1 two years in a row or top five three years in a row,
# even after it's traded. Known cases: {(draft, team): the best spot still allowed}.
# Washington picked 1st in 2026; Utah picked 5th in 2025 and 2nd in 2026.
# (Counting drafts before 2027 is from Yahoo Sports; the NBA's page doesn't say.)
BEST_SPOT_ALLOWED = {(2027, "WAS"): 2, (2027, "UTA"): 6}


def _group_odds() -> list[list[float]]:
    """For each group, one team's chance at picks 1 to 16. Exact, not simulated.

    We go pick by pick and track how many teams of each group are still waiting,
    with the chance of each situation. Example for pick 1: the 7 middle teams hold
    21 of the 37 balls, so 21/37 of the time one of them is drawn.
    """
    odds = [[0.0] * LOTTERY_PICKS for _ in GROUPS]
    situations = {tuple(size for size, _ in GROUPS): 1.0}

    for pick in range(1, LOTTERY_PICKS + 1):
        after: dict[tuple[int, ...], float] = {}
        for waiting, chance in situations.items():
            weights = [count * balls for count, (_, balls) in zip(waiting, GROUPS)]
            spots_left_above_floor = RELEGATED_FLOOR - pick + 1
            if waiting[0] and waiting[0] == spots_left_above_floor:
                weights = [weights[0], 0, 0, 0]  # the worst teams must go now to stay above the floor
            for g, weight in enumerate(weights):
                if weight == 0:
                    continue
                p = chance * weight / sum(weights)
                odds[g][pick - 1] += p / GROUPS[g][0]  # shared by the teams in the group
                left = tuple(n - (i == g) for i, n in enumerate(waiting))
                after[left] = after.get(left, 0.0) + p
        situations = after
    return odds


GROUP_ODDS = _group_odds()


def lottery_chances(position: int) -> list[float]:
    """The chance of each first-round spot (30 numbers) for a place in the standings.

    position 1 = the worst record. We rank all 30 teams together, so position 11 to 14
    stands for the 9th and 10th seeds. The real ones depend on each conference.
    """
    last = 0
    for (size, _), odds in zip(GROUPS, GROUP_ODDS):
        last += size
        if position <= last:
            return odds + [0.0] * (TEAMS - LOTTERY_PICKS)
    return [float(spot == position) for spot in range(1, TEAMS + 1)]


def apply_best_spot(chances: list[float], best_spot: int) -> list[float]:
    """Move the chance of any spot that isn't allowed to the best one that is."""
    barred = best_spot - 1
    return [0.0] * barred + [sum(chances[:best_spot])] + chances[best_spot:]


def second_round_chances(first_round: list[float]) -> list[float]:
    """The 16 lottery teams pick in the opposite order in round two; the rest stay put."""
    return first_round[:LOTTERY_PICKS][::-1] + first_round[LOTTERY_PICKS:]
