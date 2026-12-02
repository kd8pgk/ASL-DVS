package io.github.kd8pgk.nullreader

class Book(val name: String, val kind: String, val encoding: String, val size: Long, val hash: String, val text: String)

class Opened(val book: Book?, val error: String)

object Loader {
    private val RICH_EXTS = setOf(".epub", ".fb2", ".odt", ".docx", ".rtf", ".mobi", ".azw3", ".azw", ".prc", ".cbz")

    private fun has(buf: ByteArray, text: String, within: Int): Boolean {
        val n = minOf(buf.size, within)
        val s = String(buf, 0, n, Charsets.ISO_8859_1)
        return s.contains(text)
    }

    fun fromBytes(buf: ByteArray, fileName: String): Opened {
        val name = Bookmarks.baseName(fileName)
        if (has(buf, "%PDF-", 1024)) return Opened(null, "PDF files are not supported in this version")
        val isZip = buf.size > 4 && buf[0] == 0x50.toByte() && buf[1] == 0x4b.toByte()
        if (isZip || Prose.extensionOf(name) in RICH_EXTS || has(buf, "{\\rtf", 5)) {
            return Opened(null, "e-books are not supported in this version")
        }
        if (Prose.looksBinary(buf)) return Opened(null, "this is not a text file Null Reader can read")
        if (buf.size > Prose.MAX_BYTES) return Opened(null, "a text file larger than ${Prose.MAX_BYTES / 1024 / 1024} MB is not opened")
        val d = Prose.decode(buf)
        val kind = Prose.kindOfName(name).let { if (it == "unknown") "prose" else it }
        return Opened(Book(name, kind, d.encoding, buf.size.toLong(), Bookmarks.hashOf(buf), Prose.normalize(d.text)), "")
    }

    fun layout(book: Book, written: Boolean): Formatted = when {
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
