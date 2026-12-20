// Talking to the backend API.
//
// The types below describe the JSON the API sends and receives. They mirror the
// Pydantic models in backend/app/schemas.py, field for field. TypeScript checks
// your code against them as you type: misspell `abbreviation` or treat `age` as
// text and the editor underlines it before you ever run the page.
//
// `type X = { ... }` names a shape. `number | null` means "a number, or null".
// `"ai" | "fallback"` means "exactly one of these two strings" (like Literal in Python).

export type Team = {
  nba_team_id: number
  abbreviation: string
  city: string
  nickname: string
  direction: string
}

export type Injury = {
  injury_type: string
  status: string
  expected_return_date: string | null // a date as text, "2027-01-15"
}

export type RosterPlayer = {
  nba_player_id: number
  name: string
  position: string
  age: number
  salary_this_season: number | null // null = no contract in our data
  contract_years_left: number
  injury: Injury | null // null = healthy
}

export type TradeRequest = {
  team_a: string
  team_a_sends: number[] // nba_player_ids; [] = nothing
  team_b: string
  team_b_sends: number[]
}

export type PlayerValue = {
  name: string
  value: number // whole dollars
}

export type TeamVerdict = {
  team: string
  gets: PlayerValue[]
  gives: PlayerValue[]
  net: number
  accepts: boolean
}

export type TradeResult = {
  team_a: TeamVerdict
  team_b: TeamVerdict
  gm_message: string
  gm_source: "ai" | "fallback"
}

// Where the API lives. In development that's uvicorn on port 8000; when you
// deploy, set VITE_API_URL to the real address (Vite reads VITE_* variables
// from the environment at build time).
const API_URL: string = import.meta.env.VITE_API_URL ?? "http://localhost:8000"

/** An error the API sent back on purpose, with its message (e.g. "LeBron James is not on GSW"). */
export class ApiError extends Error {
  status: number

  constructor(status: number, message: string) {
    super(message)
    this.status = status
  }
}

// One helper for every request. `<T>` is a "generic": the caller says what type
// the JSON will be, e.g. request<Team[]>("/teams") returns a Promise<Team[]>.
async function request<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch(API_URL + path, options)
  const body = await response.json()
  if (!response.ok) {
    // FastAPI errors look like {"detail": "message"}, or a list of problems for a 422.
    const message = typeof body.detail === "string" ? body.detail : "The request was not valid."
    throw new ApiError(response.status, message)
  }
  return body as T
}

/** A team's logo, from the NBA's own website. */
export function teamLogoUrl(nbaTeamId: number): string {
  return `https://cdn.nba.com/logos/nba/${nbaTeamId}/global/L/logo.svg`
}

/** All 30 teams, sorted by abbreviation. */
export function getTeams(): Promise<Team[]> {
  return request<Team[]>("/teams")
}

/** One team's players. */
export function getRoster(abbreviation: string): Promise<RosterPlayer[]> {
  return request<RosterPlayer[]>(`/teams/${abbreviation}/roster`)
}

/** Send a trade; both teams' verdicts and the other GM's reply come back. */
export function proposeTrade(trade: TradeRequest): Promise<TradeResult> {
  return request<TradeResult>("/trades", {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(trade),
  })
}
