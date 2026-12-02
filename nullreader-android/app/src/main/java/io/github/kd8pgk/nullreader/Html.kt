package io.github.kd8pgk.nullreader

object Html {
    private val SKIP = setOf("head", "script", "style", "title", "noscript", "template", "svg", "math", "iframe", "object", "embed", "form", "input", "button", "select", "textarea", "nav", "audio", "video", "canvas", "map")
    private val BLOCK = setOf("p", "div", "section", "article", "body", "html", "main", "aside", "header", "footer", "figure", "figcaption", "address", "center", "dl", "dt", "dd", "caption", "tbody", "thead", "tfoot", "table", "details", "summary", "hgroup")
    private val HEADINGS = mapOf("h1" to 1, "h2" to 2, "h3" to 3, "h4" to 4, "h5" to 4, "h6" to 4)
    private val PAGE_BREAK = Regex("pagebreak|doc-pagebreak|\\bpagenum\\b|\\bpage-number\\b")
    private val DISPLAY_NONE = Regex("display\\s*:\\s*none")
    private val BOLD = Regex("font-weight\\s*:\\s*(bold|[6-9]00)")
    private val ITALIC = Regex("font-style\\s*:\\s*italic")
    private val COLLAPSE = Regex("[ \\t\\r\\n\\u000c]+")
    private val HTTP = Regex("^https?://", RegexOption.IGNORE_CASE)

    private fun pageBreakMarker(el: Node): Boolean {
        val type = "${Xml.attr(el, "type")} ${el.attrs["role"] ?: ""} ${el.attrs["class"] ?: ""}".lowercase()
        return PAGE_BREAK.containsMatchIn(type)
    }

    private fun hidden(el: Node): Boolean {
        val st = (el.attrs["style"] ?: "").lowercase()
        return el.attrs.containsKey("hidden") || DISPLAY_NONE.containsMatchIn(st)
    }

    private fun externalLink(href: String?): String = if (href != null && HTTP.containsMatchIn(href)) href.take(2048) else ""

    private class Cur(val t: String, val depth: Int = 0, val mark: String = "") {
        val runs = ArrayList<Run>()
    }

    private data class Ctx(val quote: Boolean, val pre: Boolean, val inline: Boolean)

    private class ListState(val ordered: Boolean, var n: Int)

    fun convert(root: Node, image: (String, Node) -> ByteArray?): List<Block> {
        val out = ArrayList<Block>()
        var cur: Cur? = null
        val lists = ArrayList<ListState>()

        fun flush() {
            val c = cur
            if (c != null && c.runs.isNotEmpty()) out.add(Block(c.t, runs = c.runs, depth = c.depth, mark = c.mark))
            cur = null
        }

        fun begin(t: String, depth: Int, mark: String) {
            flush()
            cur = Cur(t, depth, mark)
        }

        fun push(text: String, style: Markdown.Style, ctx: Ctx) {
            if (text.isEmpty()) return
            if (cur == null) cur = Cur(if (ctx.quote) "q" else "p")
            cur!!.runs.add(Run(text, style.b, style.i, style.code, style.link))
        }

        fun collapse(s: String, ctx: Ctx): String = if (ctx.pre) s else COLLAPSE.replace(s, " ")

        lateinit var walkRef: (Node, Markdown.Style, Ctx) -> Unit

        fun walkChildren(el: Node, style: Markdown.Style, ctx: Ctx) {
            for (c in el.children) {
                if (c is String) push(collapse(c, ctx), style, ctx) else walkRef(c as Node, style, ctx)
            }
        }

        fun inlineRuns(el: Node, style: Markdown.Style): List<Run> {
            val saved = cur
            val mine = Cur("x")
            cur = mine
            walkChildren(el, style, Ctx(quote = false, pre = false, inline = true))
            cur = saved
            return mine.runs
        }

        fun walk(el: Node, style: Markdown.Style, ctx: Ctx) {
            val n = el.local
            if (n in SKIP || hidden(el)) return
            if (pageBreakMarker(el) && n != "div") return
            if (n == "br") {
                push("\n", style, ctx)
                return
            }
            if (n == "img" || n == "image") {
                val src = Xml.attr(el, "src", "href", "recindex")
                val alt = (el.attrs["alt"] ?: el.attrs["title"] ?: "").trim().take(200)
                val bytes = if (src.isNotEmpty()) image(src, el) else null
                if (bytes != null) {
                    if (ctx.inline) {
                        push(if (alt.isNotEmpty()) "[$alt]" else "", style, ctx)
                    } else {
                        flush()
                        out.add(Block("img", image = bytes, alt = alt))
                    }
                } else if (alt.isNotEmpty()) {
                    push("[$alt]", style, ctx)
                }
                return
            }
            if (ctx.inline && (n in BLOCK || n in HEADINGS || n == "li" || n == "tr")) {
                push(" ", style, ctx)
                walkChildren(el, style, ctx)
                push(" ", style, ctx)
                return
            }
            if (n == "hr" || n == "pagebreak") {
                flush()
                out.add(Block("hr"))
                return
            }
            if (n in HEADINGS) {
                flush()
                out.add(Block("h", runs = inlineRuns(el, style), level = HEADINGS.getValue(n)))
                return
            }
            if (n == "pre") {
                flush()
                out.add(Block("pre", text = Xml.textOf(el).replace("\r\n", "\n").replace('\r', '\n').removePrefix("\n")))
                return
            }
            if (n == "ul" || n == "ol") {
                flush()
                val start = el.attrs["start"]?.toIntOrNull() ?: 0
                lists.add(ListState(n == "ol", if (start > 0) start else 1))
                walkChildren(el, style, ctx)
                flush()
                lists.removeAt(lists.size - 1)
                return
            }
            if (n == "li") {
                val list = lists.lastOrNull() ?: ListState(false, 1)
                val mark = if (list.ordered) "${list.n++}." else "•"
                begin("li", maxOf(0, minOf(4, lists.size - 1)), mark)
                walkChildren(el, style, ctx)
                flush()
                return
            }
            if (n == "blockquote") {
                flush()
                walkChildren(el, style, ctx.copy(quote = true))
                flush()
                return
            }
            if (n == "tr") {
                flush()
                val cells = el.children.filterIsInstance<Node>().filter { it.local == "td" || it.local == "th" }.take(20)
                if (cells.isNotEmpty()) {
                    out.add(Block("row", cells = cells.map { c -> inlineRuns(c, if (c.local == "th") style.copy(b = true) else style) }))
                }
                return
            }
            if (n in BLOCK) {
                flush()
                walkChildren(el, style, ctx)
                flush()
                return
            }
            var s = style
            when (n) {
                "b", "strong" -> s = style.copy(b = true)
                "i", "em", "cite", "dfn", "var" -> s = style.copy(i = true)
                "code", "kbd", "samp", "tt" -> s = style.copy(code = true)
                "a" -> {
                    val link = externalLink(Xml.attr(el, "href"))
                    if (link.isNotEmpty()) s = style.copy(link = link)
                }
                "sup", "sub" -> push(if (n == "sup") "^" else "_", style, ctx)
                "font", "span" -> {
                    val st = (el.attrs["style"] ?: "").lowercase()
                    if (BOLD.containsMatchIn(st)) s = s.copy(b = true)
                    if (ITALIC.containsMatchIn(st)) s = s.copy(i = true)
                }
            }
            walkChildren(el, s, ctx)
        }

        walkRef = ::walk
        val start = if (root.local == "#root") Node(root.name, "body", root.attrs).also { it.children.addAll(root.children) } else root
        walk(start, Markdown.Style(), Ctx(quote = false, pre = false, inline = false))
        flush()
        return out
    }

    fun htmlToBlocks(text: String, image: (String, Node) -> ByteArray? = { _, _ -> null }): List<Block> {
        val root = Xml.parse(text, html = true)
        val bodies = ArrayList<Node>()
        fun seek(el: Node) {
            for (c in el.children) {
                if (c !is Node) continue
                if (c.local == "body") bodies.add(c) else if (c.local != "head") seek(c)
            }
        }
        seek(root)
        if (bodies.isEmpty()) return convert(root, image)
        return bodies.flatMap { convert(it, image) }
    }
}
