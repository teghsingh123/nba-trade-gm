// The draft picks one team owns. Works just like useRoster (see the notes there).

import { useEffect, useState } from "react"
import { getPicks, type DraftPick } from "./api"

type PicksState = { loading: boolean; picks: DraftPick[]; error: string | null }

export function usePicks(team: string): PicksState {
    const [loaded, setLoaded] = useState<{ team: string; picks: DraftPick[]; error: string | null } | null>(null)

    useEffect(() => {
        let ignore = false
        getPicks(team)
            .then((picks) => {
                if (!ignore) setLoaded({ team, picks, error: null })
            })
            .catch((e: Error) => {
                if (!ignore) setLoaded({ team, picks: [], error: e.message })
            })
        return () => {
            ignore = true
        }
    }, [team])

    if (loaded === null || loaded.team !== team) return { loading: true, picks: [], error: null }
    return { loading: false, picks: loaded.picks, error: loaded.error }
}
