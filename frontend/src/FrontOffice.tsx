// The front office: your team at the top, a menu of what you can do, and the
// chosen screen below it.

import { useState } from "react"
import { teamLogoUrl, type Team } from "./api"
import FreeAgents from "./FreeAgents"
import ProposeTrade, { type TradeStart } from "./ProposeTrade"
import League from "./League"
import PlayerFinder from "./PlayerFinder"
import Roster from "./Roster"
import TradeFinder from "./TradeFinder"

type MenuItem = { id: string; label: string }

const MENU: MenuItem[] = [
    { id: "roster", label: "Roster" },
    { id: "trade", label: "Propose Trade" },
    { id: "trade-finder", label: "Trade Finder" },
    { id: "player-finder", label: "Player Finder" },
    { id: "free-agents", label: "Free Agents" },
    { id: "league", label: "League" },
]

type Props = { team: Team; teams: Team[]; onExit: () => void }

export default function FrontOffice({ team, teams, onExit }: Props) {
    const [current, setCurrent] = useState("roster")
    const [tradeStart, setTradeStart] = useState<TradeStart | null>(null) // from one of the finders

    // The menu always opens a screen fresh, so forget any trade started earlier.
    function openScreen(id: string) {
        setTradeStart(null)
        setCurrent(id)
    }

    function openTrade(start: TradeStart) {
        setTradeStart(start)
        setCurrent("trade")
    }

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
                            onClick={() => openScreen(item.id)}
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
            {current === "trade" && <ProposeTrade myTeam={team} teams={teams} start={tradeStart} />}
            {current === "player-finder" && <PlayerFinder myTeam={team} onTrade={openTrade} />}
            {current === "trade-finder" && <TradeFinder myTeam={team} teams={teams} onTrade={openTrade} />}
            {current === "free-agents" && <FreeAgents />}
            {current === "league" && <League myTeam={team} teams={teams} />}
        </>
    )
}
