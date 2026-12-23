// Player Finder: search every team's players, then start a trade for one.
//
//  Name [        ]  Position [Any v]  Max age [  ]  Max salary [  ] M
//  [ ] Healthy only   [Search]
//
//  12 players found
//  Name          Team  Position  Age  Salary  Years  Injury
//  Nikola Jokić  DEN   C         31   $59.0M  2              [Trade for]

import { useState, type FormEvent } from "react"
import { searchPlayers, type FoundPlayer, type PlayerFilters, type Team } from "./api"
import { formatInjury, formatSalary } from "./format"
import { type TradeStart } from "./ProposeTrade"
import { useSave } from "./save"

type Props = { myTeam: Team; onTrade: (start: TradeStart) => void }

export default function PlayerFinder({ myTeam, onTrade }: Props) {
    const { saveId } = useSave()

    // What's typed in the form. Inputs always hold text, so these are strings
    // ("" = not filled in); search() turns them into numbers.
    const [name, setName] = useState("")
    const [position, setPosition] = useState("")
    const [maxAge, setMaxAge] = useState("")
    const [maxSalary, setMaxSalary] = useState("") // in millions
    const [healthyOnly, setHealthyOnly] = useState(false)

    const [players, setPlayers] = useState<FoundPlayer[] | null>(null) // null = no search yet
    const [error, setError] = useState<string | null>(null)
    const [searching, setSearching] = useState(false)

    function search(e: FormEvent) {
        e.preventDefault() // a form normally reloads the page; we don't want that

        const filters: PlayerFilters = {}
        if (saveId !== null) filters.save_id = saveId
        if (name.trim()) filters.name = name.trim()
        if (position) filters.position = position
        if (maxAge) filters.max_age = Number(maxAge)
        if (maxSalary) filters.max_salary = Math.round(Number(maxSalary) * 1_000_000)
        if (healthyOnly) filters.healthy_only = true

        setSearching(true)
        setError(null)
        searchPlayers(filters)
            .then(setPlayers)
            .catch((e: Error) => {
                setPlayers(null)
                setError(e.message)
            })
            .finally(() => setSearching(false))
    }

    return (
        <>
            <h2>Player Finder</h2>

            {/* A real <form>, so pressing Enter in any box searches too. */}
            <form onSubmit={search}>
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
                    <label>
                        Max age{" "}
                        <input type="number" min={18} max={50} value={maxAge} onChange={(e) => setMaxAge(e.target.value)} />
                    </label>{" "}
                    <label>
                        Max salary ($M){" "}
                        <input
                            type="number"
                            min={0}
                            max={100}
                            step={0.1}
                            value={maxSalary}
                            onChange={(e) => setMaxSalary(e.target.value)}
                        />
                    </label>{" "}
                    <label>
                        <input type="checkbox" checked={healthyOnly} onChange={(e) => setHealthyOnly(e.target.checked)} />{" "}
                        Healthy only
                    </label>
                </p>
                <button disabled={searching}>{searching ? "Searching..." : "Search"}</button>
            </form>

            {error && <p className="bad">Could not search: {error}</p>}
            {players && <Results players={players} myTeam={myTeam} onTrade={onTrade} />}
        </>
    )
}

function Results({ players, myTeam, onTrade }: { players: FoundPlayer[] } & Props) {
    if (players.length === 0) return <p>No players match. Try fewer filters.</p>

    return (
        <>
            <p>
                {players.length} {players.length === 1 ? "player" : "players"} found, highest salary first
            </p>
            <table>
                <thead>
                    <tr>
                        <th>Name</th>
                        <th>Team</th>
                        <th>Position</th>
                        <th>Age</th>
                        <th>Salary</th>
                        <th>Years</th>
                        <th>Injury</th>
                        <th></th>
                    </tr>
                </thead>
                <tbody>
                    {players.map((p) => (
                        <tr key={p.nba_player_id}>
                            <td>{p.name}</td>
                            <td>{p.team}</td>
                            <td>{p.position}</td>
                            <td>{p.age}</td>
                            <td>{formatSalary(p.salary_this_season)}</td>
                            <td>{p.contract_years_left}</td>
                            <td className="bad">{p.injury && formatInjury(p.injury)}</td>
                            <td>
                                {p.team === myTeam.abbreviation ? (
                                    "Your player"
                                ) : (
                                    <button
                                        onClick={() =>
                                            onTrade({ otherAbbr: p.team, mySends: [], theirSends: [p.nba_player_id], myPicks: [], theirPicks: [] })
                                        }
                                    >
                                        Trade for
                                    </button>
                                )}
                            </td>
                        </tr>
                    ))}
                </tbody>
            </table>
        </>
    )
}
