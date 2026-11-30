package io.github.kd8pgk.nullbrowser

import java.net.URI

class Bookmark(val id: Int, val url: String, val title: String)

object Bookmarks {
    const val MAX_BOOKMARKS = 500
    const val MAX_FILE_BYTES = 8 * 1024 * 1024
    const val MAX_TITLE = 200

    private val ANCHOR = Regex("<a\\b([^>]*)>([\\s\\S]*?)</a>", RegexOption.IGNORE_CASE)
    private val HREF = Regex("\\bhref\\s*=\\s*(?:\"([^\"]*)\"|'([^']*)'|([^\\s>]+))", RegexOption.IGNORE_CASE)
    private val TAGS = Regex("<[^>]*>")
    private val SPACES = Regex("\\s+")

    private fun hrefOf(attrs: String): String {
        val m = HREF.find(attrs) ?: return ""
        val raw = m.groupValues[1].ifEmpty { m.groupValues[2].ifEmpty { m.groupValues[3] } }
        return HtmlScan.decode(raw).trim()
    }

    private fun isPage(url: String): Boolean = try {
        val s = URI(url.replace(" ", "%20")).scheme
        s != null && (s.equals("http", true) || s.equals("https", true))
    } catch (_: Exception) {
        false
    }

    fun parse(html: String?): List<Pair<String, String>> {
        val text = (html ?: "").let { if (it.length > MAX_FILE_BYTES) it.substring(0, MAX_FILE_BYTES) else it }
        val out = ArrayList<Pair<String, String>>()
        val seen = HashSet<String>()
        for (m in ANCHOR.findAll(text)) {
            if (out.size >= MAX_BOOKMARKS) break
            val url = hrefOf(m.groupValues[1])
            if (url.isEmpty() || url.length > 4096 || !isPage(url) || !seen.add(url)) continue
            val title = SPACES.replace(HtmlScan.decode(TAGS.replace(m.groupValues[2], "")), " ").trim().ifEmpty { url }.take(MAX_TITLE)
            out.add(Pair(url, title))
        }
        return out
    }
}

class BookmarkList {
    private val items = ArrayList<Bookmark>()
    private var seq = 0

    @Synchronized
    fun import(found: List<Pair<String, String>>): Pair<Int, Boolean> {
        val have = items.map { it.url }.toHashSet()
        var added = 0
        var full = false
        for ((url, title) in found) {
            if (have.contains(url)) continue
            if (items.size >= Bookmarks.MAX_BOOKMARKS) {
                full = true
                continue
            }
            have.add(url)
            seq += 1
            items.add(Bookmark(seq, url, title))
            added += 1
        }
        return Pair(added, full)
    }

    @Synchronized
    fun remove(id: Int): Boolean = items.removeAll { it.id == id }

    @Synchronized
    fun all(): List<Bookmark> = ArrayList(items)

    @Synchronized
    fun size(): Int = items.size
}
