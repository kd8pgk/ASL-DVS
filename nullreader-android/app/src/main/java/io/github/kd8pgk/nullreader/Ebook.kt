package io.github.kd8pgk.nullreader

import java.net.URLDecoder
import java.nio.charset.Charset
import java.util.Base64

object Ebook {
    private val FONT_OBFUSCATION = setOf("http://www.idpf.org/2008/embedding", "http://ns.adobe.com/pdf/enc#rc")
    private val SCHEME = Regex("^[a-z][a-z0-9+.-]*:", RegexOption.IGNORE_CASE)
    private val HTTP = Regex("^https?://", RegexOption.IGNORE_CASE)
    private val WS = Regex("\\s+")
    private val XML_SPACES = Regex("[ \\t\\r\\n]+")
    private val HTML_TYPE = Regex("html|xml")
    private val ENCODING = Regex("encoding\\s*=\\s*[\"']([A-Za-z0-9_-]+)[\"']")
    private val BOLD_W = Regex("bold|[6-9]00")
    private val HEADING_NAME = Regex("^heading\\s*(\\d)$")
    private val IMAGE_NAME = Regex("\\.(jpe?g|png|gif|webp)$", RegexOption.IGNORE_CASE)
    private val IMAGE_NAME_C = Regex("\\.(jpe?g|png|webp)$", RegexOption.IGNORE_CASE)
    private val JUNK = Regex("(^|/)(__macosx|\\.)", RegexOption.IGNORE_CASE)
    private val COMICINFO = Regex("(^|/)comicinfo\\.xml$", RegexOption.IGNORE_CASE)

    fun normalizePath(p: String): String? {
        val out = ArrayList<String>()
        for (seg in p.split('/')) {
            when (seg) {
                "", "." -> {}
                ".." -> if (out.isEmpty()) return null else out.removeAt(out.size - 1)
                else -> out.add(seg)
            }
        }
        return out.joinToString("/")
    }

    fun resolve(base: String, href: String): String {
        var h = href.substringBefore('#').substringBefore('?')
        h = try {
            URLDecoder.decode(h.replace("+", "%2B"), "UTF-8")
        } catch (_: Exception) {
            h
        }
        if (h.isEmpty() || SCHEME.containsMatchIn(h)) return ""
        val dir = if (base.contains('/')) base.substringBeforeLast('/') else ""
        return normalizePath(if (h.startsWith("/")) h else "$dir/$h") ?: ""
    }

    fun naturalCompare(a: String, b: String): Int {
        var i = 0
        var j = 0
        while (i < a.length && j < b.length) {
            if (a[i].isDigit() && b[j].isDigit()) {
                var ei = i
                while (ei < a.length && a[ei].isDigit()) ei++
                var ej = j
                while (ej < b.length && b[ej].isDigit()) ej++
                val na = a.substring(i, ei).trimStart('0')
                val nb = b.substring(j, ej).trimStart('0')
                if (na.length != nb.length) return na.length - nb.length
                val c = na.compareTo(nb)
                if (c != 0) return c
                i = ei
                j = ej
            } else {
                val c = a[i].lowercaseChar().compareTo(b[j].lowercaseChar())
                if (c != 0) return c
                i++
                j++
            }
        }
        return (a.length - i) - (b.length - j)
    }

    private fun checkEpubDrm(zip: ZipArchive) {
        if (zip.has("META-INF/rights.xml")) throw BookError("this EPUB is locked with DRM (Adobe rights), so it cannot be read")
        val enc = zip.text("META-INF/encryption.xml", 4L * 1024 * 1024) ?: return
        val doc = Xml.parse(enc)
        val methods = Xml.find(doc) { it.local == "encryptionmethod" }.map { Xml.attr(it, "algorithm").lowercase() }
        if (methods.any { it !in FONT_OBFUSCATION }) throw BookError("this EPUB is locked with DRM, so it cannot be read")
    }

    fun readEpub(buf: ByteArray): Doc {
        val zip = ZipArchive.open(buf)
        checkEpubDrm(zip)
        val container = zip.text("META-INF/container.xml", 1024L * 1024)
        var opfPath = ""
        if (container != null) {
            val rf = Xml.first(Xml.parse(container), "rootfile")
            if (rf != null) opfPath = ZipArchive.cleanName(Xml.attr(rf, "full-path"))
        }
        if (opfPath.isEmpty() || !zip.has(opfPath)) opfPath = zip.names().firstOrNull { it.lowercase().endsWith(".opf") } ?: ""
        if (opfPath.isEmpty()) throw BookError("this EPUB has no table of contents file (OPF)")
        val opf = Xml.parse(zip.text(opfPath, 8L * 1024 * 1024) ?: "")
        val titleEl = Xml.first(opf, "title")
        class Item(val href: String, val type: String)
        val manifest = HashMap<String, Item>()
        for (it in Xml.find(opf) { e -> e.local == "item" }) {
            manifest[Xml.attr(it, "id")] = Item(resolve(opfPath, Xml.attr(it, "href")), Xml.attr(it, "media-type").lowercase())
        }
        val order = Xml.find(opf) { it.local == "itemref" }
            .filter { Xml.attr(it, "linear").lowercase() != "no" }
            .mapNotNull { manifest[Xml.attr(it, "idref")] }
        val docs = order.filter { it.href.isNotEmpty() && zip.has(it.href) && HTML_TYPE.containsMatchIn(it.type.ifEmpty { "html" }) }
        if (docs.isEmpty()) throw BookError("this EPUB has no readable chapters")
        val images = Images()
        val raw = ArrayList<Block>()
        for (d in docs) {
            val xhtml = zip.text(d.href, 32L * 1024 * 1024) ?: continue
            val image = { src: String, _: Node ->
                val p = resolve(d.href, src)
                if (p.isEmpty() || !zip.has(p) || zip.size(p) > Blocks.MAX_IMAGE) null else images.take(zip.read(p))
            }
            val blocks = Html.htmlToBlocks(xhtml, image)
            if (raw.isNotEmpty() && blocks.isNotEmpty()) raw.add(Block("hr"))
            raw.addAll(blocks)
        }
        return Blocks.finish(raw, if (titleEl != null) Xml.textOf(titleEl) else "")
    }

    private fun fb2Runs(el: Node, style: Markdown.Style = Markdown.Style(), out: MutableList<Run> = ArrayList()): MutableList<Run> {
        for (c in el.children) {
            if (c is String) {
                out.add(Run(XML_SPACES.replace(c, " "), style.b, style.i, style.code, style.link))
            } else {
                c as Node
                when (c.local) {
                    "emphasis" -> fb2Runs(c, style.copy(i = true), out)
                    "strong" -> fb2Runs(c, style.copy(b = true), out)
                    "code" -> fb2Runs(c, style.copy(code = true), out)
                    "a" -> {
                        val href = Xml.attr(c, "href")
                        fb2Runs(c, if (HTTP.containsMatchIn(href)) style.copy(link = href) else style, out)
                    }
                    else -> fb2Runs(c, style, out)
                }
            }
        }
        return out
    }

    fun decodeXml(buf: ByteArray): String {
        val head = String(buf, 0, minOf(200, buf.size), Charsets.ISO_8859_1)
        val m = ENCODING.find(head)
        val enc = m?.groupValues?.get(1)?.lowercase() ?: "utf-8"
        val cs = try {
            Charset.forName(enc)
        } catch (_: Exception) {
            Charsets.UTF_8
        }
        return String(buf, cs).removePrefix("\ufeff")
    }

    fun readFb2Text(text: String): Doc {
        val doc = Xml.parse(text)
        val fb = Xml.first(doc, "fictionbook") ?: throw BookError("this is not a FictionBook file")
        val binaries = HashMap<String, String>()
        for (b in Xml.find(fb) { it.local == "binary" }) binaries[Xml.attr(b, "id")] = Xml.textOf(b)
        val images = Images()
        fun imageOf(href: String): ByteArray? {
            val id = href.removePrefix("#")
            val data = binaries[id] ?: return null
            if (data.length > Blocks.MAX_IMAGE * 1.4) return null
            return try {
                images.take(Base64.getDecoder().decode(WS.replace(data, "")))
            } catch (_: IllegalArgumentException) {
                null
            }
        }
        val title = Xml.first(fb, "book-title")
        val raw = ArrayList<Block>()
        fun section(el: Node, depth: Int, quote: Boolean, self: (Node, Int, Boolean) -> Unit) {
            for (c in el.children) {
                if (c !is Node) continue
                when (c.local) {
                    "title" -> {
                        val runs = ArrayList<Run>()
                        Xml.find(c) { it.local == "p" }.forEachIndexed { i, p ->
                            if (i > 0) runs.add(Run(" \u2014 "))
                            runs.addAll(fb2Runs(p))
                        }
                        raw.add(Block("h", runs = runs, level = maxOf(1, minOf(4, depth))))
                    }
                    "subtitle" -> raw.add(Block("h", runs = fb2Runs(c), level = minOf(4, depth + 1)))
                    "p" -> raw.add(Block(if (quote) "q" else "p", runs = fb2Runs(c)))
                    "empty-line" -> {}
                    "image" -> imageOf(Xml.attr(c, "href"))?.let { raw.add(Block("img", image = it)) }
                    "poem" -> {
                        for (part in c.children) {
                            if (part !is Node) continue
                            if (part.local == "title") raw.add(Block("h", runs = fb2Runs(part), level = minOf(4, depth + 1)))
                            if (part.local == "stanza") {
                                val lines = part.children.filterIsInstance<Node>().filter { it.local == "v" }
                                    .map { VLine(WS.replace(Xml.textOf(it), " ").trim(), 0) }
                                if (lines.isNotEmpty()) raw.add(Block("v", lines = lines))
                            }
                            if (part.local == "text-author") raw.add(Block("q", runs = fb2Runs(part)))
                        }
                    }
                    "epigraph", "cite" -> self(c, depth, true)
                    "text-author" -> raw.add(Block("q", runs = fb2Runs(c, Markdown.Style(i = true))))
                    "table" -> {
                        for (tr in c.children) {
                            if (tr is Node && tr.local == "tr") {
                                raw.add(Block("row", cells = tr.children.filterIsInstance<Node>().map { fb2Runs(it) }))
                            }
                        }
                    }
                    "section" -> self(c, depth + 1, quote)
                }
            }
        }
        lateinit var walkSection: (Node, Int, Boolean) -> Unit
        walkSection = { el, depth, quote -> section(el, depth, quote, walkSection) }
        val bodies = fb.children.filterIsInstance<Node>().filter { it.local == "body" }
        bodies.forEachIndexed { i, body ->
            if (i > 0) raw.add(Block("hr"))
            walkSection(body, 0, false)
        }
        val cover = Xml.first(Xml.first(fb, "description") ?: fb, "coverpage")
        if (cover != null) {
            val img = Xml.first(cover, "image")
            val bytes = if (img != null) imageOf(Xml.attr(img, "href")) else null
            if (bytes != null) raw.add(0, Block("img", image = bytes, alt = "cover"))
        }
        return Blocks.finish(raw, if (title != null) Xml.textOf(title) else "")
    }

    fun readFb2(buf: ByteArray): Doc {
        if (ZipArchive.isZip(buf)) {
            val zip = ZipArchive.open(buf)
            val name = zip.names().firstOrNull { it.lowercase().endsWith(".fb2") } ?: throw BookError("this archive holds no FictionBook file")
            return readFb2Text(decodeXml(zip.read(name) ?: ByteArray(0)))
        }
        return readFb2Text(decodeXml(buf))
    }

    private class OStyle(val b: Boolean, val i: Boolean, val parent: String, val level: Int, val display: String)

    private fun odtStyles(doc: Node): HashMap<String, OStyle> {
        val styles = HashMap<String, OStyle>()
        for (s in Xml.find(doc) { it.local == "style" }) {
            val name = Xml.attr(s, "name")
            val props = Xml.first(s, "text-properties")
            styles[name] = OStyle(
                b = props != null && BOLD_W.containsMatchIn(Xml.attr(props, "font-weight")),
                i = props != null && Xml.attr(props, "font-style") == "italic",
                parent = Xml.attr(s, "parent-style-name"),
                level = Xml.attr(s, "default-outline-level").toIntOrNull() ?: 0,
                display = Xml.attr(s, "display-name").ifEmpty { name },
            )
        }
        return styles
    }

    fun readOdt(buf: ByteArray): Doc {
        val zip = ZipArchive.open(buf)
        val content = zip.text("content.xml", 48L * 1024 * 1024) ?: throw BookError("this ODT has no content")
        val doc = Xml.parse(content)
        val stylesText = zip.text("styles.xml", 16L * 1024 * 1024)
        val styles = odtStyles(doc)
        if (stylesText != null) for ((k, v) in odtStyles(Xml.parse(stylesText))) if (!styles.containsKey(k)) styles[k] = v
        class Look(var b: Boolean = false, var i: Boolean = false, var level: Int = 0, var title: Boolean = false)
        fun look(name: String): Look {
            var s = styles[name]
            val out = Look()
            var n = 0
            while (s != null && n < 10) {
                out.b = out.b || s.b
                out.i = out.i || s.i
                out.level = if (out.level != 0) out.level else s.level
                if (s.display.equals("title", ignoreCase = true)) out.title = true
                s = styles[s.parent]
                n++
            }
            return out
        }
        val images = Images()
        val raw = ArrayList<Block>()
        fun runs(el: Node, style: Markdown.Style, out: MutableList<Run> = ArrayList()): MutableList<Run> {
            for (c in el.children) {
                if (c is String) {
                    out.add(Run(c, style.b, style.i, style.code, style.link))
                    continue
                }
                c as Node
                when (c.local) {
                    "s" -> out.add(Run(" ".repeat(minOf(50, Xml.attr(c, "c").toIntOrNull() ?: 1)), style.b, style.i, false, style.link))
                    "tab" -> out.add(Run("\t", style.b, style.i, false, style.link))
                    "line-break" -> out.add(Run("\n", style.b, style.i, false, style.link))
                    "note" -> {}
                    "span" -> {
                        val l = look(Xml.attr(c, "style-name"))
                        runs(c, style.copy(b = style.b || l.b, i = style.i || l.i), out)
                    }
                    "a" -> {
                        val href = Xml.attr(c, "href")
                        runs(c, if (HTTP.containsMatchIn(href)) style.copy(link = href) else style, out)
                    }
                    "frame" -> {
                        val img = Xml.first(c, "image")
                        val p = if (img != null) ZipArchive.cleanName(Xml.attr(img, "href")) else ""
                        val bytes = if (p.isNotEmpty() && zip.has(p) && zip.size(p) <= Blocks.MAX_IMAGE) images.take(zip.read(p)) else null
                        if (bytes != null) raw.add(Block("img", image = bytes))
                    }
                    else -> runs(c, style, out)
                }
            }
            return out
        }
        fun walk(children: List<Any>, depth: Int, self: (List<Any>, Int) -> Unit) {
            for (c in children) {
                if (c !is Node) continue
                when (c.local) {
                    "h" -> {
                        val l = Xml.attr(c, "outline-level").toIntOrNull() ?: 1
                        raw.add(Block("h", runs = runs(c, Markdown.Style()), level = minOf(4, l)))
                    }
                    "p" -> {
                        val l = look(Xml.attr(c, "style-name"))
                        val r = runs(c, Markdown.Style(b = l.b, i = l.i))
                        when {
                            l.title -> raw.add(Block("h", runs = r, level = 1))
                            l.level != 0 -> raw.add(Block("h", runs = r, level = minOf(4, l.level)))
                            else -> raw.add(Block("p", runs = r))
                        }
                    }
                    "list" -> {
                        for (item in c.children) {
                            if (item !is Node || item.local != "list-item") continue
                            var firstPara = true
                            for (part in item.children) {
                                if (part !is Node) continue
                                if (part.local == "list") {
                                    self(listOf(part), depth + 1)
                                } else if (part.local == "p" || part.local == "h") {
                                    raw.add(Block("li", depth = minOf(4, depth), mark = if (firstPara) "\u2022" else "", runs = runs(part, Markdown.Style())))
                                    firstPara = false
                                }
                            }
                        }
                    }
                    "table" -> {
                        for (tr in Xml.find(c) { it.local == "table-row" }) {
                            raw.add(Block("row", cells = tr.children.filterIsInstance<Node>().filter { it.local == "table-cell" }.map { runs(it, Markdown.Style()) }))
                        }
                    }
                    "section", "text", "body", "index-body", "table-of-content" -> self(c.children, depth)
                }
            }
        }
        lateinit var walkOdt: (List<Any>, Int) -> Unit
        walkOdt = { children, depth -> walk(children, depth, walkOdt) }
        val body = Xml.first(doc, "text") ?: throw BookError("this ODT has no text")
        walkOdt(body.children, 0)
        val meta = zip.text("meta.xml", 1024L * 1024)
        val t = if (meta != null) Xml.first(Xml.parse(meta), "title") else null
        return Blocks.finish(raw, if (t != null) Xml.textOf(t) else "")
    }

    private class Rel(val target: String, val external: Boolean)

    private fun docxRels(zip: ZipArchive, file: String): Map<String, Rel> {
        val rels = HashMap<String, Rel>()
        val dir = if (file.contains('/')) file.substringBeforeLast('/') else ""
        val relPath = (if (dir.isEmpty()) "" else "$dir/") + "_rels/" + file.substringAfterLast('/') + ".rels"
        val t = zip.text(relPath, 4L * 1024 * 1024) ?: return rels
        for (r in Xml.find(Xml.parse(t)) { it.local == "relationship" }) {
            val target = Xml.attr(r, "target")
            val external = Xml.attr(r, "targetmode").lowercase() == "external"
            rels[Xml.attr(r, "id")] = Rel(if (external) target else resolve(file, target), external)
        }
        return rels
    }

    fun readDocx(buf: ByteArray): Doc {
        val zip = ZipArchive.open(buf)
        val file = "word/document.xml"
        val xml = zip.text(file, 48L * 1024 * 1024) ?: throw BookError("this DOCX has no document")
        val doc = Xml.parse(xml)
        val rels = docxRels(zip, file)
        val levels = HashMap<String, Int>()
        val stylesXml = zip.text("word/styles.xml", 16L * 1024 * 1024)
        if (stylesXml != null) {
            for (s in Xml.find(Xml.parse(stylesXml)) { it.local == "style" }) {
                val id = Xml.attr(s, "styleid")
                val nameEl = Xml.first(s, "name")
                val name = if (nameEl != null) Xml.attr(nameEl, "val").lowercase() else ""
                val ol = Xml.first(s, "outlinelvl")
                var level = 0
                val m = HEADING_NAME.find(name)
                if (m != null) level = m.groupValues[1].toInt()
                else if (name == "title") level = 1
                else if (ol != null) level = (Xml.attr(ol, "val").toIntOrNull() ?: 0) + 1
                if (name.contains("quote")) level = -1
                if (level != 0) levels[id] = level
            }
        }
        val images = Images()
        val raw = ArrayList<Block>()
        fun flag(rpr: Node?, local: String): Boolean {
            val e = rpr?.children?.firstOrNull { it is Node && it.local == local } as Node? ?: return false
            val v = Xml.attr(e, "val").lowercase()
            return v != "0" && v != "false" && v != "none"
        }
        class Para(val out: List<Run>, val pics: List<Block>)
        fun runsOf(p: Node): Para {
            val out = ArrayList<Run>()
            val pics = ArrayList<Block>()
            fun run(r: Node, link: String) {
                val rpr = r.children.firstOrNull { it is Node && it.local == "rpr" } as Node?
                val b = flag(rpr, "b")
                val i = flag(rpr, "i")
                for (c in r.children) {
                    if (c !is Node) continue
                    when (c.local) {
                        "t" -> out.add(Run(Xml.textOf(c), b, i, false, link))
                        "tab" -> out.add(Run("\t", b, i, false, link))
                        "br", "cr" -> out.add(Run("\n", b, i, false, link))
                        "drawing", "pict" -> {
                            for (blip in Xml.find(c) { it.local == "blip" || it.local == "imagedata" }) {
                                val rel = rels[Xml.attr(blip, "embed", "id")]
                                if (rel != null && !rel.external && zip.has(rel.target) && zip.size(rel.target) <= Blocks.MAX_IMAGE) {
                                    val bytes = images.take(zip.read(rel.target))
                                    if (bytes != null) pics.add(Block("img", image = bytes))
                                }
                            }
                        }
                    }
                }
            }
            fun walkP(el: Node, link: String, self: (Node, String) -> Unit) {
                for (c in el.children) {
                    if (c !is Node) continue
                    when (c.local) {
                        "r" -> run(c, link)
                        "hyperlink" -> {
                            val rel = rels[Xml.attr(c, "id")]
                            self(c, if (rel != null && rel.external && HTTP.containsMatchIn(rel.target)) rel.target else "")
                        }
                        "ins", "smarttag", "sdt", "sdtcontent", "fldsimple" -> self(c, link)
                    }
                }
            }
            lateinit var walker: (Node, String) -> Unit
            walker = { el, link -> walkP(el, link, walker) }
            walker(p, "")
            return Para(out, pics)
        }
        fun para(p: Node) {
            val ppr = p.children.firstOrNull { it is Node && it.local == "ppr" } as Node?
            val st = if (ppr != null) Xml.first(ppr, "pstyle") else null
            val level = if (st != null) levels[Xml.attr(st, "val")] ?: 0 else 0
            val num = if (ppr != null) Xml.first(ppr, "numpr") else null
            val ilvlEl = if (num != null) Xml.first(num, "ilvl") else null
            val ilvl = if (ilvlEl != null) Xml.attr(ilvlEl, "val").toIntOrNull() ?: 0 else 0
            val r = runsOf(p)
            raw.addAll(r.pics)
            when {
                level > 0 -> raw.add(Block("h", runs = r.out, level = minOf(4, level)))
                level < 0 -> raw.add(Block("q", runs = r.out))
                num != null -> raw.add(Block("li", depth = minOf(4, ilvl), mark = "\u2022", runs = r.out))
                else -> raw.add(Block("p", runs = r.out))
            }
        }
        fun walk(el: Node, self: (Node) -> Unit) {
            for (c in el.children) {
                if (c !is Node) continue
                when (c.local) {
                    "p" -> para(c)
                    "tbl" -> {
                        for (tr in c.children) {
                            if (tr !is Node || tr.local != "tr") continue
                            val cells = tr.children.filterIsInstance<Node>().filter { it.local == "tc" }.map { tc ->
                                val runs = ArrayList<Run>()
                                Xml.find(tc) { it.local == "p" }.forEachIndexed { i, p ->
                                    if (i > 0) runs.add(Run(" "))
                                    runs.addAll(runsOf(p).out)
                                }
                                runs
                            }
                            raw.add(Block("row", cells = cells))
                        }
                    }
                    "sdt", "sdtcontent", "body", "customxml" -> self(c)
                }
            }
        }
        lateinit var walkDoc: (Node) -> Unit
        walkDoc = { el -> walk(el, walkDoc) }
        val body = Xml.first(doc, "body") ?: throw BookError("this DOCX has no body")
        walkDoc(body)
        val core = zip.text("docProps/core.xml", 1024L * 1024)
        val t = if (core != null) Xml.first(Xml.parse(core), "title") else null
        return Blocks.finish(raw, if (t != null) Xml.textOf(t) else "")
    }

    fun readCbz(buf: ByteArray): Doc {
        val zip = ZipArchive.open(buf)
        val pages = zip.names().filter { !JUNK.containsMatchIn(it) && IMAGE_NAME.containsMatchIn(it) }.sortedWith { a, b -> naturalCompare(a, b) }
        if (pages.isEmpty()) throw BookError("this comic archive holds no pictures")
        val images = Images()
        val raw = ArrayList<Block>()
        pages.forEachIndexed { i, p ->
            if (zip.size(p) > Blocks.MAX_IMAGE) return@forEachIndexed
            val bytes = images.take(zip.read(p))
            if (bytes != null) {
                raw.add(Block("h", runs = listOf(Run("Page ${i + 1}")), level = 4))
                raw.add(Block("img", image = bytes, alt = "page ${i + 1}"))
            }
        }
        if (raw.isEmpty()) throw BookError("none of the pictures in this comic could be shown")
        var title = ""
        val info = zip.names().firstOrNull { COMICINFO.containsMatchIn(it) }
        if (info != null) {
            val t = Xml.first(Xml.parse(zip.text(info, 1024L * 1024) ?: ""), "title")
            if (t != null) title = Xml.textOf(t)
        }
        val d = Blocks.finish(raw, title)
        return Doc(d.blocks, d.text, d.title, comic = true)
    }

    fun zipKind(buf: ByteArray, ext: String): String {
        val zip = ZipArchive.open(buf)
        val mt = if (zip.has("mimetype")) (zip.text("mimetype", 1024) ?: "").trim() else ""
        if (mt == "application/epub+zip" || ext == ".epub") return "epub"
        if (mt.contains("opendocument.text") || ext == ".odt") return "odt"
        if (zip.has("word/document.xml")) return "docx"
        if (zip.names().any { it.lowercase().endsWith(".fb2") }) return "fb2"
        if (ext == ".cbz" || zip.names().any { IMAGE_NAME_C.containsMatchIn(it) }) return "cbz"
        return ""
    }
}
