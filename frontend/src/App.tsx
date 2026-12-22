// The whole app: three screens, like a game's menus.
//
//   start  -> "New League" / "Continue"
//   pick   -> the 30 teams in a grid; click yours
//   office -> the front office: a menu (Roster, Propose Trade, ...) and the chosen screen
//
// Your team is saved in the browser (localStorage), so "Continue" brings you
// back to it next time, even after closing the tab.

import { useEffect, useState } from "react"
import { getTeams, type Team } from "./api"
import FrontOffice from "./FrontOffice"
import TeamGrid from "./TeamGrid"

const SAVE_KEY = "nba-trade-gm:team" // where the save lives in localStorage

// The free server goes to sleep when nobody's using it, and takes about a minute to
// wake up. If the first request fails while it does, try again a few times.
const RETRY_EVERY_MS = 5000
const MAX_TRIES = 12
const SLOW_AFTER_MS = 3000 // then tell the visitor why they're waiting

type Screen = "start" | "pick" | "office"

export default function App() {
  const [teams, setTeams] = useState<Team[]>([])
  const [error, setError] = useState<string | null>(null)
  const [slow, setSlow] = useState(false)
  const [screen, setScreen] = useState<Screen>("start")
  // The saved team's abbreviation, read once when the app starts.
  // (Passing a function to useState runs it only on the first render.)
  const [savedTeam, setSavedTeam] = useState<string | null>(() => localStorage.getItem(SAVE_KEY))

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
    localStorage.setItem(SAVE_KEY, team.abbreviation)
    setSavedTeam(team.abbreviation)
    setScreen("office")
  }

  const myTeam = teams.find((t) => t.abbreviation === savedTeam)

  if (error) return <p className="bad">Could not reach the server ({error}). Try again in a minute.</p>
  if (teams.length === 0) {
    return <p>{slow ? "Waking up the server. This can take about a minute..." : "Loading..."}</p>
  }

  if (screen === "pick") {
    return <TeamGrid teams={teams} onPick={startLeague} onBack={() => setScreen("start")} />
  }

  if (screen === "office" && myTeam) {
    return <FrontOffice team={myTeam} teams={teams} onExit={() => setScreen("start")} />
  }

  // The start screen
  return (
    <>
      <h1>NBA Trade GM</h1>
      <p>Run a front office. Propose trades. Find out what the other GMs really think.</p>
      <hr />
      <p>
        <button onClick={() => setScreen("pick")}>New League</button>{" "}
        {myTeam && (
          <button onClick={() => setScreen("office")}>
            Continue: {myTeam.city} {myTeam.nickname}
          </button>
        )}
      </p>
      <hr />
      <p>
        <small>
          A fan-made student project, not affiliated with the NBA. Data from NBA.com,
          Basketball-Reference, SalarySwish and ESPN, partly through cap-lab.
        </small>
      </p>
    </>
  )
}
