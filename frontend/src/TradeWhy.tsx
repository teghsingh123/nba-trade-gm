// Why each team values a trade the way it does: the model's own numbers, with no AI.
//
//  [Why?]
//
//  Warriors (you): +$11.5M, needs +$5.0M to say yes
//  Gets: Ty Jerome, worth +$52.6M to GSW
//      His play this season                         +$28.6M
//      His play in later seasons, through 2027-28   +$33.6M
//      His salary                                   -$10.9M
//      - Age 29, about 23 minutes a night.

import { useState } from "react"
import { explainTrade, type Reason, type SideWhy, type TradeRequest, type TradeWhy as Why } from "./api"
import { formatValue } from "./format"

/** A "Why?" button that opens the breakdown of one trade. Give it a key that changes with the trade. */
export default function TradeWhy({ trade }: { trade: TradeRequest }) {
    const [open, setOpen] = useState(false)
    const [why, setWhy] = useState<Why | null>(null)
    const [error, setError] = useState<string | null>(null)

    function toggle() {
        setOpen(!open)
        if (open || why) return // closing, or already loaded
        setError(null)
        explainTrade(trade)
            .then(setWhy)
            .catch((e: Error) => setError(e.message))
    }

    return (
        <>
            <button onClick={toggle} aria-expanded={open}>
                {open ? "Hide why" : "Why?"}
            </button>
            {open && error && <p className="bad">Could not explain this trade: {error}</p>}
            {open && !why && !error && <p>Loading...</p>}
            {open && why && (
                <>
                    <Side side={why.team_a} label={`${why.team_a.team} (you)`} />
                    <Side side={why.team_b} label={why.team_b.team} />
                </>
            )}
        </>
    )
}

function Side({ side, label }: { side: SideWhy; label: string }) {
    return (
        <>
            <h4>
                {label}: {formatValue(side.net)}, needs {formatValue(side.needs)} to say yes
            </h4>
            <ul>
                {side.about.map((fact) => (
                    <li key={fact}>{fact}</li>
                ))}
                {/* one line is just the usual minimum, so there's nothing extra to explain */}
                {side.needs_lines.length > 1 &&
                    side.needs_lines.map((line) => (
                        <li key={line.label}>
                            {line.label}: {formatValue(line.amount)}
                        </li>
                    ))}
            </ul>
            {side.gets.map((r) => (
                <ReasonBox key={`gets ${r.name}`} verb="Gets" reason={r} team={side.team} />
            ))}
            {side.gives.map((r) => (
                <ReasonBox key={`gives ${r.name}`} verb="Gives" reason={r} team={side.team} />
            ))}
        </>
    )
}

/** One player or pick: click to see the pieces of his value. */
function ReasonBox({ verb, reason, team }: { verb: string; reason: Reason; team: string }) {
    return (
        <details>
            <summary>
                {verb} {reason.name}, worth {formatValue(reason.value)} to {team}
            </summary>
            <table>
                <tbody>
                    {reason.lines.map((line) => (
                        <tr key={line.label}>
                            <td>{line.label}</td>
                            <td className={line.amount >= 0 ? "good" : "bad"}>{formatValue(line.amount)}</td>
                        </tr>
                    ))}
                    <tr>
                        <th>Total</th>
                        <th>{formatValue(reason.value)}</th>
                    </tr>
                </tbody>
            </table>
            <ul>
                {reason.facts.map((fact) => (
                    <li key={fact}>{fact}</li>
                ))}
            </ul>
        </details>
    )
}
