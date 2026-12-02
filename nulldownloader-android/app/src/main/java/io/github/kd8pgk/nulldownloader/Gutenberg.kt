package io.github.kd8pgk.nulldownloader

import java.net.URI

object Gutenberg {
    val HOSTS = listOf("www.gutenberg.org", "gutenberg.org")
    const val MAX_RDF_BYTES = 2L * 1024 * 1024
    const val BATCH_NOTE = 10

    private class Fmt(val suffix: String, val key: String, val label: String, val ext: String)

    private val FORMATS = listOf(
        Fmt(".epub.noimages", "epub-small", "EPUB, no images", ".epub"),
        Fmt(".epub3.images", "epub3", "EPUB 3 with images", ".epub"),
        Fmt(".epub.images", "epub", "EPUB with images", ".epub"),
        Fmt(".kf8.images", "kf8", "Kindle (KF8)", ".azw3"),
        Fmt(".kindle.images", "kindle", "Kindle (older)", ".mobi"),
        Fmt(".txt.utf-8", "txt", "Plain text (UTF-8)", ".txt"),
        Fmt(".html.images", "html", "HTML with images", ".html"),
    )

    private val CDATA = Regex("""<!\[CDATA\[([\s\S]*?)\]\]>""")
    private val TAG = Regex("<[^>]*>")
    private val ENTITY = Regex("""&(#x[0-9a-f]+|#\d+|[a-z]+);""", RegexOption.IGNORE_CASE)
    private val CONTROL = Regex("""[\x00-\x1f\x7f]""")
    private val SPACES = Regex("""\s+""")
    private val RDF_HEAD = Regex("""<rdf:RDF[\s>]""")
    private val ABOUT_ID = Regex("""rdf:about="ebooks/(\d+)"""")
    private val FILE = Regex("""<pgterms:file\s+rdf:about="([^"]+)"\s*>([\s\S]*?)</pgterms:file\s*>""", RegexOption.IGNORE_CASE)
    private val EBOOK_PATH = Regex("^/ebooks/(\\d{1,7})/?$")
    private val UNSAFE_NAME = Regex("""[\\/:*?"<>|]""")
    private val ENTITIES = mapOf("amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'")

    fun match(url: String): BookLink? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        val scheme = u.scheme?.lowercase() ?: return null
        val host = u.host?.lowercase() ?: return null
        if (host !in HOSTS) return null
        val m = EBOOK_PATH.find(u.rawPath ?: "") ?: return null
        val id = m.groupValues[1].toInt()
        val base = "$scheme://${Books.hostPort(u)}"
        return BookLink("gutenberg", "$base/ebooks/$id.rdf", "$base/ebooks/$id", "")
    }

    private fun entity(e: String): String? {
        if (e.startsWith("#")) {
            val n = if (e.length > 1 && (e[1] == 'x' || e[1] == 'X')) e.substring(2).toIntOrNull(16) else e.substring(1).toIntOrNull()
            return if (n != null && n in 1 until 0x110000) String(Character.toChars(n)) else ""
        }
        return ENTITIES[e.lowercase()]
    }

    fun decode(v: String?): String = (v ?: "")
        .replace(CDATA) { it.groupValues[1] }
        .replace(TAG, " ")
        .replace(ENTITY) { m -> entity(m.groupValues[1]) ?: m.value }
        .replace(CONTROL, " ")
        .replace(SPACES, " ")
        .trim()

    private fun first(block: String, name: String): String =
        Regex("<$name(?:\\s[^>]*)?>([\\s\\S]*?)</$name\\s*>", RegexOption.IGNORE_CASE).find(block)?.groupValues?.get(1) ?: ""

    private fun all(block: String, name: String): List<String> =
        Regex("<$name(?:\\s[^>]*)?>([\\s\\S]*?)</$name\\s*>", RegexOption.IGNORE_CASE).findAll(block).map { it.groupValues[1] }.toList()

    private fun formatOf(url: String): Fmt? {
        val lower = url.lowercase()
        return FORMATS.firstOrNull { lower.endsWith(it.suffix) }
    }

    private fun resolve(lookup: String, href: String): String? = try {
        URI(lookup).resolve(href).toString()
    } catch (e: Exception) {
        null
    }

    fun parseRdf(xml: String, lookup: String, source: String): Book {
        if (!RDF_HEAD.containsMatchIn(xml.take(4096))) throw BookError("not a Project Gutenberg catalogue record")
        val ebook = first(xml, "pgterms:ebook")
        if (ebook.isEmpty()) throw BookError("the catalogue record has no book")
        val title = decode(first(ebook, "dcterms:title")).take(300).ifEmpty { "Untitled" }
        val authors = all(ebook, "dcterms:creator").map { decode(first(it, "pgterms:name")) }.filter { it.isNotEmpty() }.take(10)
        val language = decode(first(first(ebook, "dcterms:language"), "rdf:value")).take(20)
        val rights = decode(first(ebook, "dcterms:rights")).take(300)
        val id = ABOUT_ID.find(xml)?.groupValues?.get(1)?.toIntOrNull() ?: 0
        val ranked = mutableListOf<Pair<Int, BookFormat>>()
        val keys = HashSet<String>()
        val rank = FORMATS.withIndex().associate { it.value.key to it.index }
        for (m in FILE.findAll(xml)) {
            val f = formatOf(m.groupValues[1]) ?: continue
            val url = resolve(lookup, decode(m.groupValues[1])) ?: continue
            val link = Links.normalize(url).first ?: continue
            if (Books.hostOf(link.url) !in HOSTS) continue
            if (!keys.add(f.key)) continue
            val size = decode(first(m.groupValues[2], "dcterms:extent")).toLongOrNull()?.takeIf { it > 0 } ?: 0L
            ranked += (rank[f.key] ?: 0) to BookFormat(f.key, f.label, f.ext, link.url, size)
        }
        val formats = ranked.sortedBy { it.first }.map { it.second }
        return Book("gutenberg", id, title, authors, language, rights, source, formats, emptyList())
    }

    fun bookName(book: Book, ext: String): String {
        val who = book.authors.firstOrNull() ?: ""
        var stem = listOf(who, book.title).filter { it.isNotEmpty() }.joinToString(" - ").replace(UNSAFE_NAME, "_")
        if (stem.length > 140 - ext.length) stem = stem.take(140 - ext.length).trim()
        return Names.safe("$stem$ext")
    }

    fun credit(book: Book, source: String): String = Books.lines(
        listOf(
            book.title,
            if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "",
            "",
            "Project Gutenberg eBook #${book.id}",
            "Source: $source",
            if (book.language.isNotEmpty()) "Language: ${book.language}" else "",
            "Rights: ${book.rights.ifEmpty { "see the source page" }}",
            "",
            "This eBook is from Project Gutenberg (www.gutenberg.org). Its texts are free of",
            "copyright in the United States; check the laws of your own country before using",
            "one elsewhere. If you share the file with the Project Gutenberg name and licence",
            "in it, keep them as they are; the full licence is at www.gutenberg.org/license.",
            "",
        ),
    )
}
