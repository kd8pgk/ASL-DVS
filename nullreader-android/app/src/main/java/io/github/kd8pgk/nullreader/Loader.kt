package io.github.kd8pgk.nullreader

class Book(
    val name: String,
    val kind: String,
    val encoding: String,
    val size: Long,
    val hash: String,
    val text: String,
    val blocks: List<Block>? = null,
    val title: String = "",
    val comic: Boolean = false,
)

class Opened(val book: Book?, val error: String)

object Loader {
    private val RICH_EXTS = setOf(".epub", ".fb2", ".odt", ".docx", ".rtf", ".mobi", ".azw3", ".azw", ".prc", ".cbz")
    private val FB2_HEAD = Regex("<FictionBook[\\s>]")
    private val XML_HEAD = Regex("^\\s*(\ufeff)?<\\?xml")
    const val MAX_RICH_BYTES = 64 * 1024 * 1024

    private val LABELS = mapOf("epub" to "EPUB", "fb2" to "FictionBook", "odt" to "OpenDocument", "docx" to "Word", "rtf" to "RTF", "mobi" to "Kindle", "cbz" to "Comic")

    private fun has(buf: ByteArray, text: String, within: Int): Boolean {
        val n = minOf(buf.size, within)
        return String(buf, 0, n, Charsets.ISO_8859_1).contains(text)
    }

    fun richKind(buf: ByteArray, name: String): String {
        val lower = name.lowercase()
        val ext = if (lower.endsWith(".fb2.zip")) ".fb2" else Prose.extensionOf(lower)
        if (ZipArchive.isZip(buf)) return Ebook.zipKind(buf, ext).ifEmpty { if (ext in RICH_EXTS) "unknown-zip" else "" }
        if (buf.size >= 5 && String(buf, 0, 5, Charsets.ISO_8859_1) == "{\\rtf") return "rtf"
        if (Mobi.isMobi(buf)) return "mobi"
        val head = String(buf, 0, minOf(buf.size, 1024), Charsets.ISO_8859_1)
        if (FB2_HEAD.containsMatchIn(head) || (ext == ".fb2" && XML_HEAD.containsMatchIn(head))) return "fb2"
        return ""
    }

    private fun readRich(buf: ByteArray, name: String): Opened? {
        val kind = try {
            richKind(buf, name)
        } catch (e: BookError) {
            return Opened(null, "this archive could not be read (${e.message ?: "damaged"})")
        }
        if (kind.isEmpty()) return null
        if (kind == "unknown-zip") return Opened(null, "this archive is not a book Null Reader knows")
        return try {
            val doc = when (kind) {
                "epub" -> Ebook.readEpub(buf)
                "fb2" -> Ebook.readFb2(buf)
                "odt" -> Ebook.readOdt(buf)
                "docx" -> Ebook.readDocx(buf)
                "cbz" -> Ebook.readCbz(buf)
                "rtf" -> Rtf.readRtf(buf)
                else -> Mobi.readMobi(buf)
            }
            if (doc.blocks.isEmpty()) {
                Opened(null, "no text was found in this book")
            } else {
                Opened(Book(Bookmarks.baseName(name), "rich", LABELS[kind] ?: kind, buf.size.toLong(), Bookmarks.hashOf(buf), doc.text, doc.blocks, doc.title, doc.comic), "")
            }
        } catch (e: BookError) {
            Opened(null, e.message ?: "the book could not be read")
        } catch (e: XmlError) {
            Opened(null, e.message ?: "the book could not be read")
        } catch (e: Exception) {
            Opened(null, "the book could not be read")
        }
    }

    fun fromBytes(buf: ByteArray, fileName: String): Opened {
        val name = Bookmarks.baseName(fileName)
        if (has(buf, "%PDF-", 1024)) return Opened(null, "PDF files are not supported in this version")
        if (buf.size > MAX_RICH_BYTES) return Opened(null, "a book larger than ${MAX_RICH_BYTES / 1024 / 1024} MB is not opened")
        val rich = readRich(buf, name)
        if (rich != null) return rich
        if (Prose.looksBinary(buf)) return Opened(null, "this is not a text file or a book Null Reader can read")
        if (buf.size > Prose.MAX_BYTES) return Opened(null, "a text file larger than ${Prose.MAX_BYTES / 1024 / 1024} MB is not opened")
        val d = Prose.decode(buf)
        val kind = Prose.kindOfName(name).let { if (it == "unknown") "prose" else it }
        return Opened(Book(name, kind, d.encoding, buf.size.toLong(), Bookmarks.hashOf(buf), Prose.normalize(d.text)), "")
    }

    fun layout(book: Book, written: Boolean): Formatted = when {
        book.kind == "rich" && (!written || book.comic) -> Formatted(book.blocks ?: emptyList(), 0)
        written || book.kind == "mono" -> Prose.formatPlain(book.text)
        book.kind == "markdown" -> Markdown.formatMarkdown(book.text)
        else -> Prose.formatProse(book.text)
    }

    fun indexAt(blocks: List<Block>, at: Long): Int {
        var lo = 0
        var hi = blocks.size - 1
        var best = 0
        while (lo <= hi) {
            val mid = (lo + hi) ushr 1
            if (blocks[mid].at <= at) {
                best = mid
                lo = mid + 1
            } else {
                hi = mid - 1
            }
        }
        return best
    }

    fun sizeText(n: Long): String = when {
        n < 1024 -> "$n B"
        n < 1024 * 1024 -> "${n / 1024} KB"
        else -> String.format(java.util.Locale.US, "%.1f MB", n / 1024.0 / 1024.0)
    }
}
