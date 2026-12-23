"""Saves: your own version of the league.

The real players and picks tables are shared by every visitor, so a save never
changes them. It only stores the trades you made. To show your league, we load the
real one and move everything your trades moved.
"""

import uuid
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models import Trade, TradeAsset
from app.player_data import load_picks, load_players, load_teams
from app.valuation.contract_signal import is_big_contract
from app.valuation.picks import PickInputs
from app.valuation.player import PlayerInputs
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile


def record_trade(
    session: Session,
    save_id: uuid.UUID,
    my_team_id: int,
    other_team_id: int,
    i_send: list[PlayerInputs | PickInputs],
    they_send: list[PlayerInputs | PickInputs],
) -> None:
    """Store one accepted trade: a Trade row, and a TradeAsset row for everything that moved.

    Example: Pippen and a first for Black -> 1 trade, 3 assets.
    """
    trade = Trade(save_id=save_id, other_team_id=other_team_id)
    session.add(trade)
    session.flush()  # sends the row to Postgres so it hands out trade_id, but doesn't commit yet

    moves = [(asset, my_team_id, other_team_id) for asset in i_send]
    moves += [(asset, other_team_id, my_team_id) for asset in they_send]
    for asset, from_team_id, to_team_id in moves:
        is_player = isinstance(asset, PlayerInputs)
        session.add(
            TradeAsset(
                trade_id=trade.trade_id,
                nba_player_id=asset.nba_player_id if is_player else None,
                pick_id=None if is_player else asset.pick_id,
                from_team_id=from_team_id,
                to_team_id=to_team_id,
            )
        )
    session.commit()  # the trade and everything in it are saved together, or not at all


def load_moves(session: Session, save_id: uuid.UUID | None) -> tuple[dict[int, int], dict[int, int]]:
    """Where a save's trades put everything: ({player id: team id}, {pick id: team id})."""
    players, picks = {}, {}
    if save_id is None:
        return players, picks
    # Oldest first, so if someone was traded twice, the later trade wins.
    query = select(TradeAsset).join(Trade).where(Trade.save_id == save_id).order_by(Trade.trade_id)
    for asset in session.scalars(query):
        if asset.nba_player_id is not None:
            players[asset.nba_player_id] = asset.to_team_id
        else:
            picks[asset.pick_id] = asset.to_team_id
    return players, picks


def move_players(players: dict[int, PlayerInputs], teams: dict[int, TeamProfile], moves: dict[int, int]) -> None:
    """Put each moved player on his new team, and his salary on that team's payroll."""
    for player_id, new_team_id in moves.items():
        player = players[player_id]
        salary = player.salaries.get(CURRENT_SEASON, 0)
        if player.nba_team_id is not None:
            teams[player.nba_team_id].payroll -= salary
        teams[new_team_id].payroll += salary
        player.nba_team_id = new_team_id
        player.just_joined = player.just_joined or is_big_contract(player.salaries)


def move_picks(picks: dict[int, PickInputs], teams: dict[int, TeamProfile], moves: dict[int, int]) -> None:
    """Give each moved pick to its new team."""
    for pick_id, new_team_id in moves.items():
        pick = picks[pick_id]
        pick.owner_team_id = new_team_id
        if pick.guaranteed_to is not None:
            pick.guaranteed_to = teams[new_team_id].abbreviation  # for the Stepien rule


def load_league(
    session: Session, today: date, save_id: uuid.UUID | None = None
) -> tuple[dict[int, PlayerInputs], dict[int, TeamProfile]]:
    """Every player and team, with the save's trades applied. No save = the real NBA."""
    players, teams = load_players(session, today), load_teams(session)
    player_moves, _ = load_moves(session, save_id)
    move_players(players, teams, player_moves)
    return players, teams


def load_league_picks(
    session: Session,
    players: dict[int, PlayerInputs],
    teams: dict[int, TeamProfile],
    save_id: uuid.UUID | None = None,
) -> dict[int, PickInputs]:
    """Every draft pick, with the save's trades applied. Pass the players and teams from load_league()."""
    picks = load_picks(session, players, teams)
    _, pick_moves = load_moves(session, save_id)
    move_picks(picks, teams, pick_moves)
    return picks
