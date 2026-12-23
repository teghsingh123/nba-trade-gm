// Propose Trade: pick the other team, tick the players and draft picks each side sends, and send
// it. Their GM accepts or declines and says why. Proposing changes nothing: in a league, a yes
// brings up a "Complete trade" button, and only that moves the players.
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
//  Their counteroffer: ...   [Accept and complete trade] [Edit it first]

import { Fragment, useState } from "react"
import { ApiError, proposeTrade, termsOf, type Counteroffer, type DraftPick, type PickTerms, type RosterPlayer, type Team, type TradeResult, type TeamVerdict, type TradeRequest } from "./api"
import { formatAssets, formatInjury, formatSalary, formatValue } from "./format"
import { useSave } from "./save"
import TradeWhy from "./TradeWhy"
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
    terms?: PickTerms[] // protections, swaps and pairs; picks not listed have none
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
    const [terms, setTerms] = useState<PickTerms[]>(start?.terms ?? []) // for both sides' picks
    const [result, setResult] = useState<TradeResult | null>(null)
    const [error, setError] = useState<string | null>(null)
    const [sending, setSending] = useState(false)
    const [done, setDone] = useState<TradeResult | null>(null) // the trade just completed

    const otherTeam = otherTeams.find((t) => t.abbreviation === otherAbbr)!
    const mine = usePicks(myTeam.abbreviation)
    const theirs = usePicks(otherAbbr)

    // Picking a new team starts a new trade: clear their players and the old answer.
    // (Done here, in the event handler, not in a useEffect: it's caused by the click.)
    function changeTeam(abbr: string) {
        setOtherAbbr(abbr)
        setTheirSends([])
        setTheirPicks([])
        setTerms([]) // a swap depends on the other team's picks
        clearAnswer()
    }

    // Any change to the trade makes the old answer wrong, so clear it.
    function clearAnswer() {
        setResult(null)
        setError(null)
        setDone(null)
    }

    /** Wraps a state setter so that ticking a box also clears the old answer. */
    function changing(setIds: (ids: number[]) => void) {
        return (ids: number[]) => {
            setIds(ids)
            clearAnswer()
        }
    }

    function changeTerms(changed: PickTerms) {
        setTerms([...terms.filter((t) => t.pick_id !== changed.pick_id), changed])
        clearAnswer()
    }

    function toRequest(trade: Offer, complete: boolean): TradeRequest {
        return {
            team_a: myTeam.abbreviation,
            team_a_sends: trade.mySends,
            team_b: otherAbbr,
            team_b_sends: trade.theirSends,
            team_a_picks: trade.myPicks,
            team_b_picks: trade.theirPicks,
            // a pick that was unticked again may still have terms
            pick_terms: (trade.terms ?? []).filter((t) => [...trade.myPicks, ...trade.theirPicks].includes(t.pick_id)),
            save_id: saveId,
            complete,
        }
    }

    // Sends exactly the trade it's given, not the state: after setMySends(...) the state
    // variable still holds the OLD value until React redraws, so "set, then send" would
    // send the old trade.
    //
    // complete = false only asks their GM; true makes the trade.
    function send(trade: Offer, complete: boolean) {
        setSending(true)
        setError(null)
        setDone(null)
        if (!complete) setResult(null) // when completing, keep their answer up until it's done
        proposeTrade(toRequest(trade, complete))
            .then((answer) => {
                if (answer.saved) {
                    // Everyone has moved: untick them and load both rosters again.
                    fillIn({ mySends: [], theirSends: [], myPicks: [], theirPicks: [] })
                    onTradeSaved()
                    setDone(answer)
                } else {
                    setResult(answer)
                }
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
        setTerms(trade.terms ?? [])
        clearAnswer()
    }

    const nothingPicked = [mySends, theirSends, myPicks, theirPicks].every((ids) => ids.length === 0)

    return (
        // disabled while waiting, so the answer always matches the ticked boxes
        <fieldset disabled={sending} style={{ border: "none", padding: 0, margin: 0 }}>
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
                            <PlayerList team={myTeam.abbreviation} picked={mySends} onChange={changing(setMySends)} />
                            <DraftPickList
                                {...mine}
                                picked={myPicks}
                                onChange={changing(setMyPicks)}
                                getter={otherAbbr}
                                getterPicks={theirs.picks}
                                terms={terms}
                                onTerms={changeTerms}
                            />
                        </td>
                        <td style={{ border: "none", verticalAlign: "top" }}>
                            <h3>They send ({otherTeam.nickname})</h3>
                            {/* key: a new team gets a fresh list */}
                            <PlayerList key={otherAbbr} team={otherAbbr} picked={theirSends} onChange={changing(setTheirSends)} />
                            <DraftPickList
                                {...theirs}
                                picked={theirPicks}
                                onChange={changing(setTheirPicks)}
                                getter={myTeam.abbreviation}
                                getterPicks={mine.picks}
                                terms={terms}
                                onTerms={changeTerms}
                            />
                        </td>
                    </tr>
                </tbody>
            </table>

            <p>
                <small>Teams can only take back about as much salary as they send, unless they have cap room.
                    {saveId === null
                        ? " You're testing trades, so nothing is saved."
                        : " Proposing only asks their GM. Nobody moves until you complete the trade."}</small>
            </p>

            <p>
                <button onClick={() => send({ mySends, theirSends, myPicks, theirPicks, terms }, false)} disabled={sending || nothingPicked}>
                    {sending && !result ? "Waiting for their GM..." : "Propose trade"}
                </button>
            </p>

            {error && <p className="bad">{error}</p>}
            {done && <TradeDone result={done} />}
            {result && (
                <TradeAnswer
                    result={result}
                    trade={toRequest({ mySends, theirSends, myPicks, theirPicks, terms }, false)}
                    myTeam={myTeam}
                    otherTeam={otherTeam}
                    canComplete={saveId !== null}
                    completing={sending}
                    onComplete={() => send({ mySends, theirSends, myPicks, theirPicks, terms }, true)}
                    onAcceptCounter={(trade) => send(trade, true)}
                    onEditCounter={fillIn}
                />
            )}
        </fieldset>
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

type PickListProps = {
    loading: boolean
    picks: DraftPick[]
    error: string | null
    picked: number[]
    onChange: (ids: number[]) => void
    getter: string // the team getting these picks, "MEM"
    getterPicks: DraftPick[] // a swap needs its own pick that year
    terms: PickTerms[]
    onTerms: (changed: PickTerms) => void
}

/** One team's draft picks with a checkbox each. Picks with conditions are listed but can't be ticked. */
function DraftPickList({ loading, picks, error, picked, onChange, getter, getterPicks, terms, onTerms }: PickListProps) {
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
                                <div key={p.pick_id}>
                                    <label>
                                        <input
                                            type="checkbox"
                                            checked={picked.includes(p.pick_id)}
                                            onChange={() => toggle(p.pick_id)}
                                        />{" "}
                                        {p.draft_year} {p.origin}
                                    </label>
                                    {picked.includes(p.pick_id) && (
                                        <TermsSelect
                                            pick={p}
                                            terms={terms.find((t) => t.pick_id === p.pick_id)}
                                            canSwap={getterPicks.some(
                                                (own) =>
                                                    own.round === round &&
                                                    own.tradable &&
                                                    own.origin === getter &&
                                                    own.draft_year === p.draft_year,
                                            )}
                                            pairs={picks.filter(
                                                (other) =>
                                                    other.pick_id !== p.pick_id &&
                                                    other.round === round &&
                                                    other.tradable &&
                                                    other.draft_year === p.draft_year,
                                            )}
                                            getter={getter}
                                            onChange={onTerms}
                                        />
                                    )}
                                </div>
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

// How many spots from the start of the round are protected.
// The NBA doesn't allow top-12 to top-15 protections on newly traded first-rounders.
const PROTECTIONS: Record<number, number[]> = {
    1: [1, 2, 3, 4, 5, 8, 10, 16, 20],
    2: [5, 10, 15, 20, 25],
}

/** "Top-5", or "31-45" for a second-round pick. */
function protectionName(round: number, top: number) {
    return round === 1 ? `Top-${top}` : `31-${30 + top}`
}

type TermsSelectProps = {
    pick: DraftPick
    terms: PickTerms | undefined
    canSwap: boolean
    pairs: DraftPick[] // the same team's other picks that year
    getter: string
    onChange: (changed: PickTerms) => void
}

/** Under a ticked pick: send it outright, protect it, give swap rights, or send the better or worse of two. */
function TermsSelect({ pick, terms, canSwap, pairs, getter, onChange }: TermsSelectProps) {
    // A <select> only holds text, so: "" = no conditions, "swap", "5" = a top-5 protection,
    // "better 12" / "worse 12" = the better or worse of this pick and pick 12.
    let value = String(terms?.protected_top ?? "")
    if (terms?.swap) value = "swap"
    if (terms?.pair_pick_id != null) value = `${terms.pair_better ? "better" : "worse"} ${terms.pair_pick_id}`

    function change(chosen: string) {
        const none = { pick_id: pick.pick_id, protected_top: null, swap: false, pair_pick_id: null, pair_better: false }
        const [kind, otherId] = chosen.split(" ")
        if (chosen === "") onChange(none)
        else if (kind === "swap") onChange({ ...none, swap: true })
        else if (otherId) onChange({ ...none, pair_pick_id: Number(otherId), pair_better: kind === "better" })
        else onChange({ ...none, protected_top: Number(chosen) })
    }

    function hint() {
        if (terms?.swap) return `${getter} may trade its own ${pick.draft_year} pick for this one if it lands higher.`
        if (terms?.pair_pick_id != null) {
            return `${getter} gets whichever lands ${terms.pair_better ? "higher" : "lower"}. The other one stays.`
        }
        const top = terms?.protected_top ?? 0
        const range = pick.round === 1 ? `in the top ${top}` : `from 31 to ${30 + top}`
        return `If it lands ${range}, it isn't sent and ${getter} gets nothing for it.`
    }

    return (
        <div>
            <select
                value={value}
                onChange={(e) => change(e.target.value)}
                aria-label={`Conditions on the ${pick.name}`}
            >
                <option value="">No conditions</option>
                {PROTECTIONS[pick.round].map((top) => (
                    <option key={top} value={top}>
                        {protectionName(pick.round, top)} protected
                    </option>
                ))}
                {canSwap && <option value="swap">Swap rights only</option>}
                {pairs.map((other) => (
                    <Fragment key={other.pick_id}>
                        <option value={`better ${other.pick_id}`}>Better of this and {other.origin}</option>
                        <option value={`worse ${other.pick_id}`}>Worse of this and {other.origin}</option>
                    </Fragment>
                ))}
            </select>
            {value !== "" && (
                <small>
                    <br />
                    {hint()}
                </small>
            )}
        </div>
    )
}

type TradeAnswerProps = {
    result: TradeResult
    trade: TradeRequest // the trade they answered
    myTeam: Team
    otherTeam: Team
    canComplete: boolean // only in a league; there's nothing to complete when testing
    completing: boolean
    onComplete: () => void
    onAcceptCounter: (trade: Offer) => void
    onEditCounter: (trade: Offer) => void
}

/** Their GM's answer, then what each side's value model thinks of the deal. */
function TradeAnswer({
    result,
    trade,
    myTeam,
    otherTeam,
    canComplete,
    completing,
    onComplete,
    onAcceptCounter,
    onEditCounter,
}: TradeAnswerProps) {
    const accepted = result.team_b.accepts

    return (
        <>
            <hr />
            <h2 className={accepted ? "good" : "bad"}>{accepted ? "They accept" : "They decline"}</h2>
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

            {accepted && canComplete && (
                <p>
                    <button onClick={onComplete}>{completing ? "Completing..." : "Complete trade"}</button> This can't be
                    undone. To walk away, just change the trade or leave this page.
                </p>
            )}

            {result.counter && (
                <CounterBox counter={result.counter} canComplete={canComplete} onAccept={onAcceptCounter} onEdit={onEditCounter} />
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
            <div>
                <TradeWhy trade={trade} />
            </div>
        </>
    )
}

/** What moved, right after completing a trade. */
function TradeDone({ result }: { result: TradeResult }) {
    const names = (assets: { name: string }[]) => assets.map((a) => a.name).join(", ") || "nothing"
    return (
        <>
            <hr />
            <h2 className="good">Trade completed</h2>
            <p>
                <b>You sent:</b> {names(result.team_a.gives)}
                <br />
                <b>You got:</b> {names(result.team_a.gets)}
            </p>
            <p>Both rosters and draft picks are updated.</p>
        </>
    )
}

/** The trade they'd say yes to instead. */
function CounterBox({
    counter,
    canComplete,
    onAccept,
    onEdit,
}: {
    counter: Counteroffer
    canComplete: boolean
    onAccept: (trade: Offer) => void
    onEdit: (trade: Offer) => void
}) {
    const trade: Offer = {
        mySends: counter.team_a_sends.map((p) => p.nba_player_id),
        theirSends: counter.team_b_sends.map((p) => p.nba_player_id),
        myPicks: counter.team_a_picks.map((p) => p.pick_id),
        theirPicks: counter.team_b_picks.map((p) => p.pick_id),
        terms: termsOf([...counter.team_a_picks, ...counter.team_b_picks]),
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
                {canComplete && <button onClick={() => onAccept(trade)}>Accept and complete trade</button>}{" "}
                <button onClick={() => onEdit(trade)}>{canComplete ? "Edit it first" : "Fill in this trade"}</button>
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
