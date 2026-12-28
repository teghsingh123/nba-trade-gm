# NBA Trade GM

Build NBA trades between real teams (injured players allowed) and get a decision
from an AI general manager: accept, decline, or counter, with a plain-English
explanation.

- **The value model decides** (plain Python). It prices every player and draft pick
  for each team from stats, age, contract, injury and the team's direction
  (contending, rebuilding...), so the same trade always gets the same answer.
- **Claude explains.** The AI GM gets the decision, looks up players with a tool, and
  answers like a real GM. Without an API key, a plain template answers instead.

## What it does

- **Propose a trade** of players and draft picks. Illegal trades are blocked by the
  salary cap, salary matching and Stepien rules, or if a player just signed or was just traded.
- **Counteroffers:** when the other GM says no, it asks for a small change that would
  make it a yes, if there is one.
- **Pick conditions:** send a pick outright, protected, as swap rights, or as the better or worse of two.
- **Why?:** opens up any trade and shows the pieces behind each value. It's plain code, so it needs no AI.
- **Trade Finder:** trades the other team would accept, for players you want or players
  you're shopping, up to 4 in one deal. To save every player's trades to one text file, run
  `uv run python -m scripts.all_trades` from `backend`.
- **Player Finder, free agents and league pages** to browse all 30 teams.

## Stack

FastAPI · Pydantic · Postgres · SQLAlchemy/Alembic · React + TypeScript (Vite) ·
Claude API · pytest

## Local setup (Windows / PowerShell)

Requirements: [uv](https://docs.astral.sh/uv/), Docker Desktop, Node 20+.

```powershell
copy .env.example .env          # then edit the password
docker compose up -d            # start Postgres
cd backend
uv sync                         # install Python packages
uv run alembic upgrade head     # create/update the database tables
```

Load the data, still in `backend`. The order matters, and stats run twice so that free
agents get theirs. The first run downloads a lot from the NBA's site, so it's slow:

```powershell
uv run python -m scripts.load_teams
uv run python -m scripts.load_players
uv run python -m scripts.load_contracts
uv run python -m scripts.load_stats
uv run python -m scripts.load_free_agents
uv run python -m scripts.load_stats
uv run python -m scripts.load_draft
uv run python -m scripts.load_standings
uv run python -m scripts.load_picks
uv run python -m scripts.load_injuries
uv run python -m scripts.load_directions
```

Start the API (in `backend`):

```powershell
uv run uvicorn app.main:app --reload
```

Start the site (in `frontend`, in a second terminal), then open http://localhost:5173:

```powershell
npm install
npm run dev
```

For the AI GM's own words, put an `ANTHROPIC_API_KEY` in `.env`. Each proposed trade
then makes a small paid call to Claude, up to 10 a day for each visitor and 50 for the site.

## Tests

In `backend`:

```powershell
uv run pytest
```

They never call Claude. The API tests use the real database, and skip themselves if it
isn't running.

## Data sources & credits

- **Teams, rosters, player info, free agents, draft history:** [nba_api](https://github.com/swar/nba_api)
- **Contracts:** courtesy of [cap-lab](https://github.com/lblommesteyn/cap-lab)
  by lblommesteyn, compiled from [Basketball-Reference](https://www.basketball-reference.com/contracts/players.html).
  Downloaded at run time and not redistributed in this repo.
- **Value model ideas:** resale value, counting salary at less than full price, and ranking
  trades by balance were inspired by cap-lab's write-ups (no code copied)
- **Draft picks:** also from cap-lab, compiled from [SalarySwish](https://www.salaryswish.com/draft/2027),
  with the same rule: downloaded at run time, not redistributed
- **Injuries:** [ESPN](https://www.espn.com/nba/injuries), downloaded at run time and not
  redistributed, plus my own corrections in `data/injury_corrections.csv`. They change daily;
  refresh with `uv run python -m scripts.load_injuries` from `backend`
- **Team directions:** worked out from each team's record, roster and age (`app/valuation/direction.py`).
  The cutoffs are my own judgment

## Next

- [ ] Run the tests on every push (GitHub Actions)
- [ ] Deploy
- [ ] Backtest the value model against real past trades

## Known limits of the value model

Things it gets wrong or leaves out:

- **Defense is only partly measured.** The rating uses deflections, shot defense
  and on/off numbers, picked by how well they predicted the next season. On/off
  also depends on teammates, and players traded mid-season don't get one.
- **Rookies are a guess.** In a player's first two seasons, his draft spot fills in for
  the games he hasn't played. That was tuned on only 150 player-seasons.
- **Contracts fill in what stats miss.** A player with years left on his deal is
  rated partly by his salary, which helps defenders but also flatters some
  overpaid players. Cheap veterans who play under 30 minutes are marked down,
  because teams don't pay star prices for them. So are free agents who signed since the summer
  (everyone could have had them at that price) and, by less, players who just signed an extension
  and second-round picks from their third season on.
- **Positions are only guard, forward and center.** A player is worth less to a team
  that's already deep at his position, but the model can't tell a point guard from a
  shooting guard. Two guards arriving in one trade are each judged as if they came alone.
- **GMs pay less for players who are always hurt.** A rotation player who played under 70% of games
  over the last six seasons is marked down. That's judgment about what GMs will pay: older
  injuries barely helped predict missed games. It can't tell an injury from a suspension.
- **GMs want extra to give up the best player in a trade.** How much is judgment: half the gap
  between him and the best single thing they get back. For a player 24 or younger, only another player counts,
  because a pick is just a chance at someone like him. For a star under 33, only another star counts.
- **Extra players cost a little.** A team wants $2M more for each player it takes back beyond the number it sends,
  because they need roster spots and minutes. The size is judgment.
- **Bad contracts have a going rate.** A team never pays much more to lose one than other teams would ask to take it.
- **Loyalty is one simple rule.** A team never counts a player it has had for 8 years or more as less than $0, so it
  won't pay to lose him, as long as he plays 20 minutes a night. Chemistry isn't counted: two-man synergy mostly didn't last from one season to the next.
- **Old seasons are aged to today.** A season at 35 says less about a player who is now 37. This predicted the next
  season better in all six years it was checked on, but by a small amount.
- **Later picks assume the same rosters, just older.** Nobody knows who will leave or arrive, so an old team's far-off
  picks are worth more, and that's a guess.
- **Giving a pick costs more than getting one is worth.** A GM may not care about a 2033 pick, but he won't
  give it away for less than its price.
- **Partly guaranteed contracts are added by hand** in `data/contract_guarantees.csv`, because the salary
  source doesn't list them. Only Kristaps Porziņģis is in there so far.
- **A protected pick gets one try.** If it lands in the protected range, the other team gets nothing, while
  real trades often try again the next year. The Trade Finder only uses a condition when no plain pick works or it saves $5M or more.
- **Trade exceptions aren't counted.** Some trades the site blocks could be legal with one.
- **Two prices are judgment.** Players 23 and younger keep their full trade price with every team, and a
  draft pick loses 8% for each year of waiting.
- **GMs want extra to move someone they just committed to.** That's a player they drafted this year, or
  signed, extended or traded for since the summer at $10M+ a year. They want one more year of his
  salary, which is judgment. Extensions are only spotted for players finishing their rookie deals.
- **Draft spots are a simplified guess.** They use this season's records, roster
  strength and the new 2027 lottery odds, but rank all 30 teams together instead of
  working out each conference's play-in. Rules after 2029 aren't decided, so the
  same odds are assumed.
- **Counteroffers are small.** The other GM changes at most two things about your
  offer (`backend/app/valuation/counter.py`); it never proposes a new trade.
- **Draft pick prices are rough.** They're set to match what the last two draft classes
  are worth now, which is only 60 players. Simple "best of / worst of" picks can be
  traded, but picks with protections or more complicated conditions (about a
  quarter of them) can't.
- **After a contract ends, only stars and rookie-deal players keep value.** A team is
  assumed to have a 60% chance of keeping its own star. First-round picks become
  restricted free agents, so 20% of their play over the next four seasons counts.
  The 20% is judgment, and second-round picks aren't covered.
- **Salary rules are simplified.** Trades must pass the cap, matching and apron
  rules (`backend/app/valuation/salary_rules.py`), but not minimum-salary
  exceptions, saved trade exceptions, hard caps or roster limits.
- **Trade dates:** players who just signed can't be traded yet, and players just traded for can't have their
  salary combined yet. Players who re-signed or extended with their own team since the summer are
  added by hand in `data/new_deals.csv`, from Hoops Rumors' trackers and its lists of
  [trade dates](https://www.hoopsrumors.com/2026/11/special-trade-eligibility-dates-for-2026-27.html).
- **New rookie extensions are hard to trade.** Until one starts, the player counts as his small salary
  for the team sending him, but as the average of the whole deal for the team getting him.
- **Injury after-effects are judgment**, guided by studies of NBA players
  (`backend/app/valuation/injury_severity.py`). Only current injuries count: a player
  already back from a torn Achilles is judged by his stats. Severity is read from the
  description, so a vague "Knee" counts as minor unless
  `data/injury_corrections.csv` says what it really is.
- **Missed games are a rough guess.** Everyone is expected to miss some games,
  more with age, but last season's games predict next season's only weakly. The
  return date for a current injury is also just an estimate.
- **Decline after 35 is judgment.** Too few players last that long to measure it.
- **So is the risk in long contracts for older players.** Each future season at 32 or older
  counts 10% less for every such year ahead, because GMs don't pay full price for it.
- **The numbers are starting guesses** (age curve, star premium, team
  weights). Test them against real past trades.
