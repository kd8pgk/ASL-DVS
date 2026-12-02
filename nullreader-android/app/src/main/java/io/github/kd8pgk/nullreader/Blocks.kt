package io.github.kd8pgk.nullreader

data class Run(val text: String, val b: Boolean = false, val i: Boolean = false, val code: Boolean = false, val link: String = "")

class VLine(val text: String, var at: Int)

class Block(
    val t: String,
    var at: Int = 0,
    val text: String = "",
    var runs: List<Run>? = null,
    val lines: List<VLine> = emptyList(),
    val level: Int = 0,
    val depth: Int = 0,
    val mark: String = "",
    var cells: List<List<Run>> = emptyList(),
    val image: ByteArray? = null,
    val alt: String = "",
)

class Formatted(val blocks: List<Block>, val width: Int)

class Doc(val blocks: List<Block>, val text: String, val title: String, val comic: Boolean = false)

class Images {
    private var total = 0L

    fun take(buf: ByteArray?): ByteArray? {
        if (buf == null || !Blocks.isImage(buf) || buf.size > Blocks.MAX_IMAGE || total + buf.size > Blocks.MAX_IMAGES_TOTAL) return null
        total += buf.size
        return buf
    }
}

object Blocks {
    const val MAX_BLOCKS = 200000
    const val MAX_IMAGE = 16 * 1024 * 1024
    const val MAX_IMAGES_TOTAL = 96L * 1024 * 1024

    fun isImage(b: ByteArray): Boolean {
        fun at(i: Int) = b[i].toInt() and 0xff
        if (b.size > 3 && at(0) == 0xff && at(1) == 0xd8 && at(2) == 0xff) return true
        if (b.size > 8 && at(0) == 0x89 && at(1) == 0x50 && at(2) == 0x4e && at(3) == 0x47 && at(4) == 0x0d && at(5) == 0x0a && at(6) == 0x1a && at(7) == 0x0a) return true
        if (b.size > 6 && String(b, 0, 4, Charsets.ISO_8859_1) == "GIF8" && (at(4) == '7'.code || at(4) == '9'.code) && at(5) == 'a'.code) return true
        if (b.size > 12 && String(b, 0, 4, Charsets.ISO_8859_1) == "RIFF" && String(b, 8, 4, Charsets.ISO_8859_1) == "WEBP") return true
        return false
    }

    fun runsText(runs: List<Run>?): String = (runs ?: emptyList()).joinToString("") { it.text }

    fun tidyRuns(runs: List<Run>?): List<Run> {
        val out = ArrayList<Run>()
        for (r in runs ?: emptyList()) {
            if (r.text.isEmpty()) continue
            val last = out.lastOrNull()
            if (last != null && last.b == r.b && last.i == r.i && last.code == r.code && last.link == r.link) {
                out[out.size - 1] = last.copy(text = last.text + r.text)
            } else {
                out.add(r)
            }
        }
        if (out.isNotEmpty()) {
            out[0] = out[0].copy(text = out[0].text.trimStart(' ', '\t', '\u00a0'))
            val e = out.size - 1
            out[e] = out[e].copy(text = out[e].text.trimEnd(' ', '\t', '\u00a0', '\n'))
        }
        return out.filter { it.text.isNotEmpty() }
    }

    fun plain(b: Block): String = when (b.t) {
        "pre" -> b.text
        "v" -> b.lines.joinToString("\n") { it.text }
        "hr" -> "* * *"
        "img" -> if (b.alt.isNotEmpty()) "[picture: ${b.alt}]" else "[picture]"
        "row" -> b.cells.joinToString(" | ") { runsText(it) }
        else -> if (b.runs != null) runsText(b.runs) else b.text
    }

    fun finish(raw: List<Block>, title: String): Doc {
        val blocks = ArrayList<Block>()
        val parts = ArrayList<String>()
        var at = 0
        for (b in raw) {
            if (blocks.size >= MAX_BLOCKS) break
            if (b.runs != null) {
                b.runs = tidyRuns(b.runs)
                if (b.runs!!.isEmpty() && b.t != "li") continue
            }
            if (b.t == "row") {
                b.cells = b.cells.map { tidyRuns(it) }
                if (b.cells.none { it.isNotEmpty() }) continue
            }
            if (b.t == "pre" && b.text.isBlank()) continue
            if (b.t == "hr" && (blocks.isEmpty() || blocks.last().t == "hr")) continue
            val text = plain(b)
            b.at = at
            if (b.t == "v") {
                var off = at
                for (l in b.lines) {
                    l.at = off
                    off += l.text.length + 1
                }
            }
            blocks.add(b)
            parts.add(text)
            at += text.length + 2
        }
        while (blocks.isNotEmpty() && blocks.last().t == "hr") {
            blocks.removeAt(blocks.size - 1)
            parts.removeAt(parts.size - 1)
        }
        val clean = title.replace(Regex("\\s+"), " ").trim().take(200)
        return Doc(blocks, parts.joinToString("\n\n"), clean)
    }
}
