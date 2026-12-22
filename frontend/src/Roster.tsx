// The roster viewer: a card for the selected player (photo top left), and the
// whole roster in a table below it. Click a row to show that player in the card.
//
// +---------+  Stephen Curry
// |  photo  |  G · Age 38
// |         |  $62.6M this season · 3 years left
// +---------+  Healthy
// -------------------------------------------------
//  Name               Position  Age  Salary   Years  Injury
//  Jimmy Butler III   F         37   $56.8M   1      Knee
//  Stephen Curry      G         38   $62.6M   3        <- bold = selected

import { useState } from "react"
import { type RosterPlayer } from "./api"
import { formatInjury, formatSalary } from "./format"
import { useRoster } from "./useRoster"

// Player photos come from the NBA's own website, by player id.
const PHOTO_URL = "https://cdn.nba.com/headshots/nba/latest/260x190/"

export default function Roster({ team }: { team: string }) {
    const { loading, players, error } = useRoster(team)
    const [selectedId, setSelectedId] = useState<number | null>(null)

    if (loading) return <p>Loading roster...</p>
    if (error) return <p className="bad">Could not load the roster: {error}</p>
    if (players.length === 0) return <p>No players found.</p>

    // The clicked player, or the first one if nothing is clicked yet (or the
    // clicked player belongs to the team you were looking at before).
    // `??` means "if the left side is null/undefined, use the right side".
    const selected = players.find((p) => p.nba_player_id === selectedId) ?? players[0]

    return (
        <>
            <PlayerCard player={selected} />

            <table>
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Position</th>
                        <th>Age</th>
                        <th>Salary</th>
                        <th>Years</th>
                        <th>Injury</th>
                    </tr>
                </thead>
                <tbody>
                    {players.map((p) => (
                        <tr
                            key={p.nba_player_id}
                            onClick={() => setSelectedId(p.nba_player_id)}
                            style={{
                                fontWeight: p.nba_player_id === selected.nba_player_id ? "bold" : "normal",
                                cursor: "pointer",
                            }}
                        >
                            <td>{p.name}</td>
                            <td>{p.position}</td>
                            <td>{p.age}</td>
                            <td>{formatSalary(p.salary_this_season)}</td>
                            <td>{p.contract_years_left}</td>
                            <td>{p.injury && formatInjury(p.injury)}</td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </>
    )
}

/** The selected player's photo and details. */
function PlayerCard({ player }: { player: RosterPlayer }) {
    const injury = player.injury

    return (
        <table style={{ marginBottom: 16 }}>
            <tbody>
                <tr>
                    <td style={{ width: 260, height: 190, padding: 0 }}>
                        {/* key: a new player gets a fresh <img>, so a photo that failed
                            to load for one player doesn't stay hidden for the next */}
                        <img
                            key={player.nba_player_id}
                            src={`${PHOTO_URL}${player.nba_player_id}.png`}
                            alt={player.name}
                            width={260}
                            height={190}
                            onError={(e) => {
                                e.currentTarget.style.visibility = "hidden" // no photo for this player
                            }}
                        />
                    </td>
                    <td style={{ verticalAlign: "top", minWidth: 280 }}>
                        <h2 style={{ marginTop: 4 }}>{player.name}</h2>
                        <p>
                            {player.position} · Age {player.age}
                        </p>
                        <p>
                            {player.salary_this_season === null
                                ? "No contract"
                                : `${formatSalary(player.salary_this_season)} this season · ${player.contract_years_left} ${
                                      player.contract_years_left === 1 ? "year" : "years"
                                  } left`}
                        </p>
                        <p className={injury ? "bad" : "good"}>
                            {injury
                                ? `${injury.status}: ${formatInjury(injury)}${
                                      injury.expected_return_date ? `, back ${formatDate(injury.expected_return_date)}` : ", no return date"
                                  }`
                                : "Healthy"}
                        </p>
                    </td>
                </tr>
            </tbody>
        </table>
    )
}

/** "2027-01-15" -> "Jan 15". Built from the parts so the time zone can't shift the day. */
function formatDate(isoDate: string): string {
    const [year, month, day] = isoDate.split("-").map(Number)
    return new Date(year, month - 1, day).toLocaleDateString("en-US", { month: "short", day: "numeric" })
}
