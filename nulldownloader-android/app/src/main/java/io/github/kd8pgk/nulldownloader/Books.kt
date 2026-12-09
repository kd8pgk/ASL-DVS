package io.github.kd8pgk.nulldownloader

import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.Locale

class BookMatch(val site: String, val lookup: String, val page: String, val base: String, val id: String = "")

class BookFile(val url: String, val name: String, val size: Long, val seconds: Int)

class BookFormat(val key: String, val label: String, val ext: String, val url: String, val size: Long, val files: List<BookFile> = emptyList())

class Chapter(val number: Int, val title: String, val url: String, val seconds: Int, val readers: List<String>)

class BookInfo(
    val site: String,
    val id: Int,
    val title: String,
    val authors: List<String>,
    val language: String,
    val rights: String,
    val formats: List<BookFormat>,
    val chapters: List<Chapter>,
    val totalSeconds: Int = 0,
    var source: String = "",
    val ident: String = "",
    val date: String = "",
    val licence: String = "",
    val licenceUrl: String = "",
    val creditLine: String = "",
    val attribution: Boolean = false,
    val fileName: String = "",
)

class BookParse(val book: BookInfo?, val error: String = "")

class BookEntry(val url: String, val host: String, val name: String, val credit: String, val hls: Boolean = false)

object Gutenberg {
    const val SITE = "gutenberg"
    const val MAX_RDF_BYTES = 2 * 1024 * 1024
    const val BATCH_NOTE = 10
    val HOSTS = listOf("www.gutenberg.org", "gutenberg.org")

    private class Fmt(val suffix: String, val key: String, val label: String, val ext: String, val rank: Int)

    private val FORMATS = listOf(
        Fmt(".epub.noimages", "epub-small", "EPUB, no images", ".epub", 1),
        Fmt(".epub3.images", "epub3", "EPUB 3 with images", ".epub", 2),
        Fmt(".epub.images", "epub", "EPUB with images", ".epub", 3),
        Fmt(".kf8.images", "kf8", "Kindle (KF8)", ".azw3", 4),
        Fmt(".kindle.images", "kindle", "Kindle (older)", ".mobi", 5),
        Fmt(".txt.utf-8", "txt", "Plain text (UTF-8)", ".txt", 6),
        Fmt(".html.images", "html", "HTML with images", ".html", 7),
    )
    private val PATH_RE = Regex("^/ebooks/(\\d{1,7})/?$")
    private val FILE_RE = Regex("<pgterms:file\\s+rdf:about=\"([^\"]+)\"\\s*>(.*?)</pgterms:file\\s*>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL))

    fun match(url: String): BookMatch? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        val scheme = (u.scheme ?: "").lowercase()
        if (scheme != "http" && scheme != "https") return null
        val host = (u.host ?: "").lowercase()
        if (host !in HOSTS) return null
        val m = PATH_RE.find(u.rawPath ?: "") ?: return null
        val id = m.groupValues[1].toInt()
        val base = "$scheme://${u.rawAuthority}"
        return BookMatch(SITE, "$base/ebooks/$id.rdf", "$base/ebooks/$id", base)
    }

    internal fun first(block: String, name: String): String {
        val n = Regex.escape(name)
        return Regex("<$n(?:\\s[^>]*)?>(.*?)</$n\\s*>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)).find(block)?.groupValues?.get(1) ?: ""
    }

    private fun all(block: String, name: String): List<String> {
        val n = Regex.escape(name)
        return Regex("<$n(?:\\s[^>]*)?>(.*?)</$n\\s*>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)).findAll(block).map { it.groupValues[1] }.toList()
    }

    private fun formatOf(url: String): Fmt? {
        val lower = url.lowercase()
        return FORMATS.firstOrNull { lower.endsWith(it.suffix) }
    }

    fun parseRdf(xml: String?, lookupUrl: String): BookParse {
        val text = xml ?: ""
        if (!Regex("<rdf:RDF[\\s>]").containsMatchIn(text.take(4096))) return BookParse(null, "not a Project Gutenberg catalogue record")
        val book = first(text, "pgterms:ebook")
        if (book.isEmpty()) return BookParse(null, "the catalogue record has no book")
        val title = Feed.decode(first(book, "dcterms:title")).take(300).ifEmpty { "Untitled" }
        val authors = all(book, "dcterms:creator").map { Feed.decode(first(it, "pgterms:name")) }.filter { it.isNotEmpty() }.take(10)
        val language = Feed.decode(first(first(book, "dcterms:language"), "rdf:value")).take(20)
        val rights = Feed.decode(first(book, "dcterms:rights")).take(300)
        val id = Regex("rdf:about=\"ebooks/(\\d+)\"").find(text)?.groupValues?.get(1)?.toIntOrNull() ?: 0
        val found = mutableListOf<Pair<Int, BookFormat>>()
        val base = try {
            URI(lookupUrl)
        } catch (e: Exception) {
            return BookParse(null, "not a Project Gutenberg catalogue record")
        }
        for (m in FILE_RE.findAll(text)) {
            val f = formatOf(m.groupValues[1]) ?: continue
            val abs = try {
                base.resolve(Feed.decode(m.groupValues[1]).replace(" ", "%20")).toString()
            } catch (e: Exception) {
                continue
            }
            val link = Links.normalize(abs).first ?: continue
            val host = try {
                URI(link.url).host?.lowercase() ?: continue
            } catch (e: Exception) {
                continue
            }
            if (host !in HOSTS) continue
            if (found.any { it.second.key == f.key }) continue
            val size = Feed.decode(first(m.groupValues[2], "dcterms:extent")).toLongOrNull()?.takeIf { it > 0 && it < 1_000_000_000_000L } ?: 0L
            found += f.rank to BookFormat(f.key, f.label, f.ext, link.url, size)
        }
        val formats = found.sortedBy { it.first }.map { it.second }
        return BookParse(BookInfo(SITE, id, title, authors, language, rights, formats, emptyList()))
    }

    fun bookName(book: BookInfo, ext: String): String {
        var stem = listOfNotNull(book.authors.firstOrNull(), book.title).filter { it.isNotEmpty() }.joinToString(" - ").replace(Regex("[\\\\/:*?\"<>|]"), "_")
        if (stem.length > 140 - ext.length) stem = stem.take(140 - ext.length).trim()
        return Names.safe("$stem$ext")
    }

    fun credit(book: BookInfo, source: String): String = Books.lines(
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

object LibriVox {
    const val SITE = "librivox"
    const val MAX_JSON_BYTES = 2 * 1024 * 1024
    const val MAX_PAGE_BYTES = 2 * 1024 * 1024
    const val MAX_CHAPTERS = 500
    val HOSTS = listOf("librivox.org", "www.librivox.org")
    val FILE_HOSTS = listOf("archive.org", "www.archive.org")
    private val RESERVED = setOf("api", "rss", "search", "reader", "author", "group", "genre", "pages", "forum", "wp-content", "wp-admin", "wp-login.php", "category", "tag")
    private val SLUG_RE = Regex("^[a-z0-9][a-z0-9-]{2,200}$", RegexOption.IGNORE_CASE)

    fun api(base: String, id: Int) = "$base/api/feed/audiobooks/?id=$id&format=json&extended=1"

    fun match(url: String): BookMatch? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        val scheme = (u.scheme ?: "").lowercase()
        if (scheme != "http" && scheme != "https") return null
        if ((u.host ?: "").lowercase() !in HOSTS) return null
        val parts = (u.rawPath ?: "").split('/').filter { it.isNotEmpty() }
        if (parts.size != 1 || parts[0].lowercase() in RESERVED || !SLUG_RE.matches(parts[0])) return null
        val base = "$scheme://${u.rawAuthority}"
        return BookMatch(SITE, "$base/${parts[0]}/", "$base/${parts[0]}/", base)
    }

    fun idFromPage(html: String?, base: String): Int {
        val authority = base.substringAfter("://")
        val re = Regex("(?:https?://${Regex.escape(authority)}|^|[\"'\\s])/rss/(\\d{1,7})(?:[/\"'\\s?#]|$)", setOf(RegexOption.MULTILINE, RegexOption.IGNORE_CASE))
        return re.find(html ?: "")?.groupValues?.get(1)?.toIntOrNull() ?: 0
    }

    private fun text(v: Any?, max: Int): String = MiniJson.text(v, 100000).replace(Regex("[\\x00-\\x1f\\x7f]"), " ").replace(Regex("\\s+"), " ").trim().take(max)

    private fun fileLink(v: Any?, ok: List<String>): String {
        val link = Links.normalize(text(v, Links.MAX_URL)).first ?: return ""
        val h = try {
            URI(link.url).host?.lowercase() ?: return ""
        } catch (e: Exception) {
            return ""
        }
        return if (ok.any { h == it || h.endsWith(".$it") }) link.url else ""
    }

    fun secs(v: Any?): Int {
        val s = text(v, 20)
        if (Regex("^\\d{1,9}$").matches(s)) return s.toInt()
        val m = Regex("^(?:(\\d+):)?(\\d{1,2}):(\\d{1,2})$").find(s) ?: return 0
        return (m.groupValues[1].toIntOrNull() ?: 0) * 3600 + m.groupValues[2].toInt() * 60 + m.groupValues[3].toInt()
    }

    fun parseApi(body: String?, ok: List<String> = FILE_HOSTS): BookParse {
        val root = MiniJson.parse(body) ?: return BookParse(null, "LibriVox did not answer with a book record")
        val books = MiniJson.map(root)?.get("books") ?: return BookParse(null, "LibriVox did not answer with a book record")
        val b = MiniJson.map(MiniJson.list(books)?.firstOrNull()) ?: return BookParse(null, "LibriVox has no such book")
        val authors = (MiniJson.list(b["authors"]) ?: emptyList()).mapNotNull { a ->
            val m = MiniJson.map(a) ?: return@mapNotNull null
            text(listOf(MiniJson.text(m["first_name"], 200), MiniJson.text(m["last_name"], 200)).filter { it.isNotEmpty() }.joinToString(" "), 120).ifEmpty { null }
        }.take(10)
        val chapters = mutableListOf<Chapter>()
        for (raw in (MiniJson.list(b["sections"]) ?: emptyList()).take(MAX_CHAPTERS)) {
            val s = MiniJson.map(raw) ?: continue
            val url = fileLink(s["listen_url"], ok)
            if (url.isEmpty()) continue
            val readers = (MiniJson.list(s["readers"]) ?: emptyList()).mapNotNull { r -> text(MiniJson.map(r)?.get("display_name"), 120).ifEmpty { null } }.take(5)
            val number = text(s["section_number"], 6).toIntOrNull()?.takeIf { it != 0 } ?: (chapters.size + 1)
            chapters += Chapter(number, text(s["title"], 200).ifEmpty { "Section ${chapters.size + 1}" }, url, secs(s["playtime"]), readers)
        }
        chapters.sortBy { it.number }
        val zip = fileLink(b["url_zip_file"], ok)
        val formats = mutableListOf<BookFormat>()
        if (chapters.isNotEmpty()) formats += BookFormat("chapters", "Chapter by chapter (${chapters.size} MP3 files)", ".mp3", "", 0)
        if (zip.isNotEmpty()) formats += BookFormat("zip", "Whole book (one ZIP of MP3s)", ".zip", zip, 0)
        val total = secs(b["totaltimesecs"]).takeIf { it > 0 } ?: secs(b["totaltime"])
        return BookParse(
            BookInfo(
                SITE, text(b["id"], 10).toIntOrNull() ?: 0, text(b["title"], 300).ifEmpty { "Untitled" }, authors, text(b["language"], 40),
                "LibriVox recordings are in the public domain.", formats, chapters, total, fileLink(b["url_librivox"], HOSTS),
            ),
        )
    }

    private fun stem(book: BookInfo): String = listOfNotNull(book.authors.firstOrNull(), book.title).filter { it.isNotEmpty() }.joinToString(" - ").replace(Regex("[\\\\/:*?\"<>|]"), "_")

    fun zipName(book: BookInfo): String {
        var s = stem(book)
        if (s.length > 136) s = s.take(136).trim()
        return Names.safe("$s.zip")
    }

    fun chapterName(book: BookInfo, ch: Chapter): String {
        val width = maxOf(2, book.chapters.size.toString().length)
        val n = ch.number.toString().padStart(width, '0')
        var s = "${stem(book)} - $n - ${ch.title.replace(Regex("[\\\\/:*?\"<>|]"), "_")}"
        if (s.length > 136) s = s.take(136).trim()
        return Names.safe("$s.mp3")
    }

    fun credit(book: BookInfo): String {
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

object Books {
    const val MAX_CREDIT = 4000
    const val MAX_REDIRECTS = 5

    fun match(url: String): BookMatch? = Gutenberg.match(url) ?: LibriVox.match(url) ?: Archive.match(url) ?: Commons.match(url) ?: PeerTube.match(url)

    fun lines(all: List<String>): String = all.filterIndexed { i, l -> l.isNotEmpty() || (i > 0 && all[i - 1].isNotEmpty()) }.joinToString("\n")

    fun cleanCredit(v: String?): String = (v ?: "").replace("\r\n", "\n").replace(Regex("[\\x00-\\x09\\x0b-\\x1f\\x7f]"), "").take(MAX_CREDIT).trimEnd()

    fun hostsFor(m: BookMatch): List<String> = when (m.site) {
        Gutenberg.SITE -> Gutenberg.HOSTS
        LibriVox.SITE -> LibriVox.HOSTS
        Archive.SITE -> Archive.HOSTS
        Commons.SITE -> Commons.HOSTS
        else -> listOf(Media.host(m.base)).filter { it.isNotEmpty() }
    }

    fun siteName(site: String): String = when (site) {
        Gutenberg.SITE -> "Project Gutenberg book"
        LibriVox.SITE -> "LibriVox audiobook"
        Archive.SITE -> "Internet Archive item"
        Commons.SITE -> "Wikimedia Commons file"
        Hls.SITE -> "Stream"
        else -> "PeerTube video"
    }

    fun clock(s: Int): String = if (s >= 3600) String.format(Locale.US, "%d:%02d:%02d", s / 3600, s / 60 % 60, s % 60) else String.format(Locale.US, "%d:%02d", s / 60, s % 60)

    fun kind(book: BookInfo): String = when (book.site) {
        Gutenberg.SITE -> "Project Gutenberg eBook #${book.id}"
        LibriVox.SITE -> "LibriVox audiobook" + (if (book.chapters.isNotEmpty()) ", ${book.chapters.size} chapters" else "") + if (book.totalSeconds > 0) ", ${clock(book.totalSeconds)}" else ""
        Archive.SITE -> "Internet Archive item ${book.ident}" + if (book.date.isNotEmpty()) ", ${book.date}" else ""
        Commons.SITE -> "Wikimedia Commons file"
        Hls.SITE -> "Stream, ${book.formats.size} version${if (book.formats.size == 1) "" else "s"}"
        else -> "PeerTube video" + if (book.totalSeconds > 0) ", ${clock(book.totalSeconds)}" else ""
    }

    fun summary(book: BookInfo): String = listOf(kind(book), if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "", book.language, book.rights).filter { it.isNotEmpty() }.joinToString(" · ").trimEnd('.') + "."

    fun note(book: BookInfo, f: BookFormat): String = if (f.files.size > 1) listOf(GitHub.sizeText(f.size), "each file resumes on its own").filter { it.isNotEmpty() }.joinToString(" · ") else if (book.site == LibriVox.SITE && f.key == "chapters") listOf(if (book.totalSeconds > 0) clock(book.totalSeconds) else "", "each chapter resumes on its own").filter { it.isNotEmpty() }.joinToString(" · ") else GitHub.sizeText(f.size)

    fun get(url: String, max: Int, hosts: List<String>, userAgent: String): GitHubAnswer {
        var current = url
        for (hop in 0..MAX_REDIRECTS) {
            val c = URL(current).openConnection() as HttpURLConnection
            try {
                c.instanceFollowRedirects = false
                c.connectTimeout = 30000
                c.readTimeout = 30000
                c.useCaches = false
                c.setRequestProperty("User-Agent", userAgent)
                val code = c.responseCode
                if (code in 300..399) {
                    val to = c.getHeaderField("Location") ?: return GitHubAnswer(code, null)
                    val next = try {
                        URI(current).resolve(to.trim().replace(" ", "%20")).toString()
                    } catch (e: Exception) {
                        return GitHubAnswer(-3, null)
                    }
                    val n = URI(next)
                    val scheme = (n.scheme ?: "").lowercase()
                    if (scheme != "https" && (scheme != "http" || current.lowercase().startsWith("https:"))) return GitHubAnswer(-3, null)
                    if ((n.host ?: "").lowercase() !in hosts) return GitHubAnswer(-3, null)
                    current = next
                    continue
                }
                if (code != 200) return GitHubAnswer(code, null)
                val out = ByteArrayOutputStream()
                c.inputStream.use { s ->
                    val buf = ByteArray(16384)
                    while (true) {
                        val n = s.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n)
                        if (out.size() > max) return GitHubAnswer(-2, null)
                    }
                }
                return GitHubAnswer(200, out.toString("UTF-8"))
            } finally {
                c.disconnect()
            }
        }
        return GitHubAnswer(-4, null)
    }

    private fun why(code: Int): String = when (code) {
        -1 -> "no answer"
        -2 -> "the answer was too big"
        -3 -> "it sent the request to another site"
        -4 -> "too many redirects"
        else -> "HTTP $code"
    }

    fun lookup(m: BookMatch, fetch: (String, Int) -> GitHubAnswer): ItemResult {
        fun step(url: String, max: Int): GitHubAnswer = try {
            fetch(url, max)
        } catch (e: Exception) {
            GitHubAnswer(-1, null)
        }
        val parsed = if (m.site == Archive.SITE) {
            val r = step(m.lookup, Archive.MAX_JSON_BYTES)
            if (r.code != 200) return ItemResult(DownloadQueue.FAILED, "the Internet Archive did not answer (${why(r.code)})")
            Archive.parseMetadata(r.body, m)
        } else if (m.site == Commons.SITE) {
            val r = step(m.lookup, Commons.MAX_JSON_BYTES)
            if (r.code != 200) return ItemResult(DownloadQueue.FAILED, "Wikimedia Commons did not answer (${why(r.code)})")
            Commons.parseApi(r.body).also { p -> p.book?.let { if (it.source.isEmpty()) it.source = m.page } }
        } else if (m.site == PeerTube.SITE) {
            val r = step(m.lookup, PeerTube.MAX_JSON_BYTES)
            if (r.code == 401 || r.code == 403) return ItemResult(DownloadQueue.FAILED, "this PeerTube video is private or needs a sign-in")
            (if (r.code == 200) PeerTube.parseVideo(r.body, m) else null) ?: return ItemResult(DownloadQueue.WAITING, "", noSite = true)
        } else if (m.site == Gutenberg.SITE) {
            val r = step(m.lookup, Gutenberg.MAX_RDF_BYTES)
            if (r.code != 200) return ItemResult(DownloadQueue.FAILED, if (r.code == 404) "Project Gutenberg has no book with that number" else "Project Gutenberg did not answer (${why(r.code)})")
            Gutenberg.parseRdf(r.body, m.lookup).also { p -> p.book?.source = m.page }
        } else {
            val page = step(m.lookup, LibriVox.MAX_PAGE_BYTES)
            if (page.code != 200) return ItemResult(DownloadQueue.FAILED, "LibriVox did not answer (${why(page.code)})")
            val id = LibriVox.idFromPage(page.body, m.base)
            if (id == 0) return ItemResult(DownloadQueue.FAILED, "this LibriVox page is not a book page")
            val r = step(LibriVox.api(m.base, id), LibriVox.MAX_JSON_BYTES)
            if (r.code != 200) return ItemResult(DownloadQueue.FAILED, "the LibriVox catalogue did not answer (${why(r.code)})")
            LibriVox.parseApi(r.body).also { p -> p.book?.let { if (it.source.isEmpty()) it.source = m.page } }
        }
        val book = parsed.book ?: return ItemResult(DownloadQueue.FAILED, parsed.error)
        if (book.formats.isEmpty()) return ItemResult(DownloadQueue.FAILED, if (book.site == Gutenberg.SITE || book.site == LibriVox.SITE) "no downloadable format was listed for this book" else "no downloadable file was listed")
        return ItemResult(DownloadQueue.BOOK, summary(book), name = Names.safe(listOfNotNull(book.authors.firstOrNull(), book.title).joinToString(" - ")), book = book)
    }

    fun entries(book: BookInfo, key: String, wantCredit: Boolean, itemUrl: String): Pair<BookFormat, List<BookEntry>>? {
        val f = book.formats.firstOrNull { it.key == key } ?: return null
        val credit = if (wantCredit) credit(book, itemUrl) else ""
        val list: List<Pair<String, String>> = when {
            book.site == LibriVox.SITE && f.key == "chapters" -> book.chapters.map { c -> c.url to LibriVox.chapterName(book, c) }
            book.site == Archive.SITE -> f.files.map { x -> x.url to Archive.fileName(book, f, x) }
            book.site == Gutenberg.SITE -> listOf(f.url to Gutenberg.bookName(book, f.ext))
            book.site == LibriVox.SITE -> listOf(f.url to LibriVox.zipName(book))
            book.site == Commons.SITE -> listOf(f.url to Commons.fileName(book, f))
            book.site == PeerTube.SITE -> listOf(f.url to PeerTube.fileName(book, f))
            book.site == Hls.SITE -> listOf(f.url to Hls.entryName(book, f))
            else -> emptyList()
        }
        return f to list.filter { it.first.isNotEmpty() && Links.notAllowed(it.first) == null }.mapIndexed { i, (url, name) -> BookEntry(url, Links.normalize(url).first?.host ?: "", name, if (i == 0) credit else "", book.site == Hls.SITE) }
    }

    fun credit(book: BookInfo, itemUrl: String): String = when (book.site) {
        Gutenberg.SITE -> Gutenberg.credit(book, book.source.ifEmpty { itemUrl })
        LibriVox.SITE -> LibriVox.credit(book)
        Archive.SITE -> Archive.credit(book)
        Commons.SITE -> Commons.credit(book)
        PeerTube.SITE -> PeerTube.credit(book)
        else -> ""
    }

    fun creditName(savedName: String): String = Names.safe(savedName.replace(Regex("\\.[A-Za-z0-9]{1,6}$"), "") + " - credit.txt")
}
