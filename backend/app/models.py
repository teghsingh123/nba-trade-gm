"""Database tables: teams, players, contracts, injuries, player season stats, saves.

These models are the source of truth for the schema. Alembic reads them to
generate migrations.
"""

import enum
from datetime import date, datetime
import uuid

from sqlalchemy import (
    ARRAY,
    BigInteger,
    CheckConstraint,
    DateTime,
    Enum,
    ForeignKey,
    func,
    Identity,
    Integer,
    String,
    UniqueConstraint)
from sqlalchemy.orm import Mapped, mapped_column

from app.db import Base


def pg_enum(py_enum: type[enum.Enum], name: str) -> Enum:
    """A Postgres ENUM type built from a Python enum.

    Stores the lowercase *values* ('contending'), not the Python member
    names ('CONTENDING').
    """
    return Enum(py_enum, name=name, values_callable=lambda e: [m.value for m in e])


# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TeamDirection(enum.Enum):
    TANKING = "tanking"
    REBUILDING = "rebuilding"
    SELLING = "selling"
    RETOOLING = "retooling"
    BUYING = "buying"
    CONTENDING = "contending"
    ALL_IN = "all_in"



class ContractOption(enum.Enum):
    PLAYER = "player"
    TEAM = "team"
    EARLY_TERMINATION = "early_termination"


class PickTerms(enum.Enum):
    CLEAN = "clean"  # whoever owns it gets it, whatever happens
    PROTECTED = "protected"  # the original team keeps it if it lands high enough
    SWAP = "swap"  # another team may exchange picks with it
    CONDITIONAL = "conditional"  # like "the less favorable of two picks"


class InjuryStatus(enum.Enum):
    OUT = "out"
    DOUBTFUL = "doubtful"
    QUESTIONABLE = "questionable"
    DAY_TO_DAY = "day_to_day"
    OUT_FOR_SEASON = "out_for_season"


# ---------------------------------------------------------------------------
# Tables
# ---------------------------------------------------------------------------


class Team(Base):
    __tablename__ = "teams"

    # nba_api's id, so Postgres must not auto-number it.
    nba_team_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    abbreviation: Mapped[str] = mapped_column(String(3), unique=True)
    city: Mapped[str]
    nickname: Mapped[str]  # "Warriors" (nba_api's name for this field)
    direction: Mapped[TeamDirection] = mapped_column(pg_enum(TeamDirection, "team_direction"))
    cutting_salary: Mapped[bool] = mapped_column(server_default="false")
    star_hunting: Mapped[bool] = mapped_column(server_default="false")
    wins: Mapped[int] = mapped_column(server_default="0")  # this season, from load_standings
    losses: Mapped[int] = mapped_column(server_default="0")
    # Still owed this season to players it waived. It counts against the cap.
    dead_money: Mapped[int] = mapped_column(BigInteger, server_default="0")


    def __repr__(self) -> str:
        return f"<Team {self.abbreviation}>"


class Player(Base):
    __tablename__ = "players"

    nba_player_id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    nba_team_id: Mapped[int | None] = mapped_column(  # NULL = free agent
        ForeignKey("teams.nba_team_id"), index=True
    )
    position: Mapped[str]
    name: Mapped[str]
    birth_date: Mapped[date | None]
    draft_year: Mapped[int | None]  # NULL = undrafted (from load_draft)
    draft_pick: Mapped[int | None]  # 1 to 60, counting through both rounds
    joined_on: Mapped[date | None]  # when his team signed or traded for him (NULL = drafted by them)
    new_deal: Mapped[str | None]  # "re-signed" or "extended" with his own team since the summer (data/new_deals.csv)
    # League rules (see trade_dates in scripts/load_players.py). NULL = no rule applies.
    banned_until: Mapped[date | None]  # he can't be traded before this day
    alone_until: Mapped[date | None]  # before this day, his salary can't be added to a teammate's


class Contract(Base):
    __tablename__ = "contracts"

    contract_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    nba_player_id: Mapped[int] = mapped_column(ForeignKey("players.nba_player_id"))
    season: Mapped[int]  # 2026 means the 2026-27 season
    salary: Mapped[int] = mapped_column(BigInteger)
    guaranteed: Mapped[int | None] = mapped_column(BigInteger)  # what he's owed if waived first (NULL = all of it)
    option_type: Mapped[ContractOption | None] = mapped_column(pg_enum(ContractOption, "contract_option"))

    __table_args__ = (
        UniqueConstraint("nba_player_id", "season"),
        CheckConstraint("salary >= 0", name="salary_non_negative"),
    )


class DraftPick(Base):
    __tablename__ = "draft_picks"

    pick_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    draft_year: Mapped[int]
    round: Mapped[int]
    # Two links to the same table: whose record decides where it lands, and who has it now.
    original_team_id: Mapped[int | None] = mapped_column(ForeignKey("teams.nba_team_id"))
    owner_team_id: Mapped[int] = mapped_column(ForeignKey("teams.nba_team_id"), index=True)
    terms: Mapped[PickTerms] = mapped_column(pg_enum(PickTerms, "pick_terms"))
    note: Mapped[str | None]  # the conditions, as published
    # A ranked pick isn't one team's slot but "the least favorable of BOS, MIL and POR":
    # the teams, and which of their picks it is (1 = the best). original_team_id is empty then.
    pool_team_ids: Mapped[list[int] | None] = mapped_column(ARRAY(Integer))
    pool_rank: Mapped[int | None]

    __table_args__ = (
        UniqueConstraint("draft_year", "round", "original_team_id"),
        CheckConstraint("round IN (1, 2)", name="round_is_1_or_2"),
        CheckConstraint(
            "(original_team_id IS NULL) = (pool_rank IS NOT NULL) AND (pool_rank IS NULL) = (pool_team_ids IS NULL)",
            name="one_team_or_a_ranked_pool",
        ),
    )


class Injury(Base):
    __tablename__ = "injuries"

    injury_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    nba_player_id: Mapped[int] = mapped_column(ForeignKey("players.nba_player_id"), index=True)
    injury_type: Mapped[str]
    status: Mapped[InjuryStatus] = mapped_column(pg_enum(InjuryStatus, "injury_status"))
    injury_date: Mapped[date | None]  # NULL = not reported (injury reports often omit it)
    expected_return_date: Mapped[date | None]
    actual_return_date: Mapped[date | None]  # NULL = still injured

    __table_args__ = (
        CheckConstraint("expected_return_date >= injury_date", name="return_after_injury"),
    )


class PlayerSeasonStats(Base):
    """One player's stats for one season (from nba_api's advanced stats)."""

    __tablename__ = "player_season_stats"

    # Two-column primary key: one row per (player, season), never two.
    nba_player_id: Mapped[int] = mapped_column(
        ForeignKey("players.nba_player_id"), primary_key=True
    )
    season: Mapped[int] = mapped_column(primary_key=True)  # 2026 means 2026-27
    games_played: Mapped[int]
    minutes_per_game: Mapped[float]
    pie: Mapped[float]  # Player Impact Estimate: share of game production, ~0.10 is average
    usage: Mapped[float]  # share of his team's plays he finishes while on the court, 0.20 is average
    true_shooting: Mapped[float]  # points per shot, counting threes and free throws, ~0.57 is average
    # Defense and on/off. NULL = not measured. See scripts/load_stats.py for how they're worked out.
    deflections: Mapped[float | None]  # passes he gets a hand on, per 36 minutes
    shot_defense: Mapped[float | None]  # points per 36 minutes he saves by making shooters miss
    on_off_defense: Mapped[float | None]  # points per 100 his team's defense is better with him on
    on_off_offense: Mapped[float | None]  # same for its offense

    __table_args__ = (
        CheckConstraint("games_played >= 0", name="games_non_negative"),
        CheckConstraint("minutes_per_game >= 0", name="minutes_non_negative"),
    )


class DataUpdate(Base):
    """When the rosters, contracts and injuries were last updated. Always one row (id 1)."""

    __tablename__ = "data_updates"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=False)
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the latest try
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))  # the latest one that worked
    failed: Mapped[bool] = mapped_column(default=False)  # the latest try didn't work


class AIUsage(Base):
    """How many AI GM calls were made each day."""

    __tablename__ = "ai_usage"

    day: Mapped[date] = mapped_column(primary_key=True)
    calls: Mapped[int]


class VisitorUsage(Base):
    """How many AI GM calls each visitor made each day."""

    __tablename__ = "visitor_usage"

    # Two primary keys: one row per day AND visitor.
    day: Mapped[date] = mapped_column(primary_key=True)
    visitor: Mapped[str] = mapped_column(primary_key=True)  # a scrambled IP address, never the real one
    calls: Mapped[int]


class Save(Base):
    """One playthrough: the team you picked."""

    __tablename__ = "saves"

    save_id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=uuid.uuid4)
    team_id: Mapped[int] = mapped_column(ForeignKey("teams.nba_team_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class Trade(Base):
    """One trade a GM accepted in a save. What moved is in TradeAsset."""

    __tablename__ = "trades"

    trade_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    save_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("saves.save_id"), index=True)
    other_team_id: Mapped[int] = mapped_column(ForeignKey("teams.nba_team_id"))
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())


class TradeAsset(Base):
    """One player or draft pick that changed teams in the trade."""

    __tablename__ = "trade_assets"

    asset_id: Mapped[int] = mapped_column(Identity(always=True), primary_key=True)
    trade_id: Mapped[int] = mapped_column(ForeignKey("trades.trade_id"), index=True)
    # Each row uses one of these and leaves the other empty (see the rule below).
    nba_player_id: Mapped[int | None] = mapped_column(ForeignKey("players.nba_player_id"))
    pick_id: Mapped[int | None] = mapped_column(ForeignKey("draft_picks.pick_id"))
    # A pick's conditions, all NULL for a plain one (see valuation/pick_terms.py).
    protected_top: Mapped[int | None]  # 5 = the sender keeps it if it lands in the top 5 of its round
    swap_pick_id: Mapped[int | None] = mapped_column(ForeignKey("draft_picks.pick_id"))  # the new team's own pick
    pair_pick_id: Mapped[int | None] = mapped_column(ForeignKey("draft_picks.pick_id"))  # the sender's other pick
    pair_better: Mapped[bool | None]  # True = the better of the two is sent, False = the worse
    from_team_id: Mapped[int] = mapped_column(ForeignKey("teams.nba_team_id"))
    to_team_id: Mapped[int] = mapped_column(ForeignKey("teams.nba_team_id"))

    __table_args__ = (
        # Exactly one is empty: if the player is NULL the pick isn't, and the other way round.
        CheckConstraint("(nba_player_id IS NULL) = (pick_id IS NOT NULL)", name="player_or_pick"),
        CheckConstraint("from_team_id <> to_team_id", name="changes_teams"),
    )
