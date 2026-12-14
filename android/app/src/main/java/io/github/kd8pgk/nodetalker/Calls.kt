package io.github.kd8pgk.nodetalker

import java.util.TimeZone

object Calls {
    private val WRITTEN = Regex("\\b(?:[A-Z]{1,2}|[A-Z][0-9]|[0-9][A-Z])[0-9][A-Z]{1,4}\\b")
    private val FULL = Regex("(?:[A-Z]{1,2}|[A-Z][0-9]|[0-9][A-Z])[0-9][A-Z]{1,4}")
    private val WORDS = Regex("[A-Za-z]+(?:-[A-Za-z]+)?|[0-9]+|[,.;:!?]")
    private val NATO = mapOf(
        "alfa" to "A", "alpha" to "A", "bravo" to "B", "charlie" to "C", "delta" to "D", "echo" to "E",
        "foxtrot" to "F", "fox" to "F", "golf" to "G", "hotel" to "H", "india" to "I", "juliet" to "J",
        "juliett" to "J", "kilo" to "K", "lima" to "L", "mike" to "M", "november" to "N", "oscar" to "O",
        "papa" to "P", "quebec" to "Q", "romeo" to "R", "sierra" to "S", "tango" to "T", "uniform" to "U",
        "victor" to "V", "whiskey" to "W", "whisky" to "W", "x-ray" to "X", "xray" to "X", "yankee" to "Y",
        "zulu" to "Z", "zero" to "0", "one" to "1", "two" to "2", "three" to "3", "four" to "4", "five" to "5",
        "six" to "6", "seven" to "7", "eight" to "8", "nine" to "9", "niner" to "9",
    )

    fun inText(text: String): List<String> {
        val out = ArrayList<String>()
        for (m in WRITTEN.findAll(text)) {
            val c = m.value
            if (c !in out && c.last().isLetter()) out.add(c)
        }
        return out
    }

    fun spoken(text: String): List<String> {
        val out = ArrayList<String>()
        val run = StringBuilder()
        fun flush() {
            val chars = run.toString()
            var i = 0
            while (i <= chars.length - 4) {
                var hit = ""
                var n = minOf(7, chars.length - i)
                while (n > 3) {
                    val piece = chars.substring(i, i + n)
                    if (FULL.matches(piece)) {
                        hit = piece
                        break
                    }
                    n--
                }
                if (hit.isNotEmpty()) {
                    if (hit !in out) out.add(hit)
                    i += hit.length
                } else {
                    i++
                }
            }
            run.setLength(0)
        }
        for (m in WORDS.findAll(text)) {
            val w = m.value
            val lw = w.lowercase()
            val nato = NATO[lw]
            when {
                nato != null -> run.append(nato)
                w[0].isDigit() && w.length <= 2 -> run.append(w)
                w.length == 1 && w[0].isLetter() && (w[0].isUpperCase() || (lw != "a" && lw != "i")) -> run.append(w.uppercase())
                else -> flush()
            }
        }
        flush()
        return out
    }

    fun find(text: String): List<String> = (inText(text) + spoken(text)).distinct()
}

class HeardCalls {
    data class Heard(val call: String, val first: Long, val last: Long, val count: Int)

    private val map = LinkedHashMap<String, Heard>()

    val size get() = map.size

    fun add(at: Long, text: String): List<String> {
        val found = Calls.find(text)
        for (c in found) {
            val h = map[c]
            map[c] = if (h == null) Heard(c, at, at, 1) else h.copy(last = at, count = h.count + 1)
        }
        while (map.size > MAX) map.remove(map.keys.first())
        return found
    }

    fun list(): List<Heard> = map.values.sortedBy { it.first }

    fun summary(): String = list().joinToString("  ") { if (it.count > 1) "${it.call} ×${it.count}" else it.call }

    fun report(zone: TimeZone = TimeZone.getDefault()): String {
        if (map.isEmpty()) return ""
        val rows = list().map {
            String.format(java.util.Locale.US, "%-10s %s  %s  %3dx", it.call, LiveLines.stamp(it.first, zone), LiveLines.stamp(it.last, zone), it.count)
        }
        return (listOf("Callsigns heard (${map.size})", "Callsign   First     Last      Times") + rows).joinToString("\n")
    }

    fun clear() = map.clear()

    companion object {
        const val MAX = 200
    }
}
