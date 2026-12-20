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

- **Teams, rosters, player info:** [nba_api](https://github.com/swar/nba_api)
- **Contracts:** courtesy of [cap-lab](https://github.com/lblommesteyn/cap-lab)
  by lblommesteyn, compiled from [Basketball-Reference](https://www.basketball-reference.com/contracts/players.html).
  Downloaded at run time and not redistributed in this repo.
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

- **PIE is lopsided.** It underrates high-scoring guards and wings (Mitchell,
  Booker) and overrates rebounders (Duren). Blend in a scoring stat such as
  true shooting % with usage.
- **No team control after rookie contracts.** A player counts as gone once his
  contract ends, but teams keep young players through restricted free agency.
  So rebuilding teams undervalue young players on rookie deals.
- **No scarcity for young stars.** The model assumes any fairly paid player
  could be replaced at a fair price, so a 24-year-old near-All-Star on a max
  extension (Chet Holmgren) shows little value: even a rebuilding team
  declines him for free.
- **Injury type is ignored.** A torn Achilles at 30 returns at full skill.
- **Healthy players are assumed to play every game.** Availability only counts
  days on the injury report, so Jimmy Butler (38 of 82 games in 2025-26) and
  Stephen Curry (43) look like 82-game players once healthy, which flatters
  older, injury-prone stars. Scale availability by each player's recent
  games-played rate (`games_played` is already in `player_season_stats`).
  The expected return date is also only an estimate from the injury report.
- **The age curve stops at 34**, so a 40-year-old declines like a 34-year-old.
- **The numbers are starting guesses** (age curve, star premium, team
  weights). Test them against real past trades.
