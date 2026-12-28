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

export type DataStatus = {
  updated_at: string | null // null = never
  updating: boolean // one is running now
  failed: boolean // the latest try didn't work
  can_update: boolean // false = someone just did
}

export type Injury = {
  injury_type: string
  severity: "minor" | "moderate" | "major" | "severe"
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

// `A & B` means "everything in A plus everything in B".
export type FoundPlayer = RosterPlayer & { team: string }

// `?` after a name means the field can be left out: only send the filters in use.
export type PlayerFilters = {
  save_id?: string
  name?: string
  position?: string
  max_age?: number
  max_salary?: number // whole dollars
  healthy_only?: boolean
}

export type FreeAgent = {
  nba_player_id: number
  name: string
  position: string
  age: number
  last_season: number // 2025 means 2025-26
  games_played: number
  minutes_per_game: number
}

export type DraftPick = {
  pick_id: number
  draft_year: number
  round: number // 1 or 2
  origin: string // whose pick: "SAC", or "least favorable of BOS, MIL, POR"
  name: string // "SAC 2027 first-round pick"
  tradable: boolean // false = it has swaps, protections or conditions
  note: string | null // those conditions
  // A condition this trade puts on it (see PickTerms). The name already says it in words.
  protected_top: number | null
  swap: boolean
  pair_pick_id: number | null
  pair_better: boolean
}

export type FinderRequest = {
  team: string
  player_id: number // on your team = shop him; on another team = go get him
  with_players: number[] // more players from his team, in the same deal
  max_players: number
  keep: number[] // your players the finder must not offer
  use_conditions: boolean // may one of those picks be protected, a swap, or one of two?
  use_picks: boolean // may draft picks be added to even out a trade?
  save_id: string | null // null = the real rosters
}

export type IdeaPlayer = {
  nba_player_id: number
  name: string
  salary_this_season: number | null
}

export type TradeIdea = {
  other_team: string
  you_send: IdeaPlayer[]
  you_get: IdeaPlayer[]
  you_send_picks: DraftPick[]
  you_get_picks: DraftPick[]
  your_net: number
  their_net: number
  good_for_you: boolean // would your own team's GM say yes too?
}

export type FinderResult = {
  total: number // all trades found; `ideas` holds only the fairest ones
  ideas: TradeIdea[]
}

// One condition on a pick in a trade: a protection, a swap, or the better or worse of two.
export type PickTerms = {
  pick_id: number
  protected_top: number | null // 5 = the sender keeps it if it lands in the top 5 of its round
  swap: boolean // true = only the right to swap picks that year
  pair_pick_id: number | null // the sender's other pick that year: only one of the two is sent
  pair_better: boolean // true = the better of the two, false = the worse
}

/** The conditions already on some picks, ready to send in a trade. */
export function termsOf(picks: DraftPick[]): PickTerms[] {
  return picks
    .filter((p) => p.swap || p.protected_top !== null || p.pair_pick_id !== null)
    .map((p) => ({
      pick_id: p.pick_id,
      protected_top: p.protected_top,
      swap: p.swap,
      pair_pick_id: p.pair_pick_id,
      pair_better: p.pair_better,
    }))
}

export type TradeRequest = {
  team_a: string
  team_a_sends: number[] // nba_player_ids; [] = nothing
  team_b: string
  team_b_sends: number[]
  team_a_picks: number[] // pick_ids
  team_b_picks: number[]
  pick_terms: PickTerms[] // picks that aren't listed here have no conditions
  save_id: string | null // null = the real rosters
  complete: boolean // false = just ask their GM; true = make the trade, stored in the save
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
  counter: Counteroffer | null // null = they said yes, or no small change would fix it
  saved: boolean // true = the trade was completed, and is now in your save
}

// The whole trade they'd accept instead, not just the changes.
export type Counteroffer = {
  team_a_sends: IdeaPlayer[]
  team_b_sends: IdeaPlayer[]
  team_a_picks: DraftPick[]
  team_b_picks: DraftPick[]
  team_a_net: number
  team_b_net: number
}

export type Line = { label: string; amount: number } // whole dollars

// Why one player or pick is worth what it is. The lines add up to the value.
export type Reason = {
  name: string
  value: number
  lines: Line[]
  facts: string[]
}

export type SideWhy = {
  team: string
  about: string[] // how this team looks at any trade
  gets: Reason[]
  gives: Reason[]
  net: number
  needs: number // the net it takes for a yes
  needs_lines: Line[] // these add up to needs
  accepts: boolean
}

export type TradeWhy = { team_a: SideWhy; team_b: SideWhy }

// Where the API lives. `npm run dev` uses uvicorn on your own machine; the
// built site uses Render. (DEV is true only when running `npm run dev`.)
const API_URL = import.meta.env.DEV
  ? "http://localhost:8000"
  : "https://nba-trade-gm-api.onrender.com"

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

/** When the rosters, contracts and injuries were last updated. */
export function getDataStatus(): Promise<DataStatus> {
  return request<DataStatus>("/data")
}

/** Start an update. It takes about a minute: ask getDataStatus() when it's done. */
export function startDataUpdate(): Promise<DataStatus> {
  return request<DataStatus>("/data/update", { method: "POST" })
}

/** All 30 teams, sorted by abbreviation. */
export function getTeams(): Promise<Team[]> {
  return request<Team[]>("/teams")
}

/** "?save_id=...", or nothing for the real rosters. */
function saveQuery(saveId: string | null): string {
  return saveId === null ? "" : `?save_id=${saveId}`
}

/** One team's players, in this save. */
export function getRoster(abbreviation: string, saveId: string | null): Promise<RosterPlayer[]> {
  return request<RosterPlayer[]>(`/teams/${abbreviation}/roster${saveQuery(saveId)}`)
}

/** The future draft picks one team owns in this save, soonest first. */
export function getPicks(abbreviation: string, saveId: string | null): Promise<DraftPick[]> {
  return request<DraftPick[]>(`/teams/${abbreviation}/picks${saveQuery(saveId)}`)
}

/** Players on any team that match every filter, highest salary first. */
export function searchPlayers(filters: PlayerFilters): Promise<FoundPlayer[]> {
  // URLSearchParams builds "position=C&max_age=25" and escapes special characters.
  const params = new URLSearchParams()
  for (const [key, value] of Object.entries(filters)) {
    if (value !== undefined) params.set(key, String(value))
  }
  return request<FoundPlayer[]>(`/players?${params}`)
}

/** Players on no team, most minutes in their latest season first. */
export function getFreeAgents(): Promise<FreeAgent[]> {
  return request<FreeAgent[]>("/free-agents")
}

function post<T>(path: string, data: unknown): Promise<T> {
  return request<T>(path, {
    method: "POST",
    headers: { "Content-Type": "application/json" },
    body: JSON.stringify(data),
  })
}

/** Start a new save as this team. */
export function createSave(team: string): Promise<{ save_id: string; team: string }> {
  return post<{ save_id: string; team: string }>("/saves", { team })
}

/** Trades the other team's GM would accept, fairest first. */
export function findTrades(finder: FinderRequest): Promise<FinderResult> {
  return post<FinderResult>("/trade-finder", finder)
}

/** Why both teams value a trade the way they do. No AI, and nothing is saved. */
export function explainTrade(trade: TradeRequest): Promise<TradeWhy> {
  return post<TradeWhy>("/trades/explain", trade)
}

/** Send a trade; both teams' verdicts and the other GM's reply come back. */
export function proposeTrade(trade: TradeRequest): Promise<TradeResult> {
  return post<TradeResult>("/trades", trade)
}
