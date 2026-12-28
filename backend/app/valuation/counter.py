"""Counteroffers: the GM said no, so what small change would make it a yes?

We start from your offer and try every small change ("move"):

    - you add one of your players or draft picks
    - you send a different player instead of one you offered
    - they keep one of the things you asked for (but never the main one)
    - you take the condition off a pick you offered, and just send it

and every pair of moves. A counter has to:

    1. be a yes for them (the same rules as judge_side())
    2. be allowed by the NBA's rules
    3. not be a bad deal for you: a GM doesn't bother asking for something you'd
       laugh at. You may lose up to MOST_YOU_MIGHT_OVERPAY,
       plus whatever extra they need for giving up the best player in the deal
       or one they just got, or for taking on extra players.

Out of those we take the one with the fewest moves, and then the best one for you.
If nothing fits, there's no counter.
"""

from collections.abc import Sequence
from dataclasses import dataclass
from datetime import date
from itertools import combinations

from app.valuation.picks import PickInputs, pick_cost, pick_value, stepien_problem
from app.valuation.player import PlayerInputs
from app.valuation.salary_rules import trade_problems
from app.valuation.team_lens import TeamProfile, player_value
from app.valuation.trade import ACCEPT_MARGIN, can_replace, extra_players_cost, needed_back, net_needed, new_player_extra

MAX_MOVES = 2
MOST_YOU_MIGHT_OVERPAY = 10_000_000  # judgment: people do pay a little extra for a player they want

Asset = PlayerInputs | PickInputs


@dataclass
class Offer:
    """A whole trade between you and them."""

    you_send: list[PlayerInputs]
    they_send: list[PlayerInputs]
    your_picks: list[PickInputs]
    their_picks: list[PickInputs]


@dataclass
class Counter:
    """The new trade they propose, and how it differs from yours."""

    offer: Offer
    your_net: float
    their_net: float
    you_add: list[Asset]
    you_keep: list[Asset]  # you offered it, but they'd rather have what's in you_add
    they_keep: list[Asset]  # you asked for it, but they won't include it


@dataclass(frozen=True)
class Move:
    """One change, as keys of assets (see _key)."""

    add: tuple | None = None  # something of yours that joins the trade
    remove: tuple | None = None  # something of yours that leaves it
    withhold: tuple | None = None  # something of theirs that leaves it


def _key(asset: Asset) -> tuple:
    """A unique name for a player or a pick. (Their id numbers could overlap.)

    A pick with a condition isn't the same asset as the plain pick.
    """
    return ("pick", asset.pick_id, asset.has_condition) if isinstance(asset, PickInputs) else ("player", asset.nba_player_id)


def find_counter(
    you: TeamProfile,
    your_players: Sequence[PlayerInputs],
    them: TeamProfile,
    offer: Offer,
    league_picks: Sequence[PickInputs],
    your_free_picks: Sequence[PickInputs],
    today: date,
) -> Counter | None:
    """The smallest change to an offer they declined that they would accept, or None.

    your_players is your whole roster; your_free_picks is every pick you may trade.
    """
    sent: list[Asset] = [*offer.you_send, *offer.your_picks]
    asked: list[Asset] = [*offer.they_send, *offer.their_picks]
    sent_keys, asked_keys = {_key(a) for a in sent}, {_key(a) for a in asked}
    # Players with no contract in our data are worth $0 to the model, so asking for one means nothing.
    more = [a for a in (*(p for p in your_players if p.salaries), *your_free_picks) if _key(a) not in sent_keys]

    sent_ids = {p.pick_id for p in offer.your_picks}
    more = [a for a in more if not (isinstance(a, PickInputs) and a.pick_id in sent_ids)]
    # The same picks as you offered, but without their conditions.
    plain = {p.pick_id: p for p in your_free_picks}
    unlocked = [(p, plain[p.pick_id]) for p in offer.your_picks if p.has_condition and p.pick_id in plain]

    # Value everything once per team; after that, checking a trade is just adding.
    assets = {_key(a): a for a in (*sent, *asked, *more, *(p for _, p in unlocked))}

    def value(asset: Asset, team: TeamProfile) -> float:
        return pick_value(asset, team) if isinstance(asset, PickInputs) else player_value(asset, team, today)

    to_you = {k: value(a, you) for k, a in assets.items()}
    to_them = {k: value(a, them) for k, a in assets.items()}

    # A pick costs a team more to give up than it's worth to get (see pick_cost).
    def cost(values: dict[tuple, float], team: TeamProfile) -> dict[tuple, float]:
        return {k: pick_cost(a, team) if isinstance(a, PickInputs) else values[k] for k, a in assets.items()}

    from_you, from_them = cost(to_you, you), cost(to_them, them)

    main_ask = max(asked_keys, key=lambda k: to_you[k], default=None)
    moves = [Move(add=_key(a)) for a in more]
    moves += [Move(add=_key(a), remove=_key(p)) for a in more if isinstance(a, PlayerInputs) for p in offer.you_send]
    moves += [Move(add=_key(clean), remove=_key(offered)) for offered, clean in unlocked]
    moves += [Move(withhold=k) for k in asked_keys if k != main_ask]

    def net(values: dict[tuple, float], costs: dict[tuple, float], gets: set, gives: set) -> float:
        return sum(values[k] for k in gets) - sum(costs[k] for k in gives)

    candidates = []
    for count in range(1, MAX_MOVES + 1):
        for group in combinations(moves, count):
            add = {m.add for m in group if m.add}
            remove = {m.remove for m in group if m.remove}
            withhold = {m.withhold for m in group if m.withhold}
            if len(add) + len(withhold) < count or len(remove) < sum(m.remove is not None for m in group):
                continue  # two moves touch the same player, so it's really a smaller change
            yours, theirs = (sent_keys - remove) | add, asked_keys - withhold
            their_net = net(to_them, from_them, yours, theirs)
            your_net = net(to_you, from_you, theirs, yours)
            best = max((k for k in theirs if k[0] == "player"), key=lambda k: to_them[k], default=None)
            needs_back = needed_back(assets[best]) if best else None
            needed = net_needed(
                to_them[best] if best else 0.0,
                max((to_them[k] for k in yours if can_replace(assets[k], needs_back)), default=0.0),
            ) + sum(new_player_extra(assets[k], to_them[k]) for k in theirs if k[0] == "player")
            needed += extra_players_cost(sum(k[0] == "player" for k in theirs), sum(k[0] == "player" for k in yours))
            most_you_pay = MOST_YOU_MIGHT_OVERPAY + needed - ACCEPT_MARGIN
            if their_net >= needed and your_net >= -most_you_pay:
                candidates.append((count, -your_net, sorted(yours), sorted(theirs), their_net))

    # Best first, so we can stop at the first one the league allows.
    for _, minus_your_net, yours, theirs, their_net in sorted(candidates):
        new = Offer(
            you_send=[assets[k] for k in yours if k[0] == "player"],
            they_send=[assets[k] for k in theirs if k[0] == "player"],
            your_picks=[assets[k] for k in yours if k[0] == "pick"],
            their_picks=[assets[k] for k in theirs if k[0] == "pick"],
        )
        if (
            trade_problems(you, new.you_send, them, new.they_send)
            or stepien_problem(you.abbreviation, list(league_picks), new.your_picks, new.their_picks)
            or stepien_problem(them.abbreviation, list(league_picks), new.their_picks, new.your_picks)
        ):
            continue
        return Counter(
            offer=new,
            your_net=-minus_your_net,
            their_net=their_net,
            you_add=[assets[k] for k in yours if k not in sent_keys],
            you_keep=[a for a in sent if _key(a) not in yours],
            they_keep=[a for a in asked if _key(a) not in theirs],
        )
    return None
