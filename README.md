# NBA Trade GM

Build NBA trades between real teams (injured players allowed) and get a decision
from an AI general manager: accept, decline, or counter, with a plain-English
explanation.

- **Value model** (plain Python): consistent trade values from stats, age,
  contract, injury, and team context (contending vs rebuilding).
- **AI GM** (Claude with tool use): uses the value model as a tool, weighs the
  team's goals, and explains its decision.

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
uv run python -m scripts.check_db
```

## Data sources & credits

- **Teams, rosters, player info, free agents:** [nba_api](https://github.com/swar/nba_api)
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
- **Team directions:** my own judgment, in `data/team_directions.csv`

## Status

- [x] Step 1: database tables (teams, players, contracts, injuries)
- [x] Step 2: load rosters, contracts, injuries, stats
- [ ] Step 3: first value formula (player value and team lens done)
- [ ] Step 4: `POST /trades` endpoint
- [ ] Step 5: React trade builder page
- [ ] Step 6: tests + deploy

## Known limits of the value model

Things the first version gets wrong, to fix later:

- **Defense is only partly measured.** The rating uses deflections, shot defense
  and on/off numbers, picked by how well they predicted the next season. On/off
  also depends on teammates, and players traded mid-season don't get one.
- **Contracts fill in what stats miss.** A player with years left on his deal is
  rated partly by his salary, which helps defenders but also flatters some
  overpaid players.
- **Draft spots are a simplified guess.** They use this season's records, roster
  strength and the new 2027 lottery odds, but rank all 30 teams together instead of
  working out each conference's play-in. Rules after 2029 aren't decided, so the
  same odds are assumed.
- **Counteroffers are small.** The other GM changes at most two things about your
  offer (`backend/app/valuation/counter.py`); it never proposes a new trade.
- **Draft pick prices are judgment.** Simple "best of / worst of" picks can be
  traded, but picks with protections or more complicated conditions (about a
  quarter of them) can't.
- **After a contract ends, only stars keep value.** A team is assumed to have a
  60% chance of keeping its own star. Restricted free agency (which lets teams
  keep players coming off rookie deals) isn't modeled.
- **Salary rules are simplified.** Trades must pass the cap, matching and apron
  rules (`backend/app/valuation/salary_rules.py`), but not minimum-salary
  exceptions, saved trade exceptions, hard caps or roster limits.
- **Injury after-effects are judgment**, guided by studies of NBA players
  (`backend/app/valuation/injury_severity.py`). Only current injuries count: a player
  already back from a torn Achilles is judged by his stats. Severity is read from the
  description, so a vague "Knee" counts as minor unless
  `data/injury_corrections.csv` says what it really is.
- **Missed games are a rough guess.** Everyone is expected to miss some games,
  more with age, but last season's games predict next season's only weakly. The
  return date for a current injury is also just an estimate.
- **Decline after 35 is judgment.** Too few players last that long to measure it.
- **The numbers are starting guesses** (age curve, star premium, team
  weights). Test them against real past trades.
