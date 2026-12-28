"""Would the NBA allow this trade? The salary matching and trade date rules for 2026-27.

A trade needs two yeses: both GMs have to like it (trade.py), and the league has
to allow it (this file). The league's rules stop a team from taking back much
more salary than it sends out. How much more depends on the team's payroll
AFTER the trade:

    under the cap          anything that fits under the cap
    under the first apron  a bit more than it sends (see matching_limit)
    over the first apron   no more than it sends
    over the second apron  same, and it can't add up several players' salaries
                           to match one bigger salary

An "apron" is a payroll line above the salary cap. Each has tougher rules.

Some players also have to wait. One who just signed can't be traded yet, and one who just
came in a trade can't have his salary combined with a teammate's yet (see combining_problem).

A player who signed a rookie extension that hasn't started counts as his small salary now for
the team sending him, but as the average of everything he's signed for to the team getting
him (see arriving_salary). It's often called the poison pill.

Left out to keep it simple: minimum-salary contracts (which don't always need
matching), trade exceptions saved from old trades, hard caps, no-trade clauses
and roster limits. Payrolls count players whose salary is in our data, plus what
a team still owes players it waived.

Sources: pr.nba.com/2026-27-salary-cap, fanspo.com/nba/trade-machine/rules
"""

from datetime import date

from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile

SALARY_CAP = 164_961_000
FIRST_APRON = 209_015_000
SECOND_APRON = 221_686_000

CAP_ROOM_EXTRA = 100_000  # a team using cap room may go this far over the cap
MATCHING_EXTRA = 250_000
MATCHING_BUFFER = 9_096_000


def salary(player: PlayerInputs) -> int:
    """This season's salary; 0 if it isn't in our data."""
    return player.salaries.get(CURRENT_SEASON, 0)


def arriving_salary(player: PlayerInputs) -> int:
    """What he counts as for the team getting him.

    Example: Brandin Podziemski makes $5.7M now, then $110M over 5 years -> $19.3M
    """
    return salary(player) if player.matching_salary is None else player.matching_salary


def matching_limit(outgoing: int) -> int:
    """The most a team under the first apron can take back for what it sends.

    Examples:
        sends  $5M -> 200% + $250K    = $10.25M
        sends $20M -> $20M + $9.096M  = $29.096M
        sends $50M -> 125% + $250K    = $62.75M
    """
    if outgoing == 0:
        return 0  # nothing sent, so nothing to match
    small = 2 * outgoing + MATCHING_EXTRA
    medium = outgoing + MATCHING_BUFFER
    large = outgoing * 5 // 4 + MATCHING_EXTRA
    return max(min(small, medium), large)


def max_incoming(payroll: int, outgoing: int) -> int:
    """The most salary a team can take back: the best of the three ways to do it."""
    payroll_without_them = payroll - outgoing
    return max(
        outgoing,  # equal salary is always fine
        SALARY_CAP + CAP_ROOM_EXTRA - payroll_without_them,  # use cap room
        min(matching_limit(outgoing), FIRST_APRON - payroll_without_them),  # match, but stay under the first apron
    )


def fits_without_combining(outgoing: list[int], incoming: list[int]) -> bool:
    """Can every incoming salary fit inside ONE outgoing salary? (second apron rule)

    One big outgoing salary may cover several small incoming ones, but not the
    other way around. Places the biggest first, each in the tightest space.

    Examples:
        [30M] for [18M, 10M] -> True
        [18M, 10M] for [25M] -> False
    """
    space = list(outgoing)
    for amount in sorted(incoming, reverse=True):
        options = [i for i, left in enumerate(space) if left >= amount]
        if not options:
            return False
        space[min(options, key=lambda i: space[i])] -= amount
    return True


def day_name(day: date) -> str:
    """date(2027, 2, 10) -> 'February 10'"""
    return f"{day:%B} {day.day}"


def combining_problem(team: TeamProfile, sends: list[PlayerInputs], gets: list[PlayerInputs]) -> str | None:
    """Why a player the team just traded for blocks this trade, or None if he doesn't.

    His salary has to work alone. So we match the trade in parts: one for each new player,
    and one for everybody else together. Every player coming back has to fit in one part.

    Example: Denver just got Hachimura ($14M). It can't add Strawther's $4.8M to his
    salary to bring back a $19.5M player.
    """
    new = [p for p in sends if p.alone_until]
    outgoing, incoming = sum(salary(p) for p in sends), sum(salary(p) for p in gets)
    payroll_after = team.payroll - outgoing + incoming
    if not new or len(sends) == 1 or payroll_after <= SALARY_CAP + CAP_ROOM_EXTRA:
        return None  # with cap room, nothing has to match

    over_apron = payroll_after > FIRST_APRON
    parts = [salary(p) for p in new] + [sum(salary(p) for p in sends if not p.alone_until)]
    space = [part if over_apron else matching_limit(part) for part in parts]
    if fits_without_combining(space, [arriving_salary(p) for p in gets]):
        return None
    names = " and ".join(p.name for p in new)
    return (
        f"{team.abbreviation} just traded for {names}, so it can't add his salary to a teammate's "
        f"to match a bigger one before {day_name(max(p.alone_until for p in new))}."
    )


def salary_problem(team: TeamProfile, sends: list[PlayerInputs], gets: list[PlayerInputs]) -> str | None:
    """Why the league would block this trade for one team, or None if it's allowed."""
    outgoing = sum(salary(p) for p in sends)
    incoming = sum(arriving_salary(p) for p in gets)

    limit = max_incoming(team.payroll, outgoing)
    if incoming > limit:
        notes = [
            f" {p.name} counts as ${arriving_salary(p) / 1e6:.1f}M, the average of his new deal."
            for p in gets
            if p.matching_salary is not None
        ]
        return (
            f"{team.abbreviation} would take back ${incoming / 1e6:.1f}M in salary, "
            f"but can take back at most ${limit / 1e6:.1f}M while sending out ${outgoing / 1e6:.1f}M." + "".join(notes)
        )

    payroll_after = team.payroll - outgoing + sum(salary(p) for p in gets)
    if payroll_after > SECOND_APRON and not fits_without_combining(
        [salary(p) for p in sends], [arriving_salary(p) for p in gets]
    ):
        return f"{team.abbreviation} is over the second apron, so it can't combine players' salaries to match a bigger one."

    return combining_problem(team, sends, gets)


def trade_problems(
    team_a: TeamProfile, a_sends: list[PlayerInputs], team_b: TeamProfile, b_sends: list[PlayerInputs]
) -> list[str]:
    """Every reason the league would block the trade. Empty = allowed."""
    problems: list[str | None] = [
        f"{p.name} just signed a contract, so he can't be traded before {day_name(p.banned_until)}."
        for p in (*a_sends, *b_sends)
        if p.banned_until
    ]
    problems += [salary_problem(team_a, a_sends, b_sends), salary_problem(team_b, b_sends, a_sends)]
    return [p for p in problems if p is not None]
