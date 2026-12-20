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

type Screen = "start" | "pick" | "office"

export default function App() {
  const [teams, setTeams] = useState<Team[]>([])
  const [error, setError] = useState<string | null>(null)
  const [screen, setScreen] = useState<Screen>("start")
  // The saved team's abbreviation, read once when the app starts.
  // (Passing a function to useState runs it only on the first render.)
  const [savedTeam, setSavedTeam] = useState<string | null>(() => localStorage.getItem(SAVE_KEY))

  useEffect(() => {
    getTeams()
      .then(setTeams)
      .catch((e: Error) => setError(e.message))
  }, [])

  function startLeague(team: Team) {
    localStorage.setItem(SAVE_KEY, team.abbreviation)
    setSavedTeam(team.abbreviation)
    setScreen("office")
  }

  const myTeam = teams.find((t) => t.abbreviation === savedTeam)

  if (error) return <p className="bad">Could not reach the API: {error}. Is uvicorn running?</p>
  if (teams.length === 0) return <p>Loading...</p>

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
    </>
  )
}
