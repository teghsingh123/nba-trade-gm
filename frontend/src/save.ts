// Which save is open. Every screen needs this, so instead of passing it down through
// each component, App puts it in a "context" and any component below can read it with
// useSave().

import { createContext, useContext } from "react"

export type OpenSave = {
    saveId: string
    tradesMade: number // goes up after each accepted trade, which makes the rosters load again
    onTradeSaved: () => void
}

export const SaveContext = createContext<OpenSave | null>(null)

export function useSave(): OpenSave {
    const save = useContext(SaveContext)
    if (save === null) throw new Error("useSave() only works inside <SaveContext>")
    return save
}

// What the browser remembers between visits. The trades themselves are in the database.
export type StoredSave = { team: string; saveId: string | null }

const SAVE_KEY = "nba-trade-gm:save"
const OLD_KEY = "nba-trade-gm:team" // before real saves, only the team was remembered

export function readStoredSave(): StoredSave | null {
    const stored = localStorage.getItem(SAVE_KEY)
    if (stored) return JSON.parse(stored) as StoredSave
    const oldTeam = localStorage.getItem(OLD_KEY)
    return oldTeam ? { team: oldTeam, saveId: null } : null // gets a real save on Continue
}

export function writeStoredSave(save: StoredSave) {
    localStorage.setItem(SAVE_KEY, JSON.stringify(save))
    localStorage.removeItem(OLD_KEY)
}
