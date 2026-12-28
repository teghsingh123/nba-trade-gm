import { expect, test } from "vitest"
import { formatAssets, formatInjury, formatSalary, formatTime, formatValue, resultText, tradesText, tradeText } from "./format"

test("shows a salary in millions", () => {
    expect(formatSalary(62_587_158)).toBe("$62.6M")
})

test("shows - when no contract", () => {
    expect(formatSalary(null)).toBe("-")
})

test("puts sign in front of value", () => {
    expect(formatValue(7_900_000)).toBe("+$7.9M")
    expect(formatValue(-34_900_000)).toBe("-$34.9M")
    expect(formatValue(0)).toBe("+$0.0M")
})

test("shows the severity of a serious injury", () => {
    const injury = {
        injury_type: "Torn ACL",
        severity: "major" as const,
        status: "out",
        expected_return_date: null,
    }
    expect(formatInjury(injury)).toBe("Torn ACL (major)")
})

test("shows only the name of a minor injury", () => {
    const injury = {
        injury_type: "Ankle sprain",
        severity: "minor" as const,
        status: "out",
        expected_return_date: null,
    }
    expect(formatInjury(injury)).toBe("Ankle sprain")
})

test("shows - when a team sends nothing", () => {
    expect(formatAssets([], [])).toBe("-")
})

test("lists players first, then picks", () => {
    const player = { nba_player_id: 1, name: "Moses Moody", salary_this_season: 12_500_000 }
    const pick = {
        pick_id: 1,
        draft_year: 2029,
        round: 1,
        origin: "GSW",
        name: "GSW 2029 first-round pick",
        tradable: true,
        note: null,
        protected_top: null,
        swap: false,
        pair_pick_id: null,
        pair_better: false,
    }
    expect(formatAssets([player], [pick])).toBe("Moses Moody ($12.5M), GSW 2029 first-round pick")
})

test("says how many trades are good for you", () => {
    const idea = (good_for_you: boolean) => ({
        other_team: "IND",
        you_send: [],
        you_get: [],
        you_send_picks: [],
        you_get_picks: [],
        your_net: 6_000_000,
        their_net: 6_000_000,
        good_for_you,
    })
    const [good, bad] = [idea(true), idea(false)]
    expect(resultText({ total: 2, ideas: [good, bad] }, "shop")).toBe("2 teams would deal. The first one is good for you too.")
    expect(resultText({ total: 1, ideas: [bad] }, "shop")).toBe("1 team would deal, but you'd lose value or gain too little.")
    expect(resultText({ total: 60, ideas: [good, good] }, "get")).toBe(
        "Their GM would accept 60 offers (showing the 2 fairest), and you'd gain value too.",
    )
})

test("writes trades as plain text", () => {
    const player = (name: string, salary: number) => ({ nba_player_id: 1, name, salary_this_season: salary })
    const idea = {
        other_team: "CHI",
        you_send: [player("Draymond Green", 27_700_000)],
        you_get: [player("Tre Jones", 8_000_000), player("Patrick Williams", 18_000_000)],
        you_send_picks: [],
        you_get_picks: [],
        your_net: -2_600_000,
        their_net: 7_600_000,
        good_for_you: false,
    }
    const text = [
        "GSW sends: Draymond Green ($27.7M)",
        "CHI sends: Tre Jones ($8.0M), Patrick Williams ($18.0M)",
        "Value to GSW: -$2.6M",
        "Value to CHI: +$7.6M",
    ].join("\n")
    expect(tradeText(idea, "GSW")).toBe(text)
    expect(tradesText([idea, idea], "GSW")).toBe(`1. ${text}\n\n2. ${text}`)
})

test("writes a time in the visitor's time zone", () => {
    const text = formatTime("2026-12-28T01:09:00Z", "America/Los_Angeles")
    expect(text.replace(/\s/g, " ")).toBe("Dec 27, 5:09 PM") // some browsers use a special space before PM
})
