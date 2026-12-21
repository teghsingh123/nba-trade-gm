// The League screen: all 30 teams split into the two conferences, with each
// front office's plan. Click a team to look at its roster below the tables.

import { useState } from "react"
import { teamLogoUrl, type Team } from "./api"
import Roster from "./Roster"

// The conferences never change, so a fixed list is simpler than a new API field.
const EAST = new Set([
    "ATL", "BOS", "BKN", "CHA", "CHI", "CLE", "DET", "IND",
    "MIA", "MIL", "NYK", "ORL", "PHI", "TOR", "WAS",
])

// The API sends directions as codes like "all_in"; these are the words we show.
const PLAN_LABEL: Record<string, string> = {
    tanking: "Tanking",
    rebuilding: "Rebuilding",
    selling: "Selling",
    retooling: "Retooling",
    buying: "Buying",
    contending: "Contending",
    all_in: "All in",
}

type Props = { myTeam: Team; teams: Team[] }

export default function League({ myTeam, teams }: Props) {
    const [viewing, setViewing] = useState<Team | null>(null)

    const byCity = [...teams].sort((a, b) => a.city.localeCompare(b.city))
    const east = byCity.filter((t) => EAST.has(t.abbreviation))
    const west = byCity.filter((t) => !EAST.has(t.abbreviation))

    return (
        <>
            <h2>League</h2>
            <table style={{ border: "none" }}>
                <tbody>
                    <tr>
                        <td style={{ border: "none", verticalAlign: "top", paddingLeft: 0 }}>
                            <Conference name="Eastern Conference" teams={east} myTeam={myTeam} onView={setViewing} />
                        </td>
                        <td style={{ border: "none", verticalAlign: "top" }}>
                            <Conference name="Western Conference" teams={west} myTeam={myTeam} onView={setViewing} />
                        </td>
                    </tr>
                </tbody>
            </table>

            {viewing && (
                <>
                    <hr />
                    <h2>
                        {viewing.city} {viewing.nickname} roster
                    </h2>
                    {/* key: a new team starts a fresh Roster (no leftover selected player) */}
                    <Roster key={viewing.abbreviation} team={viewing.abbreviation} />
                </>
            )}
        </>
    )
}

type ConferenceProps = {
    name: string
    teams: Team[]
    myTeam: Team
    onView: (team: Team) => void
}

function Conference({ name, teams, myTeam, onView }: ConferenceProps) {
    return (
        <>
            <h3>{name}</h3>
            <table>
                <thead>
                    <tr>
                        <th></th>
                        <th>Team</th>
                        <th>Plan</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {teams.map((t) => (
                        <tr key={t.abbreviation} style={{ fontWeight: t.abbreviation === myTeam.abbreviation ? "bold" : "normal" }}>
                            <td>
                                <img src={teamLogoUrl(t.nba_team_id)} alt="" width={24} height={24} />
                            </td>
                            <td>
                                {t.city} {t.nickname}
                            </td>
                            <td>{PLAN_LABEL[t.direction] ?? t.direction}</td>
                            <td>
                                <button onClick={() => onView(t)}>Roster</button>
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </>
    )
}
