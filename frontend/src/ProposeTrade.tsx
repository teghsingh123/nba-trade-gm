// Propose Trade: pick the other team, tick the players each side sends, and send
// it. Their GM accepts or declines and says why.
//
//  Trade with: [Utah Jazz v]
//
//  You send (Golden State)         They send (Utah)
//  [x] Jimmy Butler III  $56.8M    [ ] Lauri Markkanen  $46.1M
//  [ ] Stephen Curry     $62.6M    [x] Keyonte George   $6.6M
//  Total: $56.8M                   Total: $6.6M
//
//  [Propose trade]
//
//  Utah Jazz: "We'll pass. ..."

import { useState } from "react"
import { ApiError, proposeTrade, type RosterPlayer, type Team, type TradeResult, type TeamVerdict } from "./api"
import { formatSalary, formatValue } from "./format"
import { useRoster } from "./useRoster"

// A trade another screen started (Player Finder, Trade Finder): already ticked when this one opens.
export type TradeStart = { otherAbbr: string; mySends: number[]; theirSends: number[] }

type Props = { myTeam: Team; teams: Team[]; start: TradeStart | null }

export default function ProposeTrade({ myTeam, teams, start }: Props) {
    const otherTeams = teams.filter((t) => t.abbreviation !== myTeam.abbreviation)

    const [otherAbbr, setOtherAbbr] = useState(start?.otherAbbr ?? otherTeams[0].abbreviation)
    const [mySends, setMySends] = useState<number[]>(start?.mySends ?? []) // player ids
    const [theirSends, setTheirSends] = useState<number[]>(start?.theirSends ?? [])
    const [result, setResult] = useState<TradeResult | null>(null)
    const [error, setError] = useState<string | null>(null)
    const [sending, setSending] = useState(false)

    const otherTeam = otherTeams.find((t) => t.abbreviation === otherAbbr)!

    // Picking a new team starts a new trade: clear their players and the old answer.
    // (Done here, in the event handler, not in a useEffect: it's caused by the click.)
    function changeTeam(abbr: string) {
        setOtherAbbr(abbr)
        setTheirSends([])
        setResult(null)
        setError(null)
    }

    function send() {
        setSending(true)
        setError(null)
        setResult(null)
        proposeTrade({
            team_a: myTeam.abbreviation,
            team_a_sends: mySends,
            team_b: otherAbbr,
            team_b_sends: theirSends,
        })
            .then(setResult)
            // An ApiError is a problem the API explained ("X is not on UTA").
            // Anything else means the API couldn't be reached at all.
            .catch((e: Error) => setError(e instanceof ApiError ? e.message : `Could not reach the API: ${e.message}`))
            .finally(() => setSending(false))
    }

    return (
        <>
            <p>
                Trade with:{" "}
                <select value={otherAbbr} onChange={(e) => changeTeam(e.target.value)}>
                    {otherTeams.map((t) => (
                        <option key={t.abbreviation} value={t.abbreviation}>
                            {t.city} {t.nickname}
                        </option>
                    ))}
                </select>
            </p>

            <table style={{ border: "none" }}>
                <tbody>
                    <tr>
                        <td style={{ border: "none", verticalAlign: "top", paddingLeft: 0 }}>
                            <h3>You send ({myTeam.nickname})</h3>
                            <PickList team={myTeam.abbreviation} picked={mySends} onChange={setMySends} />
                        </td>
                        <td style={{ border: "none", verticalAlign: "top" }}>
                            <h3>They send ({otherTeam.nickname})</h3>
                            {/* key: a new team gets a fresh list */}
                            <PickList key={otherAbbr} team={otherAbbr} picked={theirSends} onChange={setTheirSends} />
                        </td>
                    </tr>
                </tbody>
            </table>

            <p>
                <small>Teams can only take back about as much salary as they send, unless they have cap room.</small>
            </p>

            <p>
                <button onClick={send} disabled={sending || (mySends.length === 0 && theirSends.length === 0)}>
                    {sending ? "Waiting for their GM..." : "Propose trade"}
                </button>
            </p>

            {error && <p className="bad">{error}</p>}
            {result && <TradeAnswer result={result} myTeam={myTeam} otherTeam={otherTeam} />}
        </>
    )
}

/** One team's roster with a checkbox per player, and the salary total of the ticked ones. */
function PickList({ team, picked, onChange }: { team: string; picked: number[]; onChange: (ids: number[]) => void }) {
    const { loading, players, error } = useRoster(team)

    if (loading) return <p>Loading...</p>
    if (error) return <p className="bad">Could not load the roster: {error}</p>

    function toggle(id: number) {
        // Never change the old array: make a new one. React compares arrays by
        // identity, so a changed-in-place array wouldn't redraw the page.
        onChange(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id])
    }

    const total = players
        .filter((p) => picked.includes(p.nba_player_id))
        .reduce((sum, p) => sum + (p.salary_this_season ?? 0), 0) // add up, starting at 0

    return (
        <>
            <table>
                <tbody>
                    {players.map((p: RosterPlayer) => (
                        <tr key={p.nba_player_id}>
                            <td>
                                <label>
                                    <input
                                        type="checkbox"
                                        checked={picked.includes(p.nba_player_id)}
                                        onChange={() => toggle(p.nba_player_id)}
                                    />{" "}
                                    {p.name}
                                </label>
                            </td>
                            <td>{p.position}</td>
                            <td>{formatSalary(p.salary_this_season)}</td>
                            <td className="bad">{p.injury?.injury_type}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
            <p>Total salary: {formatSalary(total)}</p>
        </>
    )
}

/** Their GM's answer, then what each side's value model thinks of the deal. */
function TradeAnswer({ result, myTeam, otherTeam }: { result: TradeResult; myTeam: Team; otherTeam: Team }) {
    const accepted = result.team_b.accepts

    return (
        <>
            <hr />
            <h2 className={accepted ? "good" : "bad"}>{accepted ? "Trade accepted" : "Trade declined"}</h2>
            <p>
                <b>
                    {otherTeam.city} {otherTeam.nickname} GM:
                </b>{" "}
                "{result.gm_message}"
            </p>
            {result.gm_source === "fallback" && (
                <p>
                    <small>(The AI GM was unavailable, so this is a template reply.)</small>
                </p>
            )}

            <h3>How each front office values it</h3>
            <table>
                <thead>
                    <tr>
                        <th>Team</th>
                        <th>Gets</th>
                        <th>Gives</th>
                        <th>Net value</th>
                    </tr>
                </thead>
                <tbody>
                    <VerdictRow label={`${myTeam.nickname} (you)`} verdict={result.team_a} />
                    <VerdictRow label={otherTeam.nickname} verdict={result.team_b} />
                </tbody>
            </table>
        </>
    )
}

function VerdictRow({ label, verdict }: { label: string; verdict: TeamVerdict }) {
    return (
        <tr>
            <td>{label}</td>
            <td>{verdict.gets.map((p) => `${p.name} (${formatValue(p.value)})`).join(", ") || "-"}</td>
            <td>{verdict.gives.map((p) => `${p.name} (${formatValue(p.value)})`).join(", ") || "-"}</td>
            <td className={verdict.net >= 0 ? "good" : "bad"}>{formatValue(verdict.net)}</td>
        </tr>
    )
}
