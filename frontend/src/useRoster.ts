// A custom hook: a function whose name starts with "use" and that calls React's
// own hooks inside it. It lets several components share the same loading logic.
// Here: give it a team, get back that team's players (or loading / an error).

import { useEffect, useState } from "react"
import { getRoster, type RosterPlayer } from "./api"
import { useSave } from "./save"

type RosterState = { loading: boolean; players: RosterPlayer[]; error: string | null }

export function useRoster(team: string): RosterState {
    const { saveId, tradesMade } = useSave()
    // What the last request brought back, and for WHICH team. Remembering the
    // team lets us work out "still loading" instead of storing it separately.
    const [loaded, setLoaded] = useState<{ team: string; players: RosterPlayer[]; error: string | null } | null>(null)

    useEffect(() => {
        // If the team changes before this request finishes, `ignore` makes sure
        // the old team's answer can't overwrite the new one when it arrives late.
        let ignore = false
        getRoster(team, saveId)
            .then((players) => {
                if (!ignore) setLoaded({ team, players, error: null })
            })
            .catch((e: Error) => {
                if (!ignore) setLoaded({ team, players: [], error: e.message })
            })
        // A function returned from useEffect runs when the effect is replaced
        // (here: when `team` changes or a trade is made) or the component disappears.
        return () => {
            ignore = true
        }
    }, [team, saveId, tradesMade])

    // Still loading = we have nothing yet, or what we have is for another team.
    if (loaded === null || loaded.team !== team) return { loading: true, players: [], error: null }
    return { loading: false, players: loaded.players, error: loaded.error }
}
