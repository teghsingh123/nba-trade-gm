"""Why is a player or pick worth that much? The model's own numbers, in plain words.

No AI here: each line is a piece the model really added up, so the lines always sum to
the value. It's free, works without the internet, and can't make up a reason.

    Kel'el Ware to Milwaukee: +$55.7M
        His play this season                          +$3.4M
        His play in later seasons, through 2027-28    +$14.0M
        ...
"""

from collections.abc import Sequence
from dataclasses import dataclass, field
from datetime import date

from app.valuation.picks import NEXT_DRAFT, PickInputs, pick_cost, pick_value, team_share
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON, STARTER_MINUTES
from app.valuation.team_lens import (
    SALARY_WEIGHT,
    SEASON_WEIGHTS,
    STAR_PIE,
    TeamProfile,
    certainty,
    expected_deal,
    player_price,
    resale_share,
)
from app.valuation.trade import ACCEPT_MARGIN, TeamVerdict, new_player_extra

M = 1_000_000
STARTER_SKILL = 0.10
SKILL_CHANGE = 0.005  # a smaller change over the next seasons isn't worth mentioning
TOO_SMALL = 50_000  # shows as $0.0M


@dataclass
class Line:
    """One piece of a value. A list of these adds up to the whole."""

    label: str
    amount: float  # dollars


@dataclass
class Reason:
    """Why one player or pick is worth what it is to one team."""

    name: str
    value: float
    lines: list[Line]
    facts: list[str] = field(default_factory=list)  # what the model knows about him


def season_name(season: int) -> str:
    """2026 -> "2026-27"."""
    return f"{season}-{(season + 1) % 100:02d}"


def keep_lines(lines: list[Line]) -> list[Line]:
    return [line for line in lines if abs(line.amount) >= TOO_SMALL]


def explain_player(player: PlayerInputs, team: TeamProfile, today: date) -> Reason:
    """Split player_value() into its pieces."""
    if not player.salaries:
        return Reason(player.name, 0.0, [], ["No contract in our data, so he counts as $0."])

    price = player_price(player, team, today)
    last_season = season_name(max(expected_deal(player).salaries, default=CURRENT_SEASON))
    share = resale_share(player.age)
    resale = f"Raised to {share:.0%} of what other teams would pay (${price.market / M:.1f}M), since they could trade him"
    if price.loyal and price.value == 0:
        resale = "Raised to $0, because he's been with this team for years and they wouldn't pay to lose him"
    elif price.market <= 0:
        resale = f"Raised because another team would take him for about ${-price.resale / M:.1f}M worth of picks or players"
    lines = [
        Line("His play this season", sum(s.play for s in price.seasons if s.season == CURRENT_SEASON)),
        Line(
            f"His play in later seasons, through {last_season}",
            sum(s.play for s in price.seasons if s.season > CURRENT_SEASON),
        ),
        Line("The chance to keep him after his contract", sum(s.after for s in price.seasons)),
        Line("His salary", sum(s.salary for s in price.seasons)),
        Line("They need his position" if price.fit > 0 else "They're crowded at his position", price.fit),
        Line(resale, price.value - price.own),
    ]
    return Reason(player.name, price.value, keep_lines(lines), player_facts(player))


def player_facts(player: PlayerInputs) -> list[str]:
    """What the model knows about a player that moved his value, whichever team is asking."""
    now, later = player.skills[0], player.skills[min(3, len(player.skills) - 1)]
    trend = (
        "expected to improve"
        if later - now > SKILL_CHANGE
        else "expected to decline"
        if now - later > SKILL_CHANGE
        else "expected to stay about the same"
    )
    facts = [
        f"Age {player.age}, about {player.minutes_share * STARTER_MINUTES:.0f} minutes a night.",
        f"Skill score {now:.3f}, {trend} ({later:.3f} in three years). "
        f"{STARTER_SKILL:.2f} is a starter and {STAR_PIE:.2f} is a star.",
    ]

    salary = player.salaries.get(CURRENT_SEASON)
    paid = f"Paid ${salary / M:.1f}M this season" if salary else "Not paid this season"
    facts.append(f"{paid}, under contract through {season_name(max(player.salaries))}.")
    for season, owed in player.guaranteed.items():
        facts.append(f"Only ${owed / M:.1f}M of his {season_name(season)} salary is guaranteed.")
    leaves = expected_deal(player).opts_out
    if leaves is not None:
        facts.append(
            f"He can opt out of {season_name(leaves)} (${player.salaries[leaves] / M:.1f}M) and should: "
            "he could earn more elsewhere. So that season doesn't count."
        )
    if player.restricted:
        facts.append("On his rookie deal: his team can match any offer when it ends.")

    if player.injury:
        back = player.injury.expected_return
        when = f"expected back {back:%b} {back.day}, {back.year}" if back else "no return date, so no games are counted"
        facts.append(f"Injury: {player.injury.injury_type}, {when}.")
    if player.durability < 1:
        facts.append(f"Has missed a lot of games over the years, so his play counts for {player.durability:.0%}.")
    if any(certainty(player.age, season - CURRENT_SEASON) < 1 for season in player.salaries):
        facts.append("Later seasons at age 32 or older count less, because players that age can drop off suddenly.")
    return facts


def condition_label(pick: PickInputs) -> str:
    if pick.swap_pick_id is not None:
        return "It's only the right to swap"
    if pick.pair_pick_id is not None:
        return f"It's the {'better' if pick.pair_better else 'worse'} of two picks"
    return "The protection"


def explain_pick(pick: PickInputs, team: TeamProfile, giving: bool = False) -> Reason:
    """Split pick_value() into its pieces (or pick_cost(), if the team is giving it up)."""
    value = pick_value(pick, team)
    total = pick_cost(pick, team) if giving else value
    to_team = pick.market_value * team_share(pick, team)
    lines = [
        Line("Average price of where it could land", pick.full_value if pick.has_condition else pick.market_value),
        Line(
            condition_label(pick),
            pick.market_value - pick.full_value if pick.has_condition else 0.0,
        ),
        Line("How much this team cares about those seasons", to_team - pick.market_value),
        Line(f"The wait until {pick.draft_year}", value - to_team),
        Line("They won't give it up for less than other teams would pay", total - value),
    ]
    facts = [f"It lands where {pick.origin}'s record puts it."] if pick.pool_rank is None else []
    if pick.protected_top is not None:
        facts.append(
            f"{pick.protection.capitalize()}: if it lands that high, the team sending it keeps it. "
            f"It changes hands {pick.chance_used:.0%} of the time."
        )
    if pick.swap_pick_id is not None:
        facts.append(f"{pick.swap_team} only uses it if it lands higher than its own pick: {pick.chance_used:.0%} of the time.")
    if pick.pair_pick_id is not None:
        which = "higher" if pick.pair_better else "lower"
        facts = [f"Whichever of the two picks lands {which} is sent, and the sender keeps the other."]
    if pick.draft_year > NEXT_DRAFT:
        facts.append("The further away a draft is, the more its pick is priced like an average one.")
    return Reason(pick.name, total, keep_lines(lines), facts)


def explain_team(team: TeamProfile) -> list[str]:
    """How this team looks at any trade."""
    weights = SEASON_WEIGHTS[team.direction]
    seasons = ", ".join(f"{season_name(CURRENT_SEASON + i)} {w:g}x" for i, w in enumerate(weights[:4]))
    facts = [
        f"Direction: {team.direction.value.replace('_', ' ')}. How much each season's play counts: {seasons}.",
        f"Each dollar of salary counts as {team.cost_weight:.2f}, because cap room is hard to use"
        + (", and more than usual because they're cutting salary." if team.cost_weight > SALARY_WEIGHT else "."),
    ]
    if team.star_hunting:
        facts.append("They're looking for a star, so they pay extra for one.")
    return facts


def explain_needs(verdict: TeamVerdict, outgoing: Sequence[PlayerInputs]) -> list[Line]:
    """Split the gain a team needs before it says yes (verdict.needs) into its pieces."""
    # verdict.gives lists the players first, in the same order, then the picks
    new = sum(new_player_extra(p, pv.value) for p, pv in zip(outgoing, verdict.gives))
    better = "any one thing they'd get"
    if verdict.needed_back == "player":
        better = "any player they'd get (picks don't replace a good young player)"
    elif verdict.needed_back == "star":
        better = "any star they'd get (only a star replaces a star in his prime)"
    return keep_lines(
        [
            Line("Every team wants to gain at least this much", ACCEPT_MARGIN),
            Line(
                f"Extra for {verdict.best_given}, worth more than {better}",
                verdict.needs - new - verdict.crowding - ACCEPT_MARGIN,
            ),
            Line(f"Extra for {' and '.join(verdict.just_joined)}, who they only just committed to", new),
            Line("Extra for taking back more players than they send, who need roster spots and minutes", verdict.crowding),
        ]
    )
