// Trade Finder: pick a player (or several from one team) and get trades the other GM would say yes to
// and the NBA's salary rules allow.
//
//  (o) Get players   ( ) Trade away players
//  Team [Denver Nuggets v]  Player [Add another player v]
//  Nikola Jokić ($59.0M) [Remove]
//  Most players in the package [2 v]
//  Don't offer: [x] Lauri Markkanen  [ ] Keyonte George ...
//  [Find trades]
//
//  17 teams would deal. The first 3 are good for you too.  [Copy all trades]
//  Team  You send            You get              Your value  Their value
//  DEN   A ($20M), B ($5M)   Nikola Jokić ($59M)  +$12.0M     +$6.1M   [Open trade]

import { Fragment, useState } from "react"
import CopyButton from "./CopyButton"
import { findTrades, termsOf, type FinderResult, type Team, type TradeIdea } from "./api"
import { formatAssets, formatSalary, formatValue, resultText, tradesText, tradeText } from "./format"
import { type TradeStart } from "./ProposeTrade"
import { useSave } from "./save"
import TradeWhy from "./TradeWhy"
import { useRoster } from "./useRoster"

type Goal = "get" | "shop"

const MAX_PACKAGE = 4 // most players you can ask for or trade away in one deal

type Props = { myTeam: Team; teams: Team[]; onTrade: (start: TradeStart) => void }

export default function TradeFinder({ myTeam, teams, onTrade }: Props) {
    const { saveId } = useSave()
    const otherTeams = teams.filter((t) => t.abbreviation !== myTeam.abbreviation)

    const [goal, setGoal] = useState<Goal>("get")
    const [otherAbbr, setOtherAbbr] = useState(otherTeams[0].abbreviation)
    const [playerIds, setPlayerIds] = useState<number[]>([]) // everyone here goes in the same deal
    const [maxPlayers, setMaxPlayers] = useState(2)
    const [keep, setKeep] = useState<number[]>([]) // my players not to offer

    const [usePicks, setUsePicks] = useState(true)
    const [useConditions, setUseConditions] = useState(true) // protections, swaps, better/worse of two

    const [result, setResult] = useState<FinderResult | null>(null)
    const [error, setError] = useState<string | null>(null)
    const [searching, setSearching] = useState(false)

    const mine = useRoster(myTeam.abbreviation)
    const theirs = useRoster(otherAbbr)
    const choices = goal === "get" ? theirs : mine // whose players the Player list shows
    const picked = choices.players.filter((p) => playerIds.includes(p.nba_player_id))

    // Any change to the question makes the old answer wrong, so clear it.
    function clearAnswer() {
        setResult(null)
        setError(null)
    }

    function changeGoal(newGoal: Goal) {
        setGoal(newGoal)
        setPlayerIds([])
        clearAnswer()
    }

    function changeTeam(abbr: string) {
        setOtherAbbr(abbr)
        setPlayerIds([])
        clearAnswer()
    }

    function changePlayers(ids: number[]) {
        setPlayerIds(ids)
        clearAnswer()
    }

    function toggleKeep(id: number) {
        setKeep(keep.includes(id) ? keep.filter((x) => x !== id) : [...keep, id])
        clearAnswer()
    }

    function search() {
        const [first, ...others] = playerIds
        if (first === undefined) return
        setSearching(true)
        clearAnswer()
        findTrades({
            team: myTeam.abbreviation,
            player_id: first,
            with_players: others,
            max_players: maxPlayers,
            keep,
            use_picks: usePicks,
            use_conditions: useConditions,
            save_id: saveId,
        })
            .then(setResult)
            .catch((e: Error) => setError(e.message))
            .finally(() => setSearching(false))
    }

    return (
        <>
            <h2>Trade Finder</h2>

            {/* disabled while searching, so the answer always matches the form.
                A fieldset switches off everything inside it at once. */}
            <fieldset disabled={searching} style={{ border: "none", padding: 0, margin: 0 }}>
                <p>
                    <label>
                        <input type="radio" name="goal" checked={goal === "get"} onChange={() => changeGoal("get")} /> Get
                        players
                    </label>{" "}
                    <label>
                        <input type="radio" name="goal" checked={goal === "shop"} onChange={() => changeGoal("shop")} />{" "}
                        Trade away players
                    </label>
                </p>

                <p>
                    {goal === "get" && (
                        <label>
                            Team{" "}
                            <select value={otherAbbr} onChange={(e) => changeTeam(e.target.value)}>
                                {otherTeams.map((t) => (
                                    <option key={t.abbreviation} value={t.abbreviation}>
                                        {t.city} {t.nickname}
                                    </option>
                                ))}
                            </select>{" "}
                        </label>
                    )}
                    <label>
                        Player{" "}
                        <select
                            value=""
                            disabled={picked.length >= MAX_PACKAGE}
                            onChange={(e) => changePlayers([...playerIds, Number(e.target.value)])}
                        >
                            <option value="" disabled>
                                {choices.loading ? "Loading..." : picked.length ? "Add another player" : "Pick a player"}
                            </option>
                            {choices.players
                                .filter((p) => !playerIds.includes(p.nba_player_id))
                                .map((p) => (
                                    <option key={p.nba_player_id} value={p.nba_player_id}>
                                        {p.name} ({formatSalary(p.salary_this_season)})
                                    </option>
                                ))}
                        </select>
                    </label>
                </p>
                {picked.length > 0 && (
                    <ul>
                        {picked.map((p) => (
                            <li key={p.nba_player_id}>
                                {p.name} ({formatSalary(p.salary_this_season)}){" "}
                                <button onClick={() => changePlayers(playerIds.filter((id) => id !== p.nba_player_id))}>
                                    Remove
                                </button>
                            </li>
                        ))}
                    </ul>
                )}
                {choices.error && <p className="bad">Could not load the roster: {choices.error}</p>}

                <p>
                    <label>
                        {goal === "get" ? "Most players you'd send" : "Most players you'd get back"}{" "}
                        <select
                            value={maxPlayers}
                            onChange={(e) => {
                                setMaxPlayers(Number(e.target.value))
                                clearAnswer()
                            }}
                        >
                            <option value={1}>1</option>
                            <option value={2}>2</option>
                            <option value={3}>3</option>
                        </select>
                    </label>
                </p>

                <p>
                    <label>
                        <input
                            type="checkbox"
                            checked={usePicks}
                            onChange={(e) => {
                                setUsePicks(e.target.checked)
                                clearAnswer()
                            }}
                        />{" "}
                        Use draft picks to even out trades
                    </label>
                    {usePicks && (
                        <>
                            <br />
                            <label>
                                <input
                                    type="checkbox"
                                    checked={useConditions}
                                    onChange={(e) => {
                                        setUseConditions(e.target.checked)
                                        clearAnswer()
                                    }}
                                />{" "}
                                Allow protections and swaps on those picks
                            </label>
                        </>
                    )}
                </p>

                {goal === "get" && (
                    <>
                        <p>Don't offer these players:</p>
                        <div className="keep-list">
                            {mine.players.map((p) => (
                                <label key={p.nba_player_id}>
                                    <input
                                        type="checkbox"
                                        checked={keep.includes(p.nba_player_id)}
                                        onChange={() => toggleKeep(p.nba_player_id)}
                                    />{" "}
                                    {p.name}
                                </label>
                            ))}
                        </div>
                    </>
                )}

                <p>
                    <button onClick={search} disabled={playerIds.length === 0}>
                        {searching ? "Searching..." : "Find trades"}
                    </button>
                </p>
            </fieldset>

            {error && <p className="bad">Could not search: {error}</p>}
            {result && <Ideas result={result} goal={goal} myAbbr={myTeam.abbreviation} saveId={saveId} onTrade={onTrade} />}
        </>
    )
}

type IdeasProps = {
    result: FinderResult
    goal: Goal
    myAbbr: string
    saveId: string | null
    onTrade: Props["onTrade"]
}

function Ideas({ result, goal, myAbbr, saveId, onTrade }: IdeasProps) {
    if (result.ideas.length === 0) {
        return (
            <p>
                {goal === "get"
                    ? "No offer works: their GM turns it down, or the salaries don't match. Try more players, or protect fewer."
                    : "No team has an offer that works, either because they don't want what you're sending or because the salaries don't match."}
            </p>
        )
    }

    return (
        <>
            <p>
                {resultText(result, goal)} <CopyButton text={tradesText(result.ideas, myAbbr)} label="Copy all trades" />
            </p>
            <IdeaTable ideas={result.ideas} myAbbr={myAbbr} saveId={saveId} onTrade={onTrade} />
        </>
    )
}

type IdeaTableProps = Omit<IdeasProps, "result" | "goal"> & { ideas: TradeIdea[] }

function IdeaTable({ ideas, myAbbr, saveId, onTrade }: IdeaTableProps) {
    return (
        <table>
            <thead>
                <tr>
                    <th>Team</th>
                    <th>You send</th>
                    <th>You get</th>
                    <th>Value to you</th>
                    <th>Value to them</th>
                    <th></th>
                </tr>
            </thead>
            <tbody>
                {ideas.map((idea) => {
                    const mySends = idea.you_send.map((p) => p.nba_player_id)
                    const theirSends = idea.you_get.map((p) => p.nba_player_id)
                    const myPicks = idea.you_send_picks.map((p) => p.pick_id)
                    const theirPicks = idea.you_get_picks.map((p) => p.pick_id)
                    const terms = termsOf([...idea.you_send_picks, ...idea.you_get_picks])
                    return (
                        // the ids together are unique to each trade, so they make a good key
                        <Fragment key={[...mySends, "for", ...theirSends].join("-")}>
                            <tr>
                                <td>{idea.other_team}</td>
                                <td>{formatAssets(idea.you_send, idea.you_send_picks)}</td>
                                <td>{formatAssets(idea.you_get, idea.you_get_picks)}</td>
                                <td className={idea.your_net >= 0 ? "good" : "bad"}>{formatValue(idea.your_net)}</td>
                                <td>{formatValue(idea.their_net)}</td>
                                <td>
                                    <button
                                        onClick={() =>
                                            onTrade({
                                                otherAbbr: idea.other_team,
                                                mySends,
                                                theirSends,
                                                myPicks,
                                                theirPicks,
                                                terms,
                                            })
                                        }
                                    >
                                        Open trade
                                    </button>{" "}
                                    <CopyButton text={tradeText(idea, myAbbr)} label="Copy" />
                                </td>
                            </tr>
                            <tr>
                                <td colSpan={6}>
                                    <TradeWhy
                                        trade={{
                                            team_a: myAbbr,
                                            team_a_sends: mySends,
                                            team_b: idea.other_team,
                                            team_b_sends: theirSends,
                                            team_a_picks: myPicks,
                                            team_b_picks: theirPicks,
                                            pick_terms: terms,
                                            save_id: saveId,
                                            complete: false,
                                        }}
                                    />
                                </td>
                            </tr>
                        </Fragment>
                    )
                })}
            </tbody>
        </table>
    )
}
