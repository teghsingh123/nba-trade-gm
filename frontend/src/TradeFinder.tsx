// Trade Finder: pick a player and get trades the other GM would say yes to
// and the NBA's salary rules allow.
//
//  (o) Get a player   ( ) Trade away a player
//  Team [Denver Nuggets v]  Player [Nikola Jokić v]
//  Most players in the package [2 v]
//  Don't offer: [x] Lauri Markkanen  [ ] Keyonte George ...
//  [Find trades]
//
//  Good for both teams
//  Team  You send            You get              Your value  Their value
//  DEN   A ($20M), B ($5M)   Nikola Jokić ($59M)  +$12.0M     +$6.1M   [Open trade]
//
//  > 8 more they'd accept, but you'd overpay      (click to open)

import { Fragment, useState } from "react"
import CopyButton from "./CopyButton"
import { findTrades, termsOf, type FinderResult, type Team, type TradeIdea } from "./api"
import { formatAssets, formatSalary, formatValue, splitByGain, tradesText, tradeText } from "./format"
import { type TradeStart } from "./ProposeTrade"
import { useSave } from "./save"
import TradeWhy from "./TradeWhy"
import { useRoster } from "./useRoster"

type Goal = "get" | "shop"
type Props = { myTeam: Team; teams: Team[]; onTrade: (start: TradeStart) => void }

export default function TradeFinder({ myTeam, teams, onTrade }: Props) {
    const { saveId } = useSave()
    const otherTeams = teams.filter((t) => t.abbreviation !== myTeam.abbreviation)

    const [goal, setGoal] = useState<Goal>("get")
    const [otherAbbr, setOtherAbbr] = useState(otherTeams[0].abbreviation)
    const [playerId, setPlayerId] = useState<number | null>(null)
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

    // Any change to the question makes the old answer wrong, so clear it.
    function clearAnswer() {
        setResult(null)
        setError(null)
    }

    function changeGoal(newGoal: Goal) {
        setGoal(newGoal)
        setPlayerId(null)
        clearAnswer()
    }

    function changeTeam(abbr: string) {
        setOtherAbbr(abbr)
        setPlayerId(null)
        clearAnswer()
    }

    function toggleKeep(id: number) {
        setKeep(keep.includes(id) ? keep.filter((x) => x !== id) : [...keep, id])
        clearAnswer()
    }

    function search() {
        if (playerId === null) return
        setSearching(true)
        clearAnswer()
        findTrades({
            team: myTeam.abbreviation,
            player_id: playerId,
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
                        <input type="radio" name="goal" checked={goal === "get"} onChange={() => changeGoal("get")} /> Get a
                        player
                    </label>{" "}
                    <label>
                        <input type="radio" name="goal" checked={goal === "shop"} onChange={() => changeGoal("shop")} />{" "}
                        Trade away a player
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
                            value={playerId ?? ""}
                            onChange={(e) => {
                                setPlayerId(e.target.value ? Number(e.target.value) : null)
                                clearAnswer()
                            }}
                        >
                            <option value="">{choices.loading ? "Loading..." : "Pick a player"}</option>
                            {choices.players.map((p) => (
                                <option key={p.nba_player_id} value={p.nba_player_id}>
                                    {p.name} ({formatSalary(p.salary_this_season)})
                                </option>
                            ))}
                        </select>
                    </label>
                </p>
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
                    <button onClick={search} disabled={playerId === null}>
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
                    : "No team has an offer that works, either because they don't want him or because the salaries don't match."}
            </p>
        )
    }

    const { good, overpay } = splitByGain(result.ideas)
    const table = (ideas: TradeIdea[]) => <IdeaTable ideas={ideas} myAbbr={myAbbr} saveId={saveId} onTrade={onTrade} />

    return (
        <>
            <p>
                {goal === "get"
                    ? `Their GM would accept ${result.total} ${result.total === 1 ? "offer" : "offers"}.`
                    : `${result.total} ${result.total === 1 ? "team" : "teams"} would deal. This is the fairest offer from each.`}{" "}
                {result.total > result.ideas.length && `Showing the ${result.ideas.length} fairest.`}
            </p>
            <p>
                {/* in the order they're shown, so the numbers match the page */}
                <CopyButton text={tradesText([...good, ...overpay], myAbbr)} label="Copy all trades" />
            </p>
            {good.length > 0 ? (
                <>
                    <h3>Good for both teams</h3>
                    {table(good)}
                </>
            ) : (
                <p>None of these are good for you: a GM wants to gain at least $5M.</p>
            )}
            {overpay.length > 0 && (
                <details>
                    <summary>{overpay.length} they'd accept, but you'd gain too little or lose value</summary>
                    {table(overpay)}
                </details>
            )}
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
