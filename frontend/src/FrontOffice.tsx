// The front office: your team at the top, a menu of what you can do, and the
// chosen screen below it. Screens not built yet are greyed out.

import { useState } from "react"
import { teamLogoUrl, type Team } from "./api"
import ProposeTrade from "./ProposeTrade"
import League from "./League"
import Roster from "./Roster"

type MenuItem = { id: string; label: string; ready: boolean }

const MENU: MenuItem[] = [
    { id: "roster", label: "Roster", ready: true },
    { id: "trade", label: "Propose Trade", ready: true },
    { id: "trade-finder", label: "Trade Finder", ready: false },
    { id: "player-finder", label: "Player Finder", ready: false },
    { id: "free-agents", label: "Free Agents", ready: false },
    { id: "league", label: "League", ready: true },
]

type Props = { team: Team; teams: Team[]; onExit: () => void }

export default function FrontOffice({ team, teams, onExit }: Props) {
    const [current, setCurrent] = useState("roster")

    return (
        <>
            <table style={{ border: "none" }}>
                <tbody>
                    <tr>
                        <td style={{ border: "none", padding: 0 }}>
                            <img src={teamLogoUrl(team.nba_team_id)} alt="" width={56} height={56} />
                        </td>
                        <td style={{ border: "none" }}>
                            <h1 style={{ margin: 0 }}>
                                {team.city} {team.nickname}
                            </h1>
                            Front Office
                        </td>
                    </tr>
                </tbody>
            </table>

            <p>
                {MENU.map((item) => (
                    <span key={item.id}>
                        <button
                            onClick={() => setCurrent(item.id)}
                            disabled={!item.ready} // greyed out = coming soon
                            style={{ fontWeight: item.id === current ? "bold" : "normal" }}
                        >
                            {item.label}
                        </button>{" "}
                    </span>
                ))}
                <button onClick={onExit}>Exit to main menu</button>
            </p>
            <hr />

            {current === "roster" && <Roster team={team.abbreviation} />}
            {current === "trade" && <ProposeTrade myTeam={team} teams={teams} />}
            {current === "league" && <League myTeam={team} teams={teams} />}
        </>
    )
}
