"""The Trade Finder: search for trades the other team's GM would accept.

Two questions it answers:

- get_player:   "I want Jokic. Which of my players would Denver take for him?"
- shop_player:  "I want to move Curry. What could I get from each team?"

Both work by trying every group of up to max_players players ("brute force").
That sounds slow, but a 17-man roster only has 17 + 136 + 680 = 833 groups of
1, 2 or 3. And a trade's value is just a sum, so we value each player once per
team first; after that, checking a group is a few additions.
"""

from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date
from itertools import combinations

from app.valuation.player import PlayerInputs
from app.valuation.salary_rules import trade_problems
from app.valuation.team_lens import TeamProfile, player_value
from app.valuation.trade import ACCEPT_MARGIN


@dataclass
class TradeIdea:
    """One trade the other team would accept and the NBA would allow."""

    other_team: str  # abbreviation
    you_send: list[PlayerInputs]
    you_get: list[PlayerInputs]
    your_net: float  # value you gain, through your own team's lens
    their_net: float

    @property
    def fairness(self) -> float:
        """How well the WORSE-off team does. High = good for both sides.

        +20M / +18M scores 18; a lopsided +90M / +6M scores only 6. Ranking by
        your_net instead put the trades no real GM would sign at the top.
        """
        return min(self.your_net, self.their_net)


def groups(players: list[PlayerInputs], max_players: int) -> Iterator[tuple[PlayerInputs, ...]]:
    """Every group of 1, 2, ... up to max_players players.

    Players with no contract in our data are left out: the model values them at
    $0, so adding one changes nothing and only repeats the same trade.
    """
    with_contract = [p for p in players if p.salaries]
    for size in range(1, max_players + 1):
        yield from combinations(with_contract, size)


def values_to(team: TeamProfile, players: list[PlayerInputs], today: date) -> dict[int, float]:
    """{player id: what he's worth to this team}"""
    return {p.nba_player_id: player_value(p, team, today) for p in players}


def find_trades(
    me: TeamProfile,
    other: TeamProfile,
    send_options: list[tuple[PlayerInputs, ...]],
    get_options: list[tuple[PlayerInputs, ...]],
    today: date,
) -> list[TradeIdea]:
    """Every pairing the other team accepts and the salary rules allow, fairest first."""
    everyone = [p for group in (*send_options, *get_options) for p in group]
    unique = list({p.nba_player_id: p for p in everyone}.values())
    mine = values_to(me, unique, today)
    theirs = values_to(other, unique, today)

    ideas = []
    for send in send_options:
        for get in get_options:
            their_net = sum(theirs[p.nba_player_id] for p in send) - sum(theirs[p.nba_player_id] for p in get)
            if their_net < ACCEPT_MARGIN:  # the same rule judge_side() uses
                continue
            if trade_problems(me, list(send), other, list(get)):
                continue
            your_net = sum(mine[p.nba_player_id] for p in get) - sum(mine[p.nba_player_id] for p in send)
            ideas.append(TradeIdea(other.abbreviation, list(send), list(get), your_net, their_net))

    return sorted(ideas, key=lambda idea: idea.fairness, reverse=True)


def get_player(
    me: TeamProfile,
    my_players: list[PlayerInputs],
    other: TeamProfile,
    target: PlayerInputs,
    max_players: int,
    today: date,
) -> list[TradeIdea]:
    """Every group of my players the other team would take for the target."""
    return find_trades(me, other, list(groups(my_players, max_players)), [(target,)], today)


def shop_player(
    me: TeamProfile,
    player: PlayerInputs,
    others: list[tuple[TeamProfile, list[PlayerInputs]]],
    max_players: int,
    today: date,
) -> list[TradeIdea]:
    """The fairest return for my player from each team that would deal, fairest first."""
    best = []
    for other, their_players in others:
        ideas = find_trades(me, other, [(player,)], list(groups(their_players, max_players)), today)
        best.extend(ideas[:1])  # slicing: an empty list just adds nothing
    return sorted(best, key=lambda idea: idea.fairness, reverse=True)
