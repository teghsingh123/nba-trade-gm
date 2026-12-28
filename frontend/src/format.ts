// Small helpers for showing values as text, shared by several screens.

import type { DraftPick, FinderResult, IdeaPlayer, Injury, TradeIdea } from "./api"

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

/** The sentence above the Trade Finder's table. Trades your own GM would sign too come first. */
export function resultText(result: FinderResult, goal: "get" | "shop"): string {
    const { total, ideas } = result
    const one = total === 1
    const found =
        goal === "get" ? `Their GM would accept ${total} ${one ? "offer" : "offers"}` : `${total} ${one ? "team" : "teams"} would deal`
    const showing = total > ideas.length ? ` (showing the ${ideas.length} fairest)` : ""

    const good = ideas.filter((idea) => idea.good_for_you).length
    if (good === 0) return `${found}${showing}, but you'd lose value or gain too little.`
    if (good === ideas.length) return `${found}${showing}, and you'd gain value too.`
    return `${found}${showing}. The first ${good === 1 ? "one is" : `${good} are`} good for you too.`
}

/** One Trade Finder trade as plain text, for pasting somewhere else. */
export function tradeText(idea: TradeIdea, myAbbr: string): string {
    return [
        `${myAbbr} sends: ${formatAssets(idea.you_send, idea.you_send_picks)}`,
        `${idea.other_team} sends: ${formatAssets(idea.you_get, idea.you_get_picks)}`,
        `Value to ${myAbbr}: ${formatValue(idea.your_net)}`,
        `Value to ${idea.other_team}: ${formatValue(idea.their_net)}`,
    ].join("\n")
}

/** Several trades as plain text, numbered, with a blank line between them. */
export function tradesText(ideas: TradeIdea[], myAbbr: string): string {
    return ideas.map((idea, i) => `${i + 1}. ${tradeText(idea, myAbbr)}`).join("\n\n")
}

/** A moment in the visitor's own time zone: "2026-12-28T01:09:00Z" -> "Dec 27, 5:09 PM" in California. */
export function formatTime(moment: string, timeZone?: string): string {
    return new Date(moment).toLocaleString("en-US", {
        month: "short",
        day: "numeric",
        hour: "numeric",
        minute: "2-digit",
        timeZone,
    })
}
