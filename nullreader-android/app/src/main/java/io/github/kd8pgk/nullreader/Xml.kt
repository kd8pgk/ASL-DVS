package io.github.kd8pgk.nullreader

class XmlError(message: String) : Exception(message)

class Node(val name: String, val local: String, val attrs: MutableMap<String, String>) {
    val children = ArrayList<Any>()
}

object Xml {
    const val MAX_NODES = 400000
    const val MAX_DEPTH = 256

    private val VOID = setOf("br", "img", "hr", "meta", "link", "input", "col", "area", "base", "wbr", "source", "param", "embed", "track")
    private val RAW = setOf("script", "style")
    private val ATTR = Regex("([^\\s=/>\"']+)(?:\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+)))?")
    private val ENTITY = Regex("&(#x[0-9a-f]{1,6}|#[0-9]{1,7}|[a-z][a-z0-9]{1,31});", RegexOption.IGNORE_CASE)
    private val SELF_CLOSE = Regex("/\\s*$")

    private val NAMED: Map<String, String> = mapOf(
        "amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\u0022",
        "apos" to "'", "nbsp" to "\u00a0", "shy" to "\u00ad", "ensp" to "\u2002",
        "emsp" to "\u2003", "thinsp" to "\u2009", "zwnj" to "\u200c", "zwj" to "\u200d",
        "ndash" to "\u2013", "mdash" to "\u2014", "lsquo" to "\u2018", "rsquo" to "\u2019",
        "sbquo" to "\u201a", "ldquo" to "\u201c", "rdquo" to "\u201d", "bdquo" to "\u201e",
        "dagger" to "\u2020", "Dagger" to "\u2021", "bull" to "\u2022", "hellip" to "\u2026",
        "prime" to "\u2032", "Prime" to "\u2033", "lsaquo" to "\u2039", "rsaquo" to "\u203a",
        "laquo" to "\u00ab", "raquo" to "\u00bb", "copy" to "\u00a9", "reg" to "\u00ae",
        "trade" to "\u2122", "deg" to "\u00b0", "plusmn" to "\u00b1", "times" to "\u00d7",
        "divide" to "\u00f7", "frac12" to "\u00bd", "frac14" to "\u00bc", "frac34" to "\u00be",
        "sup1" to "\u00b9", "sup2" to "\u00b2", "sup3" to "\u00b3", "middot" to "\u00b7",
        "para" to "\u00b6", "sect" to "\u00a7", "cent" to "\u00a2", "pound" to "\u00a3",
        "euro" to "\u20ac", "yen" to "\u00a5", "iexcl" to "\u00a1", "iquest" to "\u00bf",
        "ordf" to "\u00aa", "ordm" to "\u00ba", "not" to "\u00ac", "macr" to "\u00af",
        "acute" to "\u00b4", "micro" to "\u00b5", "cedil" to "\u00b8", "uml" to "\u00a8",
        "larr" to "\u2190", "rarr" to "\u2192", "uarr" to "\u2191", "darr" to "\u2193",
        "harr" to "\u2194", "minus" to "\u2212", "Agrave" to "\u00c0", "Aacute" to "\u00c1",
        "Acirc" to "\u00c2", "Atilde" to "\u00c3", "Auml" to "\u00c4", "Aring" to "\u00c5",
        "AElig" to "\u00c6", "Ccedil" to "\u00c7", "Egrave" to "\u00c8", "Eacute" to "\u00c9",
        "Ecirc" to "\u00ca", "Euml" to "\u00cb", "Igrave" to "\u00cc", "Iacute" to "\u00cd",
        "Icirc" to "\u00ce", "Iuml" to "\u00cf", "ETH" to "\u00d0", "Ntilde" to "\u00d1",
        "Ograve" to "\u00d2", "Oacute" to "\u00d3", "Ocirc" to "\u00d4", "Otilde" to "\u00d5",
        "Ouml" to "\u00d6", "Oslash" to "\u00d8", "Ugrave" to "\u00d9", "Uacute" to "\u00da",
        "Ucirc" to "\u00db", "Uuml" to "\u00dc", "Yacute" to "\u00dd", "THORN" to "\u00de",
        "szlig" to "\u00df", "agrave" to "\u00e0", "aacute" to "\u00e1", "acirc" to "\u00e2",
        "atilde" to "\u00e3", "auml" to "\u00e4", "aring" to "\u00e5", "aelig" to "\u00e6",
        "ccedil" to "\u00e7", "egrave" to "\u00e8", "eacute" to "\u00e9", "ecirc" to "\u00ea",
        "euml" to "\u00eb", "igrave" to "\u00ec", "iacute" to "\u00ed", "icirc" to "\u00ee",
        "iuml" to "\u00ef", "eth" to "\u00f0", "ntilde" to "\u00f1", "ograve" to "\u00f2",
        "oacute" to "\u00f3", "ocirc" to "\u00f4", "otilde" to "\u00f5", "ouml" to "\u00f6",
        "oslash" to "\u00f8", "ugrave" to "\u00f9", "uacute" to "\u00fa", "ucirc" to "\u00fb",
        "uuml" to "\u00fc", "yacute" to "\u00fd", "thorn" to "\u00fe", "yuml" to "\u00ff",
        "OElig" to "\u0152", "oelig" to "\u0153", "Scaron" to "\u0160", "scaron" to "\u0161",
        "Yuml" to "\u0178", "fnof" to "\u0192", "circ" to "\u02c6", "tilde" to "\u02dc",
        "alpha" to "\u03b1", "beta" to "\u03b2", "gamma" to "\u03b3", "delta" to "\u03b4",
        "pi" to "\u03c0", "sigma" to "\u03c3", "omega" to "\u03c9", "infin" to "\u221e",
    )

    fun decodeEntities(s: String): String {
        if (s.indexOf('&') == -1) return s
        return ENTITY.replace(s) { m ->
            val e = m.groupValues[1]
            if (e[0] == '#') {
                val n = if (e[1] == 'x' || e[1] == 'X') e.substring(2).toIntOrNull(16) else e.substring(1).toIntOrNull()
                if (n == null || n <= 0 || n > 0x10ffff || (n in 0xd800..0xdfff)) "\ufffd" else String(Character.toChars(n))
            } else {
                NAMED[e] ?: m.value
            }
        }
    }

    private fun node(name: String, attrs: MutableMap<String, String>): Node {
        val lower = name.lowercase()
        val k = lower.indexOf(':')
        return Node(lower, if (k == -1) lower else lower.substring(k + 1), attrs)
    }

    private fun parseAttrs(src: String): MutableMap<String, String> {
        val attrs = LinkedHashMap<String, String>()
        var n = 0
        for (m in ATTR.findAll(src)) {
            if (n >= 200) break
            n++
            val v = when {
                m.groups[2] != null -> m.groups[2]!!.value
                m.groups[3] != null -> m.groups[3]!!.value
                m.groups[4] != null -> m.groups[4]!!.value
                else -> ""
            }
            val key = m.groupValues[1].lowercase()
            if (!attrs.containsKey(key)) attrs[key] = decodeEntities(v)
        }
        return attrs
    }

    private class Tag(val closing: Boolean, val name: String, val rest: String, val end: Int)

    private fun isNameStart(c: Char) = c in 'A'..'Z' || c in 'a'..'z' || c == '_'

    private fun isNameChar(c: Char) = isNameStart(c) || c in '0'..'9' || c == ':' || c == '.' || c == '-'

    private fun scanTag(src: String, lt: Int): Tag? {
        var p = lt + 1
        var closing = false
        if (p < src.length && src[p] == '/') {
            closing = true
            p++
        }
        if (p >= src.length || !isNameStart(src[p])) return null
        val nameStart = p
        p++
        while (p < src.length && p - nameStart <= 200 && isNameChar(src[p])) p++
        val name = src.substring(nameStart, p)
        val restStart = p
        var groups = 0
        while (p < src.length && groups < 4096) {
            val c = src[p]
            if (c == '>') return Tag(closing, name, src.substring(restStart, p), p + 1)
            if (c == '"' || c == '\'') {
                val close = src.indexOf(c, p + 1)
                if (close == -1 || close - p - 1 > 8192) return null
                p = close + 1
            } else {
                p++
            }
            groups++
        }
        return null
    }

    fun parse(text: String, html: Boolean = false): Node {
        val src = text
        val root = Node("#root", "#root", LinkedHashMap())
        val stack = ArrayList<Node>()
        stack.add(root)
        var count = 0
        var i = 0
        var lowerSrc: String? = null
        fun top() = stack[stack.size - 1]
        fun addText(t: String) {
            if (t.isEmpty()) return
            val parent = top()
            val last = parent.children.lastOrNull()
            if (last is String) {
                parent.children[parent.children.size - 1] = last + t
            } else {
                parent.children.add(t)
                count++
            }
        }
        while (i < src.length) {
            if (count > MAX_NODES) throw XmlError("the document is too large to read")
            val lt = src.indexOf('<', i)
            if (lt == -1) {
                addText(decodeEntities(src.substring(i)))
                break
            }
            if (lt > i) addText(decodeEntities(src.substring(i, lt)))
            if (src.startsWith("<!--", lt)) {
                val e = src.indexOf("-->", lt + 4)
                i = if (e == -1) src.length else e + 3
                continue
            }
            if (src.startsWith("<![CDATA[", lt)) {
                val e = src.indexOf("]]>", lt + 9)
                addText(src.substring(lt + 9, if (e == -1) src.length else e))
                i = if (e == -1) src.length else e + 3
                continue
            }
            if (lt + 1 < src.length && (src[lt + 1] == '!' || src[lt + 1] == '?')) {
                var e = src.indexOf('>', lt + 2)
                if (src.startsWith("<!DOCTYPE", lt) || src.startsWith("<!doctype", lt)) {
                    val b = src.indexOf('[', lt)
                    if (b != -1 && (e == -1 || b < e)) {
                        val close = src.indexOf("]>", b)
                        e = if (close == -1) -1 else close + 1
                    }
                }
                i = if (e == -1) src.length else e + 1
                continue
            }
            val m = scanTag(src, lt)
            if (m == null) {
                addText("<")
                i = lt + 1
                continue
            }
            i = m.end
            val lower = m.name.lowercase()
            if (m.closing) {
                for (d in stack.size - 1 downTo 1) {
                    if (stack[d].name == lower) {
                        while (stack.size > d) stack.removeAt(stack.size - 1)
                        break
                    }
                }
                continue
            }
            var rest = m.rest
            val selfClose = SELF_CLOSE.containsMatchIn(rest)
            if (selfClose) rest = SELF_CLOSE.replaceFirst(rest, "")
            val el = node(m.name, parseAttrs(rest))
            top().children.add(el)
            count++
            if (selfClose || (html && el.local in VOID)) continue
            if (html && el.local in RAW) {
                if (lowerSrc == null) lowerSrc = src.lowercase()
                val close = lowerSrc.indexOf("</$lower", i)
                i = if (close == -1) {
                    src.length
                } else {
                    val gt = src.indexOf('>', close)
                    if (gt == -1) src.length else gt + 1
                }
                continue
            }
            if (stack.size >= MAX_DEPTH) continue
            stack.add(el)
        }
        return root
    }

    fun find(el: Node, limit: Int = 100000, pred: (Node) -> Boolean): List<Node> {
        val out = ArrayList<Node>()
        walkFind(el, out, limit, pred)
        return out
    }

    private fun walkFind(el: Node, out: MutableList<Node>, limit: Int, pred: (Node) -> Boolean) {
        for (c in el.children) {
            if (c !is Node) continue
            if (pred(c)) out.add(c)
            if (out.size >= limit) return
            walkFind(c, out, limit, pred)
            if (out.size >= limit) return
        }
    }

    fun first(el: Node, local: String): Node? = find(el, 1) { it.local == local }.firstOrNull()

    fun textOf(el: Any): String {
        if (el is String) return el
        val b = StringBuilder()
        for (c in (el as Node).children) b.append(textOf(c))
        return b.toString()
    }

    fun attr(el: Node, vararg names: String): String {
        for (n in names) {
            val k = n.lowercase()
            el.attrs[k]?.let { return it }
            for ((key, v) in el.attrs) if (key.endsWith(":$k")) return v
        }
        return ""
    }
}
