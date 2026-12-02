package io.github.kd8pgk.nullreader

import java.nio.ByteBuffer
import java.nio.charset.CharacterCodingException
import java.nio.charset.Charset
import java.nio.charset.CodingErrorAction

class Line(val text: String, val at: Int)

class Decoded(val text: String, val encoding: String)

object Prose {
    const val MAX_BYTES = 32 * 1024 * 1024

    private val PROSE_EXT = setOf("", ".txt", ".text", ".asc", ".me", ".1st", ".nfo", ".diz")
    private val MARKDOWN_EXT = setOf(".md", ".markdown", ".mdown", ".mkd")
    private val MONO_EXT = setOf(
        ".log", ".csv", ".tsv", ".json", ".xml", ".yaml", ".yml", ".toml", ".ini", ".conf", ".cfg", ".env",
        ".js", ".mjs", ".cjs", ".ts", ".py", ".sh", ".bash", ".c", ".h", ".cc", ".cpp", ".hpp", ".java",
        ".kt", ".kts", ".go", ".rs", ".rb", ".pl", ".php", ".lua", ".sql", ".css", ".diff", ".patch", ".srt", ".vtt",
    )

    private val HEADING_WORDS = Regex("^(chapter|book|part|section|volume|act|scene|canto|prologue|epilogue|preface|foreword|introduction|contents|appendix|afterword|letter|stave)\\b[\\s.:\\-\\u2014]*([0-9ivxlcdm]+|[a-z]+)?\\b", RegexOption.IGNORE_CASE)
    private val ROMAN = Regex("^(?=[ivxlcdm]+\\.?$)m{0,3}(cm|cd|d?c{0,3})(xc|xl|l?x{0,3})(ix|iv|v?i{0,3})\\.?$", RegexOption.IGNORE_CASE)
    private val RULE = Regex("^([*\\-_=~#.\\u2022\\u00b7]\\s*){3,}$")
    private val NON_LETTER = Regex("[^A-Za-z\\u00c0-\\u024f]")
    private val SPACES = Regex("\\s+")
    private val HYPHEN_END = Regex("[A-Za-z\\u00c0-\\u024f]-$")
    private val LOWER_START = Regex("^[a-z\\u00df-\\u024f]")
    private val SENTENCE_END = Regex("[.!?:\"'\\u201d\\u2019)]$")

    fun extensionOf(name: String): String {
        val base = name.substringAfterLast('/').substringAfterLast('\\')
        val dot = base.lastIndexOf('.')
        return if (dot <= 0) "" else base.substring(dot).lowercase()
    }

    fun kindOfName(name: String): String {
        val ext = extensionOf(name)
        return when {
            ext in MARKDOWN_EXT -> "markdown"
            ext in MONO_EXT -> "mono"
            ext in PROSE_EXT -> "prose"
            else -> "unknown"
        }
    }

    fun looksBinary(buf: ByteArray): Boolean {
        val n = minOf(buf.size, 8192)
        if (n == 0) return false
        if (buf.size >= 2) {
            val a = buf[0].toInt() and 0xff
            val b = buf[1].toInt() and 0xff
            if ((a == 0xff && b == 0xfe) || (a == 0xfe && b == 0xff)) return false
        }
        var odd = 0
        for (i in 0 until n) {
            val b = buf[i].toInt() and 0xff
            if (b == 0) return true
            if (b < 9 || (b in 14..31 && b != 27)) odd++
        }
        return odd.toDouble() / n > 0.05
    }

    private fun strictUtf8(buf: ByteArray, from: Int): String? = try {
        Charsets.UTF_8.newDecoder().onMalformedInput(CodingErrorAction.REPORT).onUnmappableCharacter(CodingErrorAction.REPORT)
            .decode(ByteBuffer.wrap(buf, from, buf.size - from)).toString()
    } catch (_: CharacterCodingException) {
        null
    }

    fun decode(buf: ByteArray): Decoded {
        val b0 = if (buf.isNotEmpty()) buf[0].toInt() and 0xff else -1
        val b1 = if (buf.size > 1) buf[1].toInt() and 0xff else -1
        val b2 = if (buf.size > 2) buf[2].toInt() and 0xff else -1
        if (b0 == 0xef && b1 == 0xbb && b2 == 0xbf) return Decoded(String(buf, 3, buf.size - 3, Charsets.UTF_8), "UTF-8")
        if (b0 == 0xff && b1 == 0xfe) return Decoded(String(buf, 2, buf.size - 2, Charsets.UTF_16LE), "UTF-16")
        if (b0 == 0xfe && b1 == 0xff) return Decoded(String(buf, 2, buf.size - 2, Charsets.UTF_16BE), "UTF-16")
        val strict = strictUtf8(buf, 0)
        if (strict != null) return Decoded(strict, "UTF-8")
        return Decoded(String(buf, Charset.forName("windows-1252")), "Windows-1252")
    }

    fun normalize(text: String): String {
        val s = text.replace("\r\n", "\n").replace('\r', '\n').replace(' ', '\n').replace(' ', '\n').replace("\t", "    ")
        val b = StringBuilder(s.length)
        for (c in s) {
            val k = c.code
            if (k <= 8 || k == 0x0b || k == 0x0c || (k in 0x0e..0x1f) || k == 0x7f) continue
            b.append(c)
        }
        return b.toString()
    }

    fun splitLines(text: String): List<Line> {
        val lines = ArrayList<Line>()
        var at = 0
        for (raw in text.split('\n')) {
            lines.add(Line(raw.trimEnd(), at))
            at += raw.length + 1
        }
        return lines
    }

    private fun percentile(values: List<Int>, p: Double): Int {
        if (values.isEmpty()) return 0
        val s = values.sorted()
        return s[minOf(s.size - 1, Math.floor(s.size * p).toInt())]
    }

    fun wrapWidthOf(lines: List<Line>): Int = percentile(lines.map { it.text.trim().length }.filter { it > 0 }, 0.9)

    fun isHeading(line: String): Boolean {
        val t = line.trim()
        if (t.isEmpty() || t.length > 70) return false
        if (HEADING_WORDS.containsMatchIn(t) && t.split(SPACES).size <= 10 && !(t.endsWith(",") || t.endsWith(";"))) return true
        if (ROMAN.containsMatchIn(t)) return true
        val letters = t.replace(NON_LETTER, "")
        if (letters.length >= 3 && letters == letters.uppercase() && letters != letters.lowercase() && !(t.endsWith(".") || t.endsWith(",") || t.endsWith(";") || t.endsWith(":"))) return true
        return false
    }

    fun isRule(line: String): Boolean {
        val t = line.trim()
        return t.length in 3..80 && RULE.containsMatchIn(t)
    }

    private fun indentOf(line: String): Int = line.length - line.trimStart().length

    private fun chunks(lines: List<Line>): List<List<Line>> {
        val out = ArrayList<List<Line>>()
        var cur = ArrayList<Line>()
        for (l in lines) {
            if (l.text.isBlank()) {
                if (cur.isNotEmpty()) out.add(cur)
                cur = ArrayList()
            } else {
                cur.add(l)
            }
        }
        if (cur.isNotEmpty()) out.add(cur)
        return out
    }

    fun joinLines(group: List<Line>): String {
        var s = ""
        for (l in group) {
            val t = l.text.trim()
            s = when {
                s.isEmpty() -> t
                HYPHEN_END.containsMatchIn(s) && LOWER_START.containsMatchIn(t) -> s + t
                else -> "$s $t"
            }
        }
        return s
    }

    private fun centered(line: String, width: Int): Boolean {
        val ind = indentOf(line)
        val len = line.trim().length
        return width > 0 && ind >= 8 && len < width * 0.7 && Math.abs(ind + len / 2.0 - width / 2.0) < width * 0.2
    }

    private fun para(t: String, text: String, at: Int) = Block(t, at, text)

    fun formatProse(text: String): Formatted {
        val lines = splitLines(normalize(text))
        val width = wrapWidthOf(lines)
        val blocks = ArrayList<Block>()
        if (width > 140) {
            for (l in lines) {
                if (l.text.isBlank()) continue
                when {
                    isRule(l.text) -> blocks.add(Block("hr", l.at))
                    isHeading(l.text) -> blocks.add(para("h", l.text.trim(), l.at))
                    else -> blocks.add(para("p", l.text.trim(), l.at))
                }
            }
            return Formatted(blocks, width)
        }
        val full = maxOf(20.0, width * 0.6)
        for (whole in chunks(lines)) {
            var group = whole
            while (group.size > 1 && isHeading(group[0].text) && !isHeading(group.last().text)) {
                blocks.add(para("h", group[0].text.trim(), group[0].at))
                group = group.drop(1)
            }
            if (group.size == 1) {
                val l = group[0]
                when {
                    isRule(l.text) -> blocks.add(Block("hr", l.at))
                    isHeading(l.text) -> blocks.add(para("h", l.text.trim(), l.at))
                    centered(l.text, width) -> blocks.add(para("c", l.text.trim(), l.at))
                    else -> blocks.add(para("p", l.text.trim(), l.at))
                }
                continue
            }
            if (group.size <= 3 && group.all { isHeading(it.text) }) {
                for (l in group) blocks.add(para("h", l.text.trim(), l.at))
                continue
            }
            if (group.all { centered(it.text, width) }) {
                for (l in group) blocks.add(para("c", l.text.trim(), l.at))
                continue
            }
            val body = group.dropLast(1)
            val short = body.count { it.text.trim().length < full }
            val indented = group.count { indentOf(it.text) >= 2 }
            val verse = short > body.size / 2.0 || (indented == group.size && short > 0)
            if (verse) {
                val cut = group.minOf { indentOf(it.text) }
                blocks.add(Block("v", group[0].at, lines = group.map { VLine(it.text.substring(minOf(cut, it.text.length)), it.at) }))
                continue
            }
            var cur = ArrayList<Line>()
            val flush = {
                if (cur.isNotEmpty()) blocks.add(para("p", joinLines(cur), cur[0].at))
                cur = ArrayList()
            }
            for (i in group.indices) {
                val l = group[i]
                val prev = group.getOrNull(i - 1)
                val newPara = prev != null && indentOf(l.text) >= 2 && indentOf(prev.text) < 2 && group.drop(1).any { indentOf(it.text) < 2 }
                if (newPara) flush()
                cur.add(l)
                val next = group.getOrNull(i + 1)
                if (next != null && l.text.trim().length < full * 0.75 && SENTENCE_END.containsMatchIn(l.text.trim())) flush()
            }
            flush()
        }
        return Formatted(blocks, width)
    }

    fun formatPlain(text: String): Formatted {
        val lines = ArrayList(splitLines(normalize(text)))
        while (lines.isNotEmpty() && lines.last().text.isEmpty()) lines.removeAt(lines.size - 1)
        return Formatted(lines.map { Block("l", it.at, it.text) }, wrapWidthOf(lines))
    }
}
