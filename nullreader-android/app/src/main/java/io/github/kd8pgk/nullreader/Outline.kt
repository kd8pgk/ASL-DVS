package io.github.kd8pgk.nullreader

class Entry(val at: Int, val level: Int, val text: String)

class Found(val hits: List<Entry>, val more: Boolean)

object Outline {
    const val MAX_HITS = 200
    private const val SNIP = 50

    private fun squash(s: String): String = s.replace(Regex("\\s+"), " ").trim()

    fun contents(blocks: List<Block>): List<Entry> {
        val out = ArrayList<Entry>()
        for (b in blocks) {
            if (b.t != "h") continue
            val text = squash(Blocks.plain(b)).take(120)
            if (text.isEmpty()) continue
            out.add(Entry(b.at, b.level.coerceIn(1, 4), text))
        }
        return out
    }

    private fun snippet(text: String, i: Int, n: Int): String {
        val a = maxOf(0, i - SNIP)
        val b = minOf(text.length, i + n + SNIP)
        return (if (a > 0) "…" else "") + text.substring(a, b) + (if (b < text.length) "…" else "")
    }

    fun search(blocks: List<Block>, query: String): Found {
        val q = squash(query)
        val hits = ArrayList<Entry>()
        if (q.length < 2) return Found(hits, false)
        for (b in blocks) {
            val text = squash(Blocks.plain(b))
            var from = 0
            while (true) {
                val i = text.indexOf(q, from, ignoreCase = true)
                if (i < 0) break
                if (hits.size >= MAX_HITS) return Found(hits, true)
                hits.add(Entry(b.at, 0, snippet(text, i, q.length)))
                from = i + q.length
            }
        }
        return Found(hits, false)
    }
}
