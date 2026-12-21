// Free Agents: players on no team, with how much they played in their latest season.
// The whole list is loaded once; the filters below just hide rows, with no new request.

import { useEffect, useState } from "react"
import { getFreeAgents, type FreeAgent } from "./api"

export default function FreeAgents() {
    const [players, setPlayers] = useState<FreeAgent[] | null>(null) // null = still loading
    const [error, setError] = useState<string | null>(null)
    const [name, setName] = useState("")
    const [position, setPosition] = useState("")

    useEffect(() => {
        getFreeAgents()
            .then(setPlayers)
            .catch((e: Error) => setError(e.message))
    }, []) // [] = run once, when the screen opens

    if (error) return <p className="bad">Could not load free agents: {error}</p>
    if (players === null) return <p>Loading free agents...</p>

    // Worked out again on every keystroke, so it never needs its own state.
    const shown = players.filter(
        (p) =>
            plainText(p.name).includes(plainText(name.trim())) &&
            (position === "" || p.position.split("-").includes(position)),
    )

    return (
        <>
            <h2>Free Agents</h2>
            <p>
                Players from the last two seasons who are on no roster now. Some may have retired or be playing overseas.
            </p>
            <p>
                <label>
                    Name <input value={name} onChange={(e) => setName(e.target.value)} />
                </label>{" "}
                <label>
                    Position{" "}
                    <select value={position} onChange={(e) => setPosition(e.target.value)}>
                        <option value="">Any</option>
                        <option value="G">Guard</option>
                        <option value="F">Forward</option>
                        <option value="C">Center</option>
                    </select>
                </label>
            </p>

            <p>
                {shown.length} {shown.length === 1 ? "player" : "players"}, most minutes first
            </p>
            <table>
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Position</th>
                        <th>Age</th>
                        <th>Last season</th>
                        <th>Games</th>
                        <th>Minutes per game</th>
                    </tr>
                </thead>
                <tbody>
                    {shown.map((p) => (
                        <tr key={p.nba_player_id}>
                            <td>{p.name}</td>
                            <td>{p.position}</td>
                            <td>{p.age}</td>
                            <td>{seasonName(p.last_season)}</td>
                            <td>{p.games_played}</td>
                            <td>{p.minutes_per_game.toFixed(1)}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </>
    )
}

/** Lowercase without accents, so "valanciunas" finds "Valančiūnas". */
function plainText(text: string): string {
    return text
        .normalize("NFKD") // split "č" into "c" plus an accent mark
        .replace(/\p{M}/gu, "") // drop the marks
        .toLowerCase()
}

/** 2025 -> "2025-26" */
function seasonName(startYear: number): string {
    return `${startYear}-${String((startYear + 1) % 100).padStart(2, "0")}`
}
