--Snapshot of my original database design

-- Hand-written schema design for the four core tables.
-- Reference only: backend/app/models.py is the source of truth, and Alembic
-- migrations create the real tables.
--
-- Conventions:
--   * Team and player ids are nba_api's ids, not auto-numbered.
--   * contracts: one row per player per season; season = 2026 means 2026-27.
--   * injuries: one row per injury; actual_return_date NULL = still injured.

CREATE TYPE team_direction AS ENUM ('contending', 'rebuilding', 'selling');

CREATE TABLE teams
(
    nba_team_id INTEGER PRIMARY KEY,
    abbreviation VARCHAR(3) NOT NULL UNIQUE,
    city TEXT NOT NULL,
    nickname TEXT NOT NULL,
    direction team_direction NOT NULL
);

CREATE TABLE players
(
    nba_player_id INTEGER PRIMARY KEY,
    nba_team_id INTEGER,
    name TEXT NOT NULL,
    birth_date DATE,
    FOREIGN KEY (nba_team_id) REFERENCES teams(nba_team_id)
);

CREATE INDEX idx_players_team ON players(nba_team_id);

CREATE TYPE contract_option AS ENUM ('player', 'team', 'early_termination');

CREATE TABLE contracts
(
    contract_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nba_player_id INTEGER NOT NULL REFERENCES players(nba_player_id),
    season INTEGER NOT NULL,
    salary BIGINT NOT NULL CHECK (salary >= 0),
    option_type contract_option,
    UNIQUE (nba_player_id, season)
);

CREATE TYPE injury_status AS ENUM ('out', 'doubtful', 'questionable', 'day_to_day', 'out_for_season');

CREATE TABLE injuries
(
    injury_id INTEGER GENERATED ALWAYS AS IDENTITY PRIMARY KEY,
    nba_player_id INTEGER NOT NULL REFERENCES players(nba_player_id),
    injury_type TEXT NOT NULL,
    status injury_status NOT NULL,
    injury_date DATE NOT NULL,
    expected_return_date DATE,
    actual_return_date DATE,
    CHECK (expected_return_date >= injury_date)
);

CREATE INDEX idx_injuries_player ON injuries(nba_player_id);
