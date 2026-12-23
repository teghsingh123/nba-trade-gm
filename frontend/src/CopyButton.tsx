// A button that copies some text, then says "Copied!" for two seconds.

import { useEffect, useState } from "react"

type Props = { text: string; label: string }

export default function CopyButton({ text, label }: Props) {
    const [status, setStatus] = useState<"copied" | "failed" | null>(null)

    // Go back to the normal label after two seconds. The cleanup stops the timer
    // if the button disappears first (a new search, for example).
    useEffect(() => {
        if (status === null) return
        const timer = setTimeout(() => setStatus(null), 2000)
        return () => clearTimeout(timer)
    }, [status])

    async function copy() {
        try {
            await navigator.clipboard.writeText(text)
            setStatus("copied")
        } catch {
            setStatus("failed") // the browser blocked it
        }
    }

    return <button onClick={copy}>{status === "copied" ? "Copied!" : status === "failed" ? "Couldn't copy" : label}</button>
}
