// Propose Trade: pick the other team, tick the players and draft picks each side sends, and send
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
//  Utah Jazz: "We'll pass. ... If you add the GSW 2029 first-round pick, we have a deal."
//  Their counteroffer: ...   [Accept counteroffer] [Edit it first]

import { useState } from "react"
import { ApiError, proposeTrade, type Counteroffer, type RosterPlayer, type Team, type TradeResult, type TeamVerdict } from "./api"
import { formatAssets, formatInjury, formatSalary, formatValue } from "./format"
import { useSave } from "./save"
import { usePicks } from "./usePicks"
import { useRoster } from "./useRoster"

// A trade another screen started (Player Finder, Trade Finder): already ticked when this one opens.
export type TradeStart = { otherAbbr: string } & Offer

// What each side sends.
type Offer = {
    mySends: number[] // player ids
    theirSends: number[]
    myPicks: number[] // pick ids
    theirPicks: number[]
}

type Props = { myTeam: Team; teams: Team[]; start: TradeStart | null }

export default function ProposeTrade({ myTeam, teams, start }: Props) {
    const { saveId, onTradeSaved } = useSave()
    const otherTeams = teams.filter((t) => t.abbreviation !== myTeam.abbreviation)

    const [otherAbbr, setOtherAbbr] = useState(start?.otherAbbr ?? otherTeams[0].abbreviation)
    const [mySends, setMySends] = useState<number[]>(start?.mySends ?? []) // player ids
    const [theirSends, setTheirSends] = useState<number[]>(start?.theirSends ?? [])
    const [myPicks, setMyPicks] = useState<number[]>(start?.myPicks ?? []) // pick ids
    const [theirPicks, setTheirPicks] = useState<number[]>(start?.theirPicks ?? [])
    const [result, setResult] = useState<TradeResult | null>(null)
    const [error, setError] = useState<string | null>(null)
    const [sending, setSending] = useState(false)

    const otherTeam = otherTeams.find((t) => t.abbreviation === otherAbbr)!

    // Picking a new team starts a new trade: clear their players and the old answer.
    // (Done here, in the event handler, not in a useEffect: it's caused by the click.)
    function changeTeam(abbr: string) {
        setOtherAbbr(abbr)
        setTheirSends([])
        setTheirPicks([])
        setResult(null)
        setError(null)
    }

    // Sends exactly the trade it's given, not the state: after setMySends(...) the state
    // variable still holds the OLD value until React redraws, so "set, then send" would
    // send the old trade.
    function send(trade: Offer) {
        setSending(true)
        setError(null)
        setResult(null)
        proposeTrade({
            team_a: myTeam.abbreviation,
            team_a_sends: trade.mySends,
            team_b: otherAbbr,
            team_b_sends: trade.theirSends,
            team_a_picks: trade.myPicks,
            team_b_picks: trade.theirPicks,
            save_id: saveId,
        })
            .then((answer) => {
                if (answer.saved) {
                    // Everyone has moved: untick them and load both rosters again.
                    fillIn({ mySends: [], theirSends: [], myPicks: [], theirPicks: [] })
                    onTradeSaved()
                }
                setResult(answer)
            })
            // An ApiError is a problem the API explained ("X is not on UTA").
            // Anything else means the API couldn't be reached at all.
            .catch((e: Error) => setError(e instanceof ApiError ? e.message : `Could not reach the API: ${e.message}`))
            .finally(() => setSending(false))
    }

    /** Tick the boxes to match a trade, and clear the old answer. */
    function fillIn(trade: Offer) {
        setMySends(trade.mySends)
        setTheirSends(trade.theirSends)
        setMyPicks(trade.myPicks)
        setTheirPicks(trade.theirPicks)
        setResult(null)
    }

    const nothingPicked = [mySends, theirSends, myPicks, theirPicks].every((ids) => ids.length === 0)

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
                            <PlayerList team={myTeam.abbreviation} picked={mySends} onChange={setMySends} />
                            <DraftPickList team={myTeam.abbreviation} picked={myPicks} onChange={setMyPicks} />
                        </td>
                        <td style={{ border: "none", verticalAlign: "top" }}>
                            <h3>They send ({otherTeam.nickname})</h3>
                            {/* key: a new team gets a fresh list */}
                            <PlayerList key={otherAbbr} team={otherAbbr} picked={theirSends} onChange={setTheirSends} />
                            <DraftPickList team={otherAbbr} picked={theirPicks} onChange={setTheirPicks} />
                        </td>
                    </tr>
                </tbody>
            </table>

            <p>
                <small>Teams can only take back about as much salary as they send, unless they have cap room.
                    If their GM accepts, the trade is final.</small>
            </p>

            <p>
                <button onClick={() => send({ mySends, theirSends, myPicks, theirPicks })} disabled={sending || nothingPicked}>
                    {sending ? "Waiting for their GM..." : "Propose trade"}
                </button>
            </p>

            {error && <p className="bad">{error}</p>}
            {result && (
                <TradeAnswer
                    result={result}
                    myTeam={myTeam}
                    otherTeam={otherTeam}
                    onAcceptCounter={(trade) => {
                        fillIn(trade)
                        send(trade)
                    }}
                    onEditCounter={fillIn}
                />
            )}
        </>
    )
}

type ListProps = { team: string; picked: number[]; onChange: (ids: number[]) => void }

/** One team's roster with a checkbox per player, and the salary total of the ticked ones. */
function PlayerList({ team, picked, onChange }: ListProps) {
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
                            <td className="bad">{p.injury && formatInjury(p.injury)}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
            <p>Total salary: {formatSalary(total)}</p>
        </>
    )
}

/** One team's draft picks with a checkbox each. Picks with conditions are listed but can't be ticked. */
function DraftPickList({ team, picked, onChange }: ListProps) {
    const { loading, picks, error } = usePicks(team)

    if (loading) return <p>Loading draft picks...</p>
    if (error) return <p className="bad">Could not load the draft picks: {error}</p>

    function toggle(id: number) {
        onChange(picked.includes(id) ? picked.filter((x) => x !== id) : [...picked, id])
    }

    const free = picks.filter((p) => p.tradable)
    const conditional = picks.filter((p) => !p.tradable)

    return (
        <>
            <h4>Draft picks</h4>
            {[1, 2].map((round) => (
                <div key={round}>
                    <p>{round === 1 ? "First round" : "Second round"}</p>
                    <div className="keep-list">
                        {free
                            .filter((p) => p.round === round)
                            .map((p) => (
                                <label key={p.pick_id}>
                                    <input
                                        type="checkbox"
                                        checked={picked.includes(p.pick_id)}
                                        onChange={() => toggle(p.pick_id)}
                                    />{" "}
                                    {p.draft_year} {p.origin}
                                </label>
                            ))}
                    </div>
                </div>
            ))}
            {conditional.length > 0 && (
                <details>
                    <summary>{conditional.length} more with conditions (can't be traded here)</summary>
                    <ul>
                        {conditional.map((p) => (
                            <li key={p.pick_id}>
                                {p.name}
                                {p.note && `: ${p.note}`}
                            </li>
                        ))}
                    </ul>
                </details>
            )}
        </>
    )
}

type TradeAnswerProps = {
    result: TradeResult
    myTeam: Team
    otherTeam: Team
    onAcceptCounter: (trade: Offer) => void
    onEditCounter: (trade: Offer) => void
}

/** Their GM's answer, then what each side's value model thinks of the deal. */
function TradeAnswer({ result, myTeam, otherTeam, onAcceptCounter, onEditCounter }: TradeAnswerProps) {
    const accepted = result.team_b.accepts

    return (
        <>
            <hr />
            <h2 className={accepted ? "good" : "bad"}>{accepted ? "Trade accepted" : "Trade declined"}</h2>
            {result.saved && <p>The trade is done. Both rosters are updated.</p>}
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

            {result.counter && (
                <CounterBox counter={result.counter} onAccept={onAcceptCounter} onEdit={onEditCounter} />
            )}

            <h3>How each front office values your offer</h3>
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

/** The trade they'd say yes to instead. */
function CounterBox({
    counter,
    onAccept,
    onEdit,
}: {
    counter: Counteroffer
    onAccept: (trade: Offer) => void
    onEdit: (trade: Offer) => void
}) {
    const trade: Offer = {
        mySends: counter.team_a_sends.map((p) => p.nba_player_id),
        theirSends: counter.team_b_sends.map((p) => p.nba_player_id),
        myPicks: counter.team_a_picks.map((p) => p.pick_id),
        theirPicks: counter.team_b_picks.map((p) => p.pick_id),
    }

    return (
        <>
            <h3>Their counteroffer</h3>
            <p>
                <b>You send:</b> {formatAssets(counter.team_a_sends, counter.team_a_picks)}
                <br />
                <b>They send:</b> {formatAssets(counter.team_b_sends, counter.team_b_picks)}
                <br />
                <b>Net value to you:</b>{" "}
                <span className={counter.team_a_net >= 0 ? "good" : "bad"}>{formatValue(counter.team_a_net)}</span>
            </p>
            <p>
                <button onClick={() => onAccept(trade)}>Accept counteroffer</button>{" "}
                <button onClick={() => onEdit(trade)}>Edit it first</button>
            </p>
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
