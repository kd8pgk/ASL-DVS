package io.github.kd8pgk.nulldownloader

import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL

class BookError(message: String) : Exception(message)

class BookLink(val site: String, val lookup: String, val page: String, val base: String)

class BookFormat(val key: String, val label: String, val ext: String, val url: String, val size: Long)

class BookChapter(val number: Int, val title: String, val url: String, val readers: List<String>)

class Book(
    val site: String,
    val id: Int,
    val title: String,
    val authors: List<String>,
    val language: String,
    val rights: String,
    val source: String,
    val formats: List<BookFormat>,
    val chapters: List<BookChapter>,
    val fileName: String = "",
)

class Fetched(val ok: Boolean, val body: String?, val reason: String)

object Books {
    const val UA = "NullDownloaderMobile"
    private const val TIMEOUT_MS = 30000

    fun match(url: String): BookLink? = Gutenberg.match(url) ?: LibriVox.match(url) ?: Commons.match(url)

    fun hostPort(u: URI): String = if (u.port >= 0) "${u.host ?: ""}:${u.port}" else u.host ?: ""

    fun hostOf(url: String): String = try {
        URI(url).host?.lowercase() ?: ""
    } catch (e: Exception) {
        ""
    }

    fun lines(list: List<String>): String = list.filterIndexed { i, l -> l.isNotEmpty() || i == 0 || list[i - 1].isNotEmpty() }.joinToString("\n")

    fun get(url: String, max: Long): Fetched {
        val c = try {
            URL(url).openConnection() as HttpURLConnection
        } catch (e: Exception) {
            return Fetched(false, null, e.javaClass.simpleName)
        }
        try {
            c.connectTimeout = TIMEOUT_MS
            c.readTimeout = TIMEOUT_MS
            c.useCaches = false
            c.setRequestProperty("Accept", "application/xml, application/json, text/html;q=0.9")
            c.setRequestProperty("User-Agent", Commons.userAgentFor(url, UA))
            val code = c.responseCode
            if (code != 200) return Fetched(false, null, "HTTP $code")
            val out = ByteArrayOutputStream()
            c.inputStream.use { s ->
                val buf = ByteArray(16384)
                while (true) {
                    val n = s.read(buf)
                    if (n < 0) break
                    out.write(buf, 0, n)
                    if (out.size() > max) return Fetched(false, null, "the answer was too big")
                }
            }
            return Fetched(true, out.toString("UTF-8"), "")
        } catch (e: Exception) {
            return Fetched(false, null, e.javaClass.simpleName)
        } finally {
            c.disconnect()
        }
    }

    fun lookup(link: BookLink, fetch: (String, Long) -> Fetched): ItemResult {
        return try {
            val book = when (link.site) {
                "gutenberg" -> fromGutenberg(link, fetch)
                "commons" -> fromCommons(link, fetch)
                else -> fromLibriVox(link, fetch)
            }
            if (book.formats.isEmpty()) return ItemResult(DownloadQueue.FAILED, "no downloadable format was listed for this book")
            val n = book.formats.size
            val name = if (book.site == "commons") Commons.fileName(book) else Names.safe(listOf(book.authors.firstOrNull() ?: "", book.title).filter { it.isNotEmpty() }.joinToString(" - "))
            ItemResult(
                DownloadQueue.BOOK,
                if (book.site == "commons") "a file: ${book.formats.size} to choose from" else "a book: $n format${if (n == 1) "" else "s"} to choose from",
                name = name,
                book = book,
            )
        } catch (e: BookError) {
            ItemResult(DownloadQueue.FAILED, e.message ?: "the book could not be read")
        }
    }

    private fun fromGutenberg(link: BookLink, fetch: (String, Long) -> Fetched): Book {
        val r = fetch(link.lookup, Gutenberg.MAX_RDF_BYTES)
        if (!r.ok) throw BookError(if (r.reason.contains("404")) "Project Gutenberg has no book with that number" else "Project Gutenberg did not answer (${r.reason})")
        return Gutenberg.parseRdf(r.body ?: "", link.lookup, link.page)
    }

    private fun fromCommons(link: BookLink, fetch: (String, Long) -> Fetched): Book {
        val r = fetch(link.lookup, Commons.MAX_JSON_BYTES)
        if (!r.ok) throw BookError("Wikimedia Commons did not answer (${r.reason})")
        return Commons.parse(r.body ?: "", link.page)
    }

    private fun fromLibriVox(link: BookLink, fetch: (String, Long) -> Fetched): Book {
        val p = fetch(link.lookup, LibriVox.MAX_PAGE_BYTES)
        if (!p.ok) throw BookError("LibriVox did not answer (${p.reason})")
        val id = LibriVox.idFromPage(p.body ?: "", link.base)
        if (id == 0) throw BookError("this LibriVox page is not a book page")
        val r = fetch(LibriVox.api(link.base, id), LibriVox.MAX_JSON_BYTES)
        if (!r.ok) throw BookError("the LibriVox catalogue did not answer (${r.reason})")
        return LibriVox.parseApi(r.body ?: "", link.page)
    }
}
