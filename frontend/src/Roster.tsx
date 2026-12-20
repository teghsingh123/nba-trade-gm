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

import { useEffect, useState } from "react"
import { getRoster, type RosterPlayer } from "./api"

// Player photos come from the NBA's own website, by player id.
const PHOTO_URL = "https://cdn.nba.com/headshots/nba/latest/260x190/"

export default function Roster({ team }: { team: string }) {
    // What the last request brought back, and for WHICH team. Remembering the
    // team lets us work out "still loading" instead of storing it separately.
    const [loaded, setLoaded] = useState<{ team: string; players: RosterPlayer[]; error: string | null } | null>(null)
    const [selectedId, setSelectedId] = useState<number | null>(null)

    useEffect(() => {
        // If the team changes before this request finishes, `ignore` makes sure
        // the old team's answer can't overwrite the new one when it arrives late.
        let ignore = false
        getRoster(team)
            .then((players) => {
                if (!ignore) setLoaded({ team, players, error: null })
            })
            .catch((e: Error) => {
                if (!ignore) setLoaded({ team, players: [], error: e.message })
            })
        // A function returned from useEffect runs when the effect is replaced
        // (here: when `team` changes) or the component disappears.
        return () => {
            ignore = true
        }
    }, [team])

    // Still loading = we have nothing yet, or what we have is for another team.
    if (loaded === null || loaded.team !== team) return <p>Loading roster...</p>
    if (loaded.error) return <p className="bad">Could not load the roster: {loaded.error}</p>
    const players = loaded.players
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
                            <td>{p.injury?.injury_type}</td>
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
                                ? `${injury.status}: ${injury.injury_type}${
                                      injury.expected_return_date ? `, back ${formatDate(injury.expected_return_date)}` : ""
                                  }`
                                : "Healthy"}
                        </p>
                    </td>
                </tr>
            </tbody>
        </table>
    )
}

function formatSalary(salary: number | null): string {
    if (salary === null) {
        return "-"
    }

    return `$${(salary / 1_000_000).toFixed(1)}M`
}

/** "2027-01-15" -> "Jan 15". Built from the parts so the time zone can't shift the day. */
function formatDate(isoDate: string): string {
    const [year, month, day] = isoDate.split("-").map(Number)
    return new Date(year, month - 1, day).toLocaleDateString("en-US", { month: "short", day: "numeric" })
}
