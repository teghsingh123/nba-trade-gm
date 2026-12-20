// Small helpers for showing numbers as text, shared by several screens.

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
