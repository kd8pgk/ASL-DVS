package io.github.kd8pgk.nulldownloader

import java.net.URI

object LibriVox {
    val HOSTS = listOf("librivox.org", "www.librivox.org")
    val FILE_HOSTS = listOf("archive.org", "www.archive.org")
    const val MAX_JSON_BYTES = 2L * 1024 * 1024
    const val MAX_PAGE_BYTES = 2L * 1024 * 1024
    const val MAX_CHAPTERS = 500
    private val RESERVED = setOf("api", "rss", "search", "reader", "author", "group", "genre", "pages", "forum", "wp-content", "wp-admin", "wp-login.php", "category", "tag")
    private val SLUG = Regex("^[a-z0-9][a-z0-9-]{2,200}$", RegexOption.IGNORE_CASE)
    private val CONTROL = Regex("""[\x00-\x1f\x7f]""")
    private val SPACES = Regex("""\s+""")
    private val UNSAFE_NAME = Regex("""[\\/:*?"<>|]""")

    fun match(url: String): BookLink? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        val scheme = u.scheme?.lowercase() ?: return null
        val host = u.host?.lowercase() ?: return null
        if (host !in HOSTS) return null
        val parts = (u.rawPath ?: "").split('/').filter { it.isNotEmpty() }
        if (parts.size != 1 || parts[0].lowercase() in RESERVED || !SLUG.matches(parts[0])) return null
        val base = "$scheme://${Books.hostPort(u)}"
        val page = "$base/${parts[0]}/"
        return BookLink("librivox", page, page, base)
    }

    fun idFromPage(html: String, base: String): Int {
        val rest = base.replaceFirst(Regex("^https?"), "")
        val re = Regex("(?:https?" + Regex.escape(rest) + "|^|[\"'\\s])/rss/(\\d{1,7})(?:[/\"'\\s?#]|$)", RegexOption.MULTILINE)
        return re.find(html)?.groupValues?.get(1)?.toIntOrNull() ?: 0
    }

    fun api(base: String, id: Int): String = "$base/api/feed/audiobooks/?id=$id&format=json&extended=1"

    private fun text(v: Any?, max: Int): String {
        if (v !is String && v !is Double) return ""
        return MiniJson.text(v, Int.MAX_VALUE).replace(CONTROL, " ").replace(SPACES, " ").trim().take(max)
    }

    private fun fileLink(v: Any?, okHosts: List<String>): String {
        val n = Links.normalize(text(v, Links.MAX_URL)).first ?: return ""
        val h = Books.hostOf(n.url)
        return if (okHosts.any { h == it || h.endsWith(".$it") }) n.url else ""
    }

    fun parseApi(body: String, fallbackSource: String): Book {
        val data = try {
            MiniJson.parse(body)
        } catch (e: Exception) {
            throw BookError("LibriVox did not answer with a book record")
        }
        val b = MiniJson.map(MiniJson.list(MiniJson.map(data)?.get("books"))?.firstOrNull()) ?: throw BookError("LibriVox has no such book")
        val authors = (MiniJson.list(b["authors"]) ?: emptyList()).mapNotNull { a ->
            MiniJson.map(a)?.let { m -> listOf(text(m["first_name"], 120), text(m["last_name"], 120)).filter { it.isNotEmpty() }.joinToString(" ") }?.takeIf { it.isNotEmpty() }
        }.take(10)
        val chapters = mutableListOf<BookChapter>()
        for (raw in (MiniJson.list(b["sections"]) ?: emptyList()).take(MAX_CHAPTERS)) {
            val s = MiniJson.map(raw) ?: continue
            val url = fileLink(s["listen_url"], FILE_HOSTS)
            if (url.isEmpty()) continue
            val readers = (MiniJson.list(s["readers"]) ?: emptyList()).mapNotNull { r ->
                MiniJson.map(r)?.let { text(it["display_name"], 120) }?.takeIf { it.isNotEmpty() }
            }.take(5)
            val number = text(s["section_number"], 6).toIntOrNull()?.takeIf { it != 0 } ?: (chapters.size + 1)
            chapters += BookChapter(number, text(s["title"], 200).ifEmpty { "Section ${chapters.size + 1}" }, url, readers)
        }
        val sorted = chapters.sortedBy { it.number }
        val zip = fileLink(b["url_zip_file"], FILE_HOSTS)
        val formats = mutableListOf<BookFormat>()
        if (sorted.isNotEmpty()) formats += BookFormat("chapters", "Chapter by chapter (${sorted.size} MP3 files)", ".mp3", "", 0)
        if (zip.isNotEmpty()) formats += BookFormat("zip", "Whole book (one ZIP of MP3s)", ".zip", zip, 0)
        val source = fileLink(b["url_librivox"], HOSTS).ifEmpty { fallbackSource }
        return Book(
            "librivox",
            text(b["id"], 10).toIntOrNull() ?: 0,
            text(b["title"], 300).ifEmpty { "Untitled" },
            authors,
            text(b["language"], 40),
            "LibriVox recordings are in the public domain.",
            source,
            formats,
            sorted,
        )
    }

    private fun stem(book: Book): String {
        val who = book.authors.firstOrNull() ?: ""
        return listOf(who, book.title).filter { it.isNotEmpty() }.joinToString(" - ").replace(UNSAFE_NAME, "_")
    }

    fun zipName(book: Book): String {
        var s = stem(book)
        if (s.length > 136) s = s.take(136).trim()
        return Names.safe("$s.zip")
    }

    fun chapterName(book: Book, ch: BookChapter): String {
        val width = maxOf(2, book.chapters.size.toString().length)
        val n = ch.number.toString().padStart(width, '0')
        var s = "${stem(book)} - $n - ${ch.title.replace(UNSAFE_NAME, "_")}"
        if (s.length > 136) s = s.take(136).trim()
        return Names.safe("$s.mp3")
    }

    fun credit(book: Book): String {
        val readers = book.chapters.flatMap { it.readers }.distinct()
        return Books.lines(
            listOf(
                book.title,
                if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "",
                "",
                "LibriVox recording #${book.id}",
                if (book.source.isNotEmpty()) "Source: ${book.source}" else "",
                if (book.language.isNotEmpty()) "Language: ${book.language}" else "",
                if (readers.isNotEmpty()) "Read by: ${readers.joinToString(", ")}" else "",
                "",
                "LibriVox recordings are in the public domain: free to listen to, copy and share.",
                "Thank you to the volunteers who read this book.",
                "",
            ),
        )
    }
}
