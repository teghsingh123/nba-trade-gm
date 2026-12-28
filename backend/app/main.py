"""The web API.

Run from the backend folder:  uv run uvicorn app.main:app --reload
Then open http://localhost:8000/docs to try every endpoint in the browser.
"""

import unicodedata
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import date, datetime
from typing import Literal

from fastapi import BackgroundTasks, Depends, FastAPI, HTTPException, Query, Request
from fastapi.middleware.cors import CORSMiddleware
from sqlalchemy import select
from sqlalchemy.orm import Session

from app import data_updates
from app.config import settings
from app.db import SessionLocal
from app.models import Injury, Player, PlayerSeasonStats, Save, Team
from app.player_data import load_players
from app.schemas import (
    CounterOut,
    DataStatusOut,
    FinderRequest,
    FinderResult,
    FreeAgentOut,
    IdeaPlayerOut,
    InjuryOut,
    LineOut,
    PickOut,
    PickTermsIn,
    PlayerSearchOut,
    TradeIdeaOut,
    TradeWhyOut,
    ReasonOut,
    SideWhyOut,
    RosterPlayerOut,
    SaveOut,
    SaveRequest,
    TeamOut,
    TradeRequest,
    PlayerValueOut,
    TeamVerdictOut,
    TradeResult,  
)
from app.saves import load_league, load_league_picks, record_trade
from app.valuation.counter import Offer, find_counter
from app.valuation.explain import Line, explain_needs, explain_pick, explain_player, explain_team
from app.valuation.finder import get_player, pick_packages, shop_player
from app.valuation.injury_severity import severity_of
from app.valuation.pick_terms import own_pick, pair, protect, protection_problem, swap
from app.valuation.picks import PickInputs, stepien_problem
from app.valuation.roster_fit import set_roster_fit
from app.valuation.salary_rules import trade_problems
from app.valuation.skill import CURRENT_SEASON
from app.valuation.team_lens import TeamProfile
from app.valuation.trade import TeamVerdict, judge_trade
from app.valuation.player import PlayerInputs
from app.ai_gm import gm_reply
from app.ai_limit import use_ai_call, use_visitor_call, visitor_id


MAX_IDEAS = 25  # the Trade Finder can find hundreds; send only the fairest

app = FastAPI(title="NBA Trade GM", version="0.1.0")

# CORS: a browser only lets a page call an API on a DIFFERENT address (the React
# page on :5173 calling this API on :8000) if the API says that page is allowed.
# This middleware adds that permission to every response.
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.frontend_origins,
    allow_methods=["GET", "POST"],
    allow_headers=["Content-Type"],
)

def get_session() -> Iterator[Session]:
    """One database session per request, closed when the request is done.

    Endpoints ask for it with `session: Session = Depends(get_session)`.
    FastAPI calls this for them: that's "dependency injection".
    """
    with SessionLocal() as session:
        yield session


def check_save(session: Session, save_id: uuid.UUID | None) -> Save | None:
    """The save, or a 404 if it doesn't exist. No save_id = the real NBA, so None."""
    if save_id is None:
        return None
    save = session.get(Save, save_id)
    if save is None:
        raise HTTPException(status_code=404, detail="That save doesn't exist")
    return save


@app.get("/health")
def health() -> dict:
    """Is the server up? (Hosting platforms call this to check.)"""
    return {"status": "ok"}


@app.get("/data", response_model=DataStatusOut)
def data_status(session: Session = Depends(get_session)):
    """When the rosters, contracts and injuries were last updated."""
    return data_updates.get_status(session, datetime.now().astimezone())


@app.post("/data/update", response_model=DataStatusOut, status_code=202)
def update_data(background: BackgroundTasks, session: Session = Depends(get_session)):
    """Start updating the data. It answers right away: ask GET /data when it's done."""
    now = datetime.now().astimezone()
    if not data_updates.start(session, now):
        raise HTTPException(status_code=429, detail="The data was updated less than an hour ago. Try again later.")
    background.add_task(data_updates.run_update)
    return data_updates.get_status(session, now)


@app.get("/teams", response_model=list[TeamOut])
def list_teams(session: Session = Depends(get_session)):
    """All 30 teams, with their direction."""
    teams = session.scalars(select(Team).order_by(Team.abbreviation))
    return [
        TeamOut(nba_team_id=t.nba_team_id, abbreviation=t.abbreviation, city=t.city, nickname=t.nickname, direction=t.direction.value)
        for t in teams
    ]


def open_injuries(session: Session) -> dict[int, Injury]:
    """Current injuries (no actual return date yet), keyed by nba_player_id."""
    return {
        i.nba_player_id: i
        for i in session.scalars(select(Injury).where(Injury.actual_return_date.is_(None)))
    }


def to_roster_player(p: Player, inputs: PlayerInputs, injury: Injury | None) -> RosterPlayerOut:
    """One database player as JSON. Shared by the roster and the player search."""
    return RosterPlayerOut(
        nba_player_id=p.nba_player_id,
        name=p.name,
        position=p.position,
        age=inputs.age,
        salary_this_season=inputs.salaries.get(CURRENT_SEASON),
        contract_years_left=len(inputs.salaries),
        injury=InjuryOut(
            injury_type=injury.injury_type,
            severity=severity_of(injury.injury_type).value,
            status=injury.status.value,
            expected_return_date=injury.expected_return_date,
        ) if injury else None,
    )


@app.get("/teams/{abbreviation}/roster", response_model=list[RosterPlayerOut])
def team_roster(abbreviation: str, save_id: uuid.UUID | None = None, session: Session = Depends(get_session)):
    """One team's players, with contract and injury, for building a trade."""
    check_save(session, save_id)
    team = session.scalar(select(Team).where(Team.abbreviation == abbreviation.upper()))
    if team is None:
        raise HTTPException(status_code=404, detail=f"Unknown team: {abbreviation}")

    inputs, _ = load_league(session, date.today(), save_id)
    injuries = open_injuries(session)
    on_team = [pid for pid, p in inputs.items() if p.nba_team_id == team.nba_team_id]
    players = session.scalars(select(Player).where(Player.nba_player_id.in_(on_team)).order_by(Player.name))

    return [
        to_roster_player(p, inputs[p.nba_player_id], injuries.get(p.nba_player_id))
        for p in players
    ]


def to_pick_out(p: PickInputs) -> PickOut:
    return PickOut(
        pick_id=p.pick_id,
        draft_year=p.draft_year,
        round=p.round,
        origin=p.origin,
        name=p.name,
        tradable=p.tradable,
        note=p.note,
        protected_top=p.protected_top,
        swap=p.swap_pick_id is not None,
        pair_pick_id=p.pair_pick_id,
        pair_better=p.pair_better,
    )


@app.get("/teams/{abbreviation}/picks", response_model=list[PickOut])
def team_picks(abbreviation: str, save_id: uuid.UUID | None = None, session: Session = Depends(get_session)):
    """The future draft picks one team owns, soonest first."""
    check_save(session, save_id)
    players, teams = load_league(session, date.today(), save_id)
    team_id = next((tid for tid, t in teams.items() if t.abbreviation == abbreviation.upper()), None)
    if team_id is None:
        raise HTTPException(status_code=404, detail=f"Unknown team: {abbreviation}")
    picks = load_league_picks(session, players, teams, save_id)
    return [to_pick_out(p) for p in picks.values() if p.owner_team_id == team_id]


def to_players_out(group: list[PlayerInputs]) -> list[IdeaPlayerOut]:
    return [
        IdeaPlayerOut(nba_player_id=p.nba_player_id, name=p.name, salary_this_season=p.salaries.get(CURRENT_SEASON))
        for p in group
    ]


def plain_text(text: str) -> str:
    """Lowercase with the accents removed, so "doncic" finds "Dončić".

    NFKD splits an accented letter into the letter plus a separate accent mark;
    then we drop the marks.
    """
    split = unicodedata.normalize("NFKD", text)
    return "".join(c for c in split if not unicodedata.combining(c)).lower()


@app.get("/players", response_model=list[PlayerSearchOut])
def search_players(
    name: str = "",
    position: Literal["G", "F", "C"] | None = None,
    max_age: int | None = Query(default=None, ge=0),
    max_salary: int | None = Query(default=None, ge=0),
    healthy_only: bool = False,
    save_id: uuid.UUID | None = None,
    session: Session = Depends(get_session),
):
    """Players on any team that match every filter given, highest salary first.

    The filters are query parameters: /players?position=C&max_age=25
    A max_salary leaves out players with no contract in our data, because we
    can't tell what they cost.
    """
    check_save(session, save_id)
    inputs, teams = load_league(session, date.today(), save_id)
    injuries = open_injuries(session)
    wanted_name = plain_text(name.strip())

    found = []
    for p in session.scalars(select(Player)):
        team_id = inputs[p.nba_player_id].nba_team_id
        if team_id is None:  # free agents have their own page
            continue
        player = to_roster_player(p, inputs[p.nba_player_id], injuries.get(p.nba_player_id))
        salary = player.salary_this_season

        if wanted_name not in plain_text(p.name):
            continue
        if position is not None and position not in p.position.split("-"):  # "G-F" counts as both
            continue
        if max_age is not None and player.age > max_age:
            continue
        if max_salary is not None and (salary is None or salary > max_salary):
            continue
        if healthy_only and player.injury is not None:
            continue
        found.append(PlayerSearchOut(**player.model_dump(), team=teams[team_id].abbreviation))

    # Highest salary first (no contract counts as 0), then by name.
    return sorted(found, key=lambda x: (-(x.salary_this_season or 0), x.name))


@app.get("/free-agents", response_model=list[FreeAgentOut])
def list_free_agents(session: Session = Depends(get_session)):
    """Players on no team, with their latest season's playing time, most minutes first."""
    inputs = load_players(session, date.today())
    rows = session.execute(
        select(Player, PlayerSeasonStats)
        .join(PlayerSeasonStats, Player.nba_player_id == PlayerSeasonStats.nba_player_id)
        .where(Player.nba_team_id.is_(None))
        .order_by(PlayerSeasonStats.season)
    )
    # One row per season comes back, oldest first, so a later season replaces an earlier one.
    latest = {p.nba_player_id: (p, stats) for p, stats in rows}

    free_agents = [
        FreeAgentOut(
            nba_player_id=p.nba_player_id,
            name=p.name,
            position=p.position,
            age=inputs[p.nba_player_id].age,
            last_season=stats.season,
            games_played=stats.games_played,
            minutes_per_game=stats.minutes_per_game,
        )
        for p, stats in latest.values()
    ]
    return sorted(free_agents, key=lambda f: f.games_played * f.minutes_per_game, reverse=True)


@app.post("/trade-finder", response_model=FinderResult)
def trade_finder(request: FinderRequest, session: Session = Depends(get_session)):
    """Trades the other team's GM would accept and the NBA would allow, fairest first.

    Ask for another team's player: which of your players would they take?
    Ask for your own player: what's the fairest offer from each team?
    with_players adds more players from the same team to the deal.
    """
    check_save(session, request.save_id)
    today = date.today()
    players, teams = load_league(session, today, request.save_id)
    set_roster_fit(players, teams)

    my_id = next((tid for tid, t in teams.items() if t.abbreviation == request.team.upper()), None)
    if my_id is None:
        raise HTTPException(status_code=404, detail=f"Unknown team: {request.team}")
    wanted: list[PlayerInputs] = []
    for player_id in dict.fromkeys([request.player_id, *request.with_players]):  # each one once
        player = players.get(player_id)
        if player is None:
            raise HTTPException(status_code=404, detail=f"No player with id {player_id}")
        if player.nba_team_id is None:
            raise HTTPException(status_code=400, detail=f"{player.name} is a free agent, so there is no team to trade with")
        wanted.append(player)
    their_team_id = wanted[0].nba_team_id
    if any(p.nba_team_id != their_team_id for p in wanted):
        raise HTTPException(status_code=400, detail="Players in one package have to be on the same team")

    rosters: dict[int, list[PlayerInputs]] = {tid: [] for tid in teams}
    for p in players.values():
        if p.nba_team_id is not None:
            rosters[p.nba_team_id].append(p)

    league_picks = list(load_league_picks(session, players, teams, request.save_id).values()) if request.use_picks else []

    def packages_with(other_id: int):
        """(what I could add, what they could add) when trading with this team."""
        me, other = teams[my_id], teams[other_id]
        my_picks = [p for p in league_picks if p.owner_team_id == my_id]
        their_picks = [p for p in league_picks if p.owner_team_id == other_id]
        return (
            pick_packages(me, other, my_picks, league_picks, their_picks, request.use_conditions),
            pick_packages(other, me, their_picks, league_picks, my_picks, request.use_conditions),
        )

    if their_team_id == my_id:
        others = [(team, rosters[tid]) for tid, team in teams.items() if tid != my_id]
        packages = {team.abbreviation: packages_with(tid) for tid, team in teams.items() if tid != my_id}
        ideas = shop_player(teams[my_id], wanted, others, request.max_players, today, packages) # type: ignore
    else:
        offerable = [p for p in rosters[my_id] if p.nba_player_id not in request.keep]
        other = teams[their_team_id]
        mine, theirs = packages_with(their_team_id)
        ideas = get_player(teams[my_id], offerable, other, wanted, request.max_players, today, mine, theirs)

    return FinderResult(
        total=len(ideas),
        ideas=[
            TradeIdeaOut(
                other_team=idea.other_team,
                you_send=to_players_out(idea.you_send),
                you_get=to_players_out(idea.you_get),
                you_send_picks=[to_pick_out(p) for p in idea.you_send_picks],
                you_get_picks=[to_pick_out(p) for p in idea.you_get_picks],
                your_net=round(idea.your_net),
                their_net=round(idea.their_net),
                good_for_you=idea.good_for_you,
            )
            for idea in ideas[:MAX_IDEAS]
        ],
    )


def visitor_ip(request: Request) -> str:
    """The visitor's IP address (see client_ip_header in app/config.py)."""
    if settings.client_ip_header and (ip := request.headers.get(settings.client_ip_header)):
        return ip
    return request.client.host if request.client else "unknown"


def may_use_ai(session: Session, request: Request, today: date) -> bool:
    """Is there an AI call left for this visitor, and for the site? Counts one if so.

    The visitor goes first, so someone over their own limit can't use up the site's.
    """
    if not settings.ai_gm_enabled:
        return False
    visitor = visitor_id(visitor_ip(request), today, settings.visitor_secret)
    return use_visitor_call(session, today, visitor, settings.ai_visitor_limit) and use_ai_call(
        session, today, settings.ai_daily_limit
    )


@dataclass
class CheckedTrade:
    """A trade that passed every check, with everything needed to judge it."""

    save: Save | None
    players: dict[int, PlayerInputs]
    league_picks: list[PickInputs]
    a_id: int
    team_a: TeamProfile
    a_sends: list[PlayerInputs]
    a_picks: list[PickInputs]
    b_id: int
    team_b: TeamProfile
    b_sends: list[PlayerInputs]
    b_picks: list[PickInputs]


TeamPicks = tuple[int, str, list[PickInputs]]  # a team's id, abbreviation and the picks it sends


def add_pick_terms(
    terms: list[PickTermsIn], league_picks: list[PickInputs], side_a: TeamPicks, side_b: TeamPicks
) -> tuple[list[PickInputs], list[PickInputs]]:
    """Both sides' picks again, with the conditions asked for. A bad one is a 400."""
    wanted = {t.pick_id: t for t in terms if t.count}
    sent = {p.pick_id for _, _, picks in (side_a, side_b) for p in picks}
    if len(wanted) < sum(t.count > 0 for t in terms):
        raise HTTPException(status_code=400, detail="A pick has two sets of conditions")
    if not wanted.keys() <= sent:
        raise HTTPException(status_code=400, detail="There are conditions on a pick that isn't in the trade")
    used: set[int] = set()  # the other picks that swaps and pairs already involve
    by_id = {p.pick_id: p for p in league_picks}

    def with_terms(pick: PickInputs, getter_id: int, getter: str) -> PickInputs:
        term = wanted.get(pick.pick_id)
        if term is None:
            return pick
        if term.count > 1:
            raise HTTPException(status_code=400, detail=f"The {pick.name} can only have one condition")
        if term.pair_pick_id is not None:
            other = by_id.get(term.pair_pick_id)
            if other is None or other.pick_id in sent | used or not other.tradable:
                raise HTTPException(status_code=400, detail=f"The other pick for the {pick.name} isn't free to use")
            if (other.owner_team_id, other.draft_year, other.round) != (pick.owner_team_id, pick.draft_year, pick.round):
                raise HTTPException(
                    status_code=400, detail="Better or worse of two only works for picks one team has in the same round"
                )
            used.add(other.pick_id)
            return pair(pick, other, term.pair_better)
        if term.protected_top is not None:
            problem = protection_problem(term.protected_top, pick.round)
            if problem:
                raise HTTPException(status_code=400, detail=problem)
            return protect(pick, term.protected_top)
        own = own_pick(league_picks, getter_id, getter, pick.draft_year, pick.round)
        if own is None or own.pick_id in sent | used:
            raise HTTPException(
                status_code=400,
                detail=f"{getter} doesn't have its own {pick.draft_year} {'first' if pick.round == 1 else 'second'} free to swap",
            )
        used.add(own.pick_id)
        return swap(pick, own, getter)

    (a_id, a_abbr, a_picks), (b_id, b_abbr, b_picks) = side_a, side_b
    return [with_terms(p, b_id, b_abbr) for p in a_picks], [with_terms(p, a_id, a_abbr) for p in b_picks]


def check_trade(trade: TradeRequest, session: Session, today: date) -> CheckedTrade:
    """Look up everything in a trade, or stop with an error that says what's wrong with it."""
    save = check_save(session, trade.save_id)
    if trade.complete and save is None:
        raise HTTPException(status_code=400, detail="Only a trade in a save can be completed")
    players, teams = load_league(session, today, trade.save_id)
    set_roster_fit(players, teams)
    picks = load_league_picks(session, players, teams, trade.save_id)
    teams_by_abbreviation = {t.abbreviation: (tid, t) for tid, t in teams.items()}

    # team checks

    a_abbr = trade.team_a.upper()
    b_abbr = trade.team_b.upper()

    if a_abbr == b_abbr:
        raise HTTPException(status_code=400, detail="A team can't trade with itself")

    #empty trade check
    if not (trade.team_a_sends or trade.team_b_sends or trade.team_a_picks or trade.team_b_picks):
        raise HTTPException(status_code=400, detail="A trade cannot be empty")

    for abbr in (a_abbr, b_abbr):
        if abbr not in teams_by_abbreviation:
            raise HTTPException(status_code=404, detail=str(abbr) + " is not a valid team name")

    # player checks

    #helper function to check players and compile a list of PlayerValueOut
    def pick_players(ids: list[int], team_id: int, abbr: str) -> list[PlayerInputs]:

        sends = []

        seen = set()

        for pid in ids:
            if pid not in players:
                raise HTTPException(status_code=400, detail="No player with id " + str(pid))

            p = players[pid]

            if pid in seen:
                raise HTTPException(status_code=400, detail=f"{p.name} is listed twice")
            seen.add(pid)

            if p.nba_team_id != team_id:
                raise HTTPException(status_code=400, detail=f"{p.name} is not on {abbr}")

            sends.append(p)

        return sends

    a_id, team_a = teams_by_abbreviation[a_abbr]
    b_id, team_b = teams_by_abbreviation[b_abbr]

    # team A is always you, so it has to be the save's team
    if save is not None and save.team_id != a_id:
        raise HTTPException(status_code=400, detail=f"This save isn't playing as {a_abbr}")

    a_sends = pick_players(trade.team_a_sends, a_id, a_abbr)
    b_sends = pick_players(trade.team_b_sends, b_id, b_abbr)

    # the same checks for draft picks
    def pick_picks(ids: list[int], team_id: int, abbr: str) -> list[PickInputs]:
        if len(ids) != len(set(ids)):
            raise HTTPException(status_code=400, detail="A draft pick is listed twice")
        sends = []
        for pick_id in ids:
            pick = picks.get(pick_id)
            if pick is None:
                raise HTTPException(status_code=400, detail=f"No draft pick with id {pick_id}")
            if pick.owner_team_id != team_id:
                raise HTTPException(status_code=400, detail=f"The {pick.name} doesn't belong to {abbr}")
            if not pick.tradable:
                raise HTTPException(status_code=400, detail=f"The {pick.name} has conditions on it, so it can't be traded here")
            sends.append(pick)
        return sends

    a_picks = pick_picks(trade.team_a_picks, a_id, a_abbr)
    b_picks = pick_picks(trade.team_b_picks, b_id, b_abbr)

    league_picks = list(picks.values())
    a_picks, b_picks = add_pick_terms(trade.pick_terms, league_picks, (a_id, a_abbr, a_picks), (b_id, b_abbr, b_picks))

    # League rules come before either GM's opinion: an illegal trade is never judged.
    problems = trade_problems(team_a, a_sends, team_b, b_sends)
    for abbr, sends, gets in ((a_abbr, a_picks, b_picks), (b_abbr, b_picks, a_picks)):
        problem = stepien_problem(abbr, league_picks, sends, gets)
        if problem:
            problems.append(problem)
    if problems:
        raise HTTPException(status_code=400, detail="The NBA wouldn't allow this trade. " + " ".join(problems))

    return CheckedTrade(save, players, league_picks, a_id, team_a, a_sends, a_picks, b_id, team_b, b_sends, b_picks)


@app.post("/trades/explain", response_model=TradeWhyOut)
def explain_trade(trade: TradeRequest, session: Session = Depends(get_session)):
    """Why both teams value this trade the way they do. Never calls the AI and never saves anything."""
    today = date.today()
    t = check_trade(trade, session, today)
    verdicts = judge_trade(t.team_a, t.a_sends, t.team_b, t.b_sends, today, t.a_picks, t.b_picks)

    def lines_out(lines: list[Line]) -> list[LineOut]:
        return [LineOut(label=line.label, amount=round(line.amount)) for line in lines]

    def reasons(
        team: TeamProfile, sent: list[PlayerInputs], picks: list[PickInputs], giving: bool = False
    ) -> list[ReasonOut]:
        found = [explain_player(p, team, today) for p in sent] + [explain_pick(p, team, giving) for p in picks]
        return [ReasonOut(name=r.name, value=round(r.value), lines=lines_out(r.lines), facts=r.facts) for r in found]

    def side(team: TeamProfile, verdict: TeamVerdict, gets: tuple, gives: tuple) -> SideWhyOut:
        return SideWhyOut(
            team=team.abbreviation,
            about=explain_team(team),
            gets=reasons(team, *gets),
            gives=reasons(team, *gives, giving=True),
            net=round(verdict.net),
            needs=round(verdict.needs),
            needs_lines=lines_out(explain_needs(verdict, gives[0])),
            accepts=verdict.accepts,
        )

    from_a, from_b = (t.a_sends, t.a_picks), (t.b_sends, t.b_picks)
    return TradeWhyOut(
        team_a=side(t.team_a, verdicts[0], gets=from_b, gives=from_a),
        team_b=side(t.team_b, verdicts[1], gets=from_a, gives=from_b),
    )


@app.post("/trades", response_model=TradeResult)
def create_trade_request(
    trade: TradeRequest, request: Request, session: Session = Depends(get_session)
) -> TradeResult:
    today = date.today()
    t = check_trade(trade, session, today)
    save, players, league_picks = t.save, t.players, t.league_picks
    a_id, team_a, a_sends, a_picks = t.a_id, t.team_a, t.a_sends, t.a_picks
    b_id, team_b, b_sends, b_picks = t.b_id, t.team_b, t.b_sends, t.b_picks

    #helper function to turn one TeamVerdict into one TeamVerdictOut
    def to_out(verdict:TeamVerdict) -> TeamVerdictOut:
        return TeamVerdictOut(
            team=verdict.team,
            gets=[PlayerValueOut(name=pv.name, value=round(pv.value)) for pv in verdict.gets],
            gives=[PlayerValueOut(name=pv.name, value=round(pv.value)) for pv in verdict.gives],
            net=round(verdict.net),
            accepts=verdict.accepts
        )

    verdict_a, verdict_b = judge_trade(team_a, a_sends, team_b, b_sends, today, a_picks, b_picks)
    
    # They said no: is there a small change that would make it a yes?
    counter = None
    if not verdict_b.accepts:
        roster_a = [p for p in players.values() if p.nba_team_id == a_id]
        # already promised to a swap or a pair in this trade
        promised = {p.swap_pick_id for p in b_picks} | {p.pair_pick_id for p in a_picks}
        free_picks_a = [
            p for p in league_picks if p.owner_team_id == a_id and p.tradable and p.pick_id not in promised
        ]
        offer = Offer(a_sends, b_sends, a_picks, b_picks)
        counter = find_counter(team_a, roster_a, team_b, offer, league_picks, free_picks_a, today)

    # Completing a trade they already said yes to needs no new speech, so don't pay for one.
    ai_allowed = not trade.complete and may_use_ai(session, request, today)
    reply = gm_reply(team_b, verdict_b, a_sends + b_sends, today, counter, ai_allowed)

    # Their GM is asked again here: the browser saying "they accepted" isn't proof.
    saved = trade.complete and save is not None and verdict_b.accepts
    if saved:
        record_trade(session, save.save_id, a_id, b_id, a_sends + a_picks, b_sends + b_picks) #type: ignore

    return TradeResult(
        team_a=to_out(verdict_a),
        team_b=to_out(verdict_b),
        gm_message=reply.message,
        gm_source=reply.source,
        counter=CounterOut(
            team_a_sends=to_players_out(counter.offer.you_send),
            team_b_sends=to_players_out(counter.offer.they_send),
            team_a_picks=[to_pick_out(p) for p in counter.offer.your_picks],
            team_b_picks=[to_pick_out(p) for p in counter.offer.their_picks],
            team_a_net=round(counter.your_net),
            team_b_net=round(counter.their_net),
        ) if counter else None,
        saved=saved,
    )


@app.post("/saves", response_model=SaveOut, status_code=201)
def create_save(request: SaveRequest, session: Session = Depends(get_session)):
    """Start a new save. 201 means "created", instead of the usual 200 "ok"."""
    team = session.scalar(select(Team).where(Team.abbreviation == request.team.upper()))
    if team is None:
        raise HTTPException(status_code=404, detail=f"Unknown team: {request.team}")

    save = Save(team_id=team.nba_team_id)
    session.add(save)
    session.commit()  # without this, Postgres would throw the new row away
    return SaveOut(save_id=save.save_id, team=team.abbreviation)
