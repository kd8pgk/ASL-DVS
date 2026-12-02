package io.github.kd8pgk.nullreader

object Markdown {
    private const val MAX_RUNS = 2000
    private const val ESCAPABLE = "\\`*_{}[]()#+-.!>|~"

    private val IMAGE = Regex("!\\[([^\\]]*)\\]\\(([^)\\s]*)(?:\\s+\"[^\"]*\")?\\)")
    private val LINK = Regex("\\[([^\\]]+)\\]\\(([^)\\s]*)(?:\\s+\"[^\"]*\")?\\)")
    private val AUTOLINK = Regex("<(https?://[^>\\s]+)>")
    private val TAG = Regex("</?[a-z][a-z0-9]*(\\s[^<>]*)?/?>", RegexOption.IGNORE_CASE)
    private val FENCE = Regex("^(\\s{0,3})(`{3,}|~{3,})")
    private val INDENT_CODE = Regex("^ {4,}\\S")
    private val INDENTED = Regex("^ {4,}")
    private val HEADING = Regex("^(#{1,6})\\s+(.*?)\\s*#*\\s*$")
    private val SETEXT = Regex("^(=+|-+)$")
    private val RULE = Regex("^([*\\-_])(\\s*\\1){2,}$")
    private val QUOTE = Regex("^>\\s?(.*)$")
    private val ITEM = Regex("^(\\s*)([*+-]|\\d{1,9}[.)])\\s+(.*)$")
    private val TASK = Regex("^\\[([ xX])\\]\\s+(.*)$")
    private val ROW = Regex("^\\|.*\\|$")
    private val ROW_RULE = Regex("^\\|[\\s:|-]+\\|$")
    private val TWO_SPACES = Regex(" {2,}$")

    data class Style(val b: Boolean = false, val i: Boolean = false, val code: Boolean = false, val link: String = "")

    private fun isWord(c: Char): Boolean = c in 'a'..'z' || c in 'A'..'Z' || c in '0'..'9' || c == '_'

    private fun pushRun(out: MutableList<Run>, text: String, style: Style) {
        if (text.isEmpty()) return
        val last = out.lastOrNull()
        if (last != null && last.b == style.b && last.i == style.i && last.code == style.code && last.link == style.link) {
            out[out.size - 1] = last.copy(text = last.text + text)
            return
        }
        if (out.size >= MAX_RUNS) {
            out[out.size - 1] = last!!.copy(text = last.text + text)
            return
        }
        out.add(Run(text, style.b, style.i, style.code, style.link))
    }

    private fun closing(s: String, from: Int, mark: String): Int {
        var j = s.indexOf(mark, from)
        while (j != -1) {
            if (j > from && s[j - 1] != ' ' && s[j - 1] != '\\') return j
            j = s.indexOf(mark, j + 1)
        }
        return -1
    }

    fun inline(s: String, style: Style = Style(), out: MutableList<Run> = ArrayList()): MutableList<Run> {
        val buf = StringBuilder()
        val flush = {
            pushRun(out, buf.toString(), style)
            buf.setLength(0)
        }
        var i = 0
        while (i < s.length) {
            val c = s[i]
            if (c == '\\' && i + 1 < s.length && ESCAPABLE.indexOf(s[i + 1]) >= 0) {
                buf.append(s[i + 1])
                i += 2
                continue
            }
            if (c == '`') {
                var ticks = 1
                while (i + ticks < s.length && s[i + ticks] == '`') ticks++
                val mark = "`".repeat(ticks)
                val end = s.indexOf(mark, i + ticks)
                if (end != -1) {
                    flush()
                    pushRun(out, s.substring(i + ticks, end).trim().ifEmpty { " " }, style.copy(code = true))
                    i = end + ticks
                    continue
                }
            }
            if (c == '!' && i + 1 < s.length && s[i + 1] == '[') {
                val m = IMAGE.matchAt(s, i)
                if (m != null) {
                    flush()
                    val alt = m.groupValues[1]
                    pushRun(out, "[picture${if (alt.isNotEmpty()) ": $alt" else ""}]", style.copy(i = true))
                    i += m.value.length
                    continue
                }
            }
            if (c == '[') {
                val m = LINK.matchAt(s, i)
                if (m != null) {
                    flush()
                    inline(m.groupValues[1], style.copy(link = m.groupValues[2].take(2048).ifEmpty { "#" }), out)
                    i += m.value.length
                    continue
                }
            }
            if ((c == '*' || c == '_') && i + 2 < s.length && s[i + 1] == c && s[i + 2] != ' ') {
                val end = closing(s, i + 2, "$c$c")
                if (end != -1) {
                    flush()
                    inline(s.substring(i + 2, end), style.copy(b = true), out)
                    i = end + 2
                    continue
                }
            }
            if ((c == '*' || c == '_') && i + 1 < s.length && s[i + 1] != ' ' && s[i + 1] != c) {
                val wordy = c == '_' && i > 0 && isWord(s[i - 1])
                val end = if (wordy) -1 else closing(s, i + 1, c.toString())
                if (end != -1 && !(c == '_' && end + 1 < s.length && isWord(s[end + 1]))) {
                    flush()
                    inline(s.substring(i + 1, end), style.copy(i = true), out)
                    i = end + 1
                    continue
                }
            }
            if (c == '~' && i + 1 < s.length && s[i + 1] == '~') {
                val end = s.indexOf("~~", i + 2)
                if (end != -1) {
                    flush()
                    inline(s.substring(i + 2, end), style, out)
                    i = end + 2
                    continue
                }
            }
            if (c == '<') {
                val m = AUTOLINK.matchAt(s, i)
                if (m != null) {
                    flush()
                    pushRun(out, m.groupValues[1], style.copy(link = m.groupValues[1]))
                    i += m.value.length
                    continue
                }
                val tag = TAG.matchAt(s, i)
                if (tag != null) {
                    i += tag.value.length
                    continue
                }
            }
            buf.append(c)
            i++
        }
        flush()
        return out
    }

    private class Pending(val t: String, val at: Int, val parts: MutableList<String>, val depth: Int = 0, val mark: String = "")

    fun formatMarkdown(text: String): Formatted {
        val lines = Prose.splitLines(Prose.normalize(text))
        val blocks = ArrayList<Block>()
        var para: Pending? = null
        val endPara = {
            val p = para
            if (p != null) blocks.add(Block(p.t, p.at, runs = inline(p.parts.joinToString(" ")), depth = p.depth, mark = p.mark))
            para = null
        }
        var i = 0
        while (i < lines.size) {
            val l = lines[i]
            val raw = l.text
            val t = raw.trim()
            val fence = FENCE.find(raw)
            if (fence != null) {
                endPara()
                val mark = fence.groupValues[2]
                val body = ArrayList<String>()
                var j = i + 1
                while (j < lines.size && !lines[j].text.trim().startsWith(mark)) {
                    body.add(lines[j].text)
                    j++
                }
                blocks.add(Block("pre", l.at, body.joinToString("\n")))
                i = j + 1
                continue
            }
            if (t.isEmpty()) {
                endPara()
                i++
                continue
            }
            if (INDENT_CODE.containsMatchIn(raw) && para == null && !(blocks.isNotEmpty() && blocks.last().t == "li")) {
                val body = ArrayList<String>()
                var j = i
                while (j < lines.size && (INDENTED.containsMatchIn(lines[j].text) || lines[j].text.isBlank())) {
                    body.add(lines[j].text.drop(4))
                    j++
                }
                while (body.isNotEmpty() && body.last().isBlank()) body.removeAt(body.size - 1)
                blocks.add(Block("pre", l.at, body.joinToString("\n")))
                i = j
                continue
            }
            val h = HEADING.find(t)
            if (h != null) {
                endPara()
                blocks.add(Block("h", l.at, runs = inline(h.groupValues[2]), level = h.groupValues[1].length))
                i++
                continue
            }
            val cur = para
            if (cur != null && cur.t == "p" && SETEXT.containsMatchIn(t)) {
                blocks.add(Block("h", cur.at, runs = inline(cur.parts.joinToString(" ")), level = if (t[0] == '=') 1 else 2))
                para = null
                i++
                continue
            }
            if (RULE.containsMatchIn(t)) {
                endPara()
                blocks.add(Block("hr", l.at))
                i++
                continue
            }
            val q = QUOTE.find(t)
            if (q != null) {
                if (para == null || para!!.t != "q") {
                    endPara()
                    para = Pending("q", l.at, ArrayList())
                }
                if (q.groupValues[1].isNotBlank()) para!!.parts.add(q.groupValues[1].trim()) else endPara()
                i++
                continue
            }
            val li = ITEM.find(raw)
            if (li != null) {
                endPara()
                val ordered = li.groupValues[2].any { it.isDigit() }
                val task = TASK.find(li.groupValues[3])
                val mark = when {
                    task != null -> if (task.groupValues[1] == " ") "☐" else "☑"
                    ordered -> li.groupValues[2].replace(')', '.')
                    else -> "•"
                }
                para = Pending("li", l.at, arrayListOf(if (task != null) task.groupValues[2] else li.groupValues[3]), minOf(4, li.groupValues[1].length / 2), mark)
                i++
                continue
            }
            if (ROW.containsMatchIn(t)) {
                endPara()
                if (!ROW_RULE.containsMatchIn(t)) {
                    val cells = t.substring(1, t.length - 1).split('|').map { it.trim() }
                    blocks.add(Block("row", l.at, cells = cells.take(20).map { inline(it) }))
                }
                i++
                continue
            }
            if (para == null) para = Pending("p", l.at, ArrayList())
            para!!.parts.add(t)
            if (TWO_SPACES.containsMatchIn(raw) || t.endsWith("\\")) {
                para!!.parts[para!!.parts.size - 1] = t.removeSuffix("\\")
                endPara()
            }
            i++
        }
        endPara()
        return Formatted(blocks, Prose.wrapWidthOf(lines))
    }
}
