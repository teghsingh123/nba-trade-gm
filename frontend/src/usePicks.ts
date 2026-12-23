// The draft picks one team owns. Works just like useRoster (see the notes there).

import { useEffect, useState } from "react"
import { getPicks, type DraftPick } from "./api"
import { useSave } from "./save"

type PicksState = { loading: boolean; picks: DraftPick[]; error: string | null }

export function usePicks(team: string): PicksState {
    const { saveId, tradesMade } = useSave()
    const [loaded, setLoaded] = useState<{ team: string; picks: DraftPick[]; error: string | null } | null>(null)

    useEffect(() => {
        let ignore = false
        getPicks(team, saveId)
            .then((picks) => {
                if (!ignore) setLoaded({ team, picks, error: null })
            })
            .catch((e: Error) => {
                if (!ignore) setLoaded({ team, picks: [], error: e.message })
            })
        return () => {
            ignore = true
        }
    }, [team, saveId, tradesMade])

    if (loaded === null || loaded.team !== team) return { loading: true, picks: [], error: null }
    return { loading: false, picks: loaded.picks, error: loaded.error }
}
