// Small helpers for showing values as text, shared by several screens.

import type { DraftPick, IdeaPlayer, Injury } from "./api"

/** 62_587_158 -> "$62.6M". null (no contract) -> "-". */
export function formatSalary(salary: number | null): string {
    if (salary === null) {
        return "-"
    }

    return `$${(salary / 1_000_000).toFixed(1)}M`
}

/** A value that can go below zero, with its sign in front: -34_900_000 -> "-$34.9M", 7_900_000 -> "+$7.9M". */
export function formatValue(value: number): string {
    const sign = value < 0 ? "-" : "+"
    return sign + formatSalary(Math.abs(value))
}

/** "Torn ACL (major)". A minor injury shows just its name, because it leaves no after-effects. */
export function formatInjury(injury: Injury): string {
    return injury.severity === "minor" ? injury.injury_type : `${injury.injury_type} (${injury.severity})`
}

/** One side of a trade: "Moses Moody ($12.5M), GSW 2029 first-round pick", or "-" if it sends nothing. */
export function formatAssets(players: IdeaPlayer[], picks: DraftPick[]): string {
    const names = [...players.map((p) => `${p.name} (${formatSalary(p.salary_this_season)})`), ...picks.map((p) => p.name)]
    return names.join(", ") || "-"
}
