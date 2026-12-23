import { expect, test } from "vitest"
import { formatAssets, formatInjury, formatSalary, formatValue } from "./format"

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
