// The whole app: a start screen and two modes, like a game's menus.
//
//   start -> "New League" / "Continue" / "Test Trades"
//
//   League: one team, and the trades you complete are saved
//     pick   -> the 30 teams in a grid; click yours
//     office -> the front office: a menu (Roster, Propose Trade, ...) and the chosen screen
//
//   Test Trades: any team, the real rosters, and nothing is saved
//     test-pick -> the same grid
//     test      -> the same front office, plus a list to switch teams
//
// The browser remembers your save's id (see save.ts), so "Continue" brings you back to
// it next time, even after closing the tab. The trades you made are in the database.

import { useEffect, useState } from "react"
import { createSave, getTeams, type Team } from "./api"
import FrontOffice from "./FrontOffice"
import { NO_SAVE, readStoredSave, SaveContext, writeStoredSave, type StoredSave } from "./save"
import DataUpdated from "./DataUpdated"
import TeamGrid from "./TeamGrid"

// The free server goes to sleep when nobody's using it, and takes about a minute to
// wake up. If the first request fails while it does, try again a few times.
const RETRY_EVERY_MS = 5000
const MAX_TRIES = 12
const SLOW_AFTER_MS = 3000 // then tell the visitor why they're waiting

type Screen = "start" | "pick" | "office" | "test-pick" | "test"

export default function App() {
  const [teams, setTeams] = useState<Team[]>([])
  const [error, setError] = useState<string | null>(null)
  const [slow, setSlow] = useState(false)
  const [screen, setScreen] = useState<Screen>("start")
  // The save this browser remembers, read once when the app starts.
  // (Passing a function to useState runs it only on the first render.)
  const [save, setSave] = useState<StoredSave | null>(readStoredSave)
  const [testTeam, setTestTeam] = useState<Team | null>(null) // who you are in Test Trades
  const [tradesMade, setTradesMade] = useState(0)
  const [starting, setStarting] = useState(false)
  const [startError, setStartError] = useState<string | null>(null)

  useEffect(() => {
    let stopped = false
    let retryTimer: number | undefined
    const slowTimer = window.setTimeout(() => setSlow(true), SLOW_AFTER_MS)

    function load(triesLeft: number) {
      getTeams()
        .then((loaded) => {
          if (!stopped) setTeams(loaded)
        })
        .catch((e: Error) => {
          if (stopped) return
          if (triesLeft > 1) {
            retryTimer = window.setTimeout(() => load(triesLeft - 1), RETRY_EVERY_MS)
          } else {
            setError(e.message)
          }
        })
    }
    load(MAX_TRIES)

    // React runs this when the page goes away, so no timer is left running.
    return () => {
      stopped = true
      window.clearTimeout(slowTimer)
      window.clearTimeout(retryTimer)
    }
  }, [])

  function startLeague(team: Team) {
    setStarting(true)
    setStartError(null)
    createSave(team.abbreviation)
      .then((created) => {
        const newSave = { team: created.team, saveId: created.save_id }
        writeStoredSave(newSave)
        setSave(newSave)
        setScreen("office")
      })
      .catch((e: Error) => setStartError(e.message))
      .finally(() => setStarting(false))
  }

  function newLeague() {
    // There's room for one save, so don't throw away someone's trades by accident.
    if (save?.saveId && !window.confirm("Start over? You'll lose the trades in your current league.")) return
    setStartError(null)
    setScreen("pick")
  }

  function continueLeague(team: Team) {
    if (save?.saveId) setScreen("office")
    else startLeague(team) // from before real saves: only the team was remembered
  }

  const myTeam = teams.find((t) => t.abbreviation === save?.team)
  const startMessage = startError ? (
    <p className="bad">Could not start the league: {startError}</p>
  ) : (
    starting && <p>Starting your league...</p>
  )

  if (error) return <p className="bad">Could not reach the server ({error}). Try again in a minute.</p>
  if (teams.length === 0) {
    return <p>{slow ? "Waking up the server. This can take about a minute..." : "Loading..."}</p>
  }

  if (screen === "pick") {
    return (
      <>
        {startMessage}
        <fieldset disabled={starting} style={{ border: "none", padding: 0, margin: 0 }}>
          <TeamGrid teams={teams} onPick={startLeague} onBack={() => setScreen("start")} />
        </fieldset>
      </>
    )
  }

  if (screen === "office" && myTeam && save?.saveId) {
    return (
      <SaveContext value={{ saveId: save.saveId, tradesMade, onTradeSaved: () => setTradesMade((n) => n + 1) }}>
        <FrontOffice team={myTeam} teams={teams} onExit={() => setScreen("start")} />
      </SaveContext>
    )
  }

  if (screen === "test-pick") {
    return (
      <TeamGrid
        teams={teams}
        onPick={(team) => {
          setTestTeam(team)
          setScreen("test")
        }}
        onBack={() => setScreen("start")}
      />
    )
  }

  if (screen === "test" && testTeam) {
    return (
      <SaveContext value={NO_SAVE}>
        <FrontOffice team={testTeam} teams={teams} onExit={() => setScreen("start")} onChangeTeam={setTestTeam} />
      </SaveContext>
    )
  }

  // The start screen
  return (
    <>
      <h1>NBA Trade GM</h1>
      <p>Run a front office. Propose trades. Find out what the other GMs really think.</p>
      <hr />
      <h2>League</h2>
      <p>Run one team. The trades you complete are saved.</p>
      <p>
        <button onClick={newLeague} disabled={starting}>
          New League
        </button>{" "}
        {myTeam && (
          <button onClick={() => continueLeague(myTeam)} disabled={starting}>
            Continue: {myTeam.city} {myTeam.nickname}
          </button>
        )}
      </p>
      {startMessage}
      <h2>Test Trades</h2>
      <p>Try any trade for any team with the real rosters, and see what's out there. Nothing is saved.</p>
      <p>
        <button onClick={() => setScreen("test-pick")} disabled={starting}>
          Test Trades
        </button>
      </p>
      <hr />
      <DataUpdated />
      <p>
        <small>
          A fan-made student project, not affiliated with the NBA. Data from NBA.com,
          Basketball-Reference, SalarySwish and ESPN, partly through cap-lab.
        </small>
      </p>
    </>
  )
}
