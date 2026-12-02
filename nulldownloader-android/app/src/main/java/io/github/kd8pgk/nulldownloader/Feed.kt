package io.github.kd8pgk.nulldownloader

import java.net.URI
import java.net.URL
import java.net.URLDecoder
import java.time.LocalDate
import java.time.OffsetDateTime
import java.time.ZoneOffset
import java.time.ZonedDateTime
import java.time.format.DateTimeFormatter

class Episode(val key: String, val title: String, val date: String, val url: String, val type: String, val size: Long, val duration: Int)

class FeedInfo(val url: String, val title: String, val episodes: List<Episode>, val total: Int)

object Feed {
    const val MAX_FEED_BYTES = 5L * 1024 * 1024
    const val MAX_EPISODES = 500
    private val FEED_TYPES = setOf("application/rss+xml", "application/atom+xml", "application/xml", "text/xml", "application/rdf+xml")
    private val LOOSE_TYPES = setOf("", "text/plain", "application/octet-stream", "text/html")
    private val ENTITIES = mapOf("amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'", "nbsp" to " ")
    private val EXT_OF_TYPE = mapOf(
        "audio/mpeg" to ".mp3", "audio/mp3" to ".mp3", "audio/x-m4a" to ".m4a", "audio/m4a" to ".m4a", "audio/mp4" to ".m4a",
        "audio/aac" to ".aac", "audio/ogg" to ".ogg", "audio/opus" to ".opus", "audio/flac" to ".flac", "audio/wav" to ".wav",
        "audio/x-wav" to ".wav", "video/mp4" to ".mp4", "video/x-m4v" to ".m4v", "video/webm" to ".webm", "video/quicktime" to ".mov",
        "application/pdf" to ".pdf",
    )
    private val MONTHS = listOf("jan", "feb", "mar", "apr", "may", "jun", "jul", "aug", "sep", "oct", "nov", "dec")
    private val ROOT_RE = Regex("^<(rss|feed|rdf:RDF)[\\s>]", RegexOption.IGNORE_CASE)
    private val CDATA_RE = Regex("<!\\[CDATA\\[(.*?)]]>", RegexOption.DOT_MATCHES_ALL)
    private val TAGS_RE = Regex("<[^>]*>")
    private val ENTITY_RE = Regex("&(#x[0-9a-f]+|#\\d+|[a-z]+);", RegexOption.IGNORE_CASE)
    private val ATTR_RE = Regex("([a-zA-Z_:][\\w:.-]*)\\s*=\\s*(\"([^\"]*)\"|'([^']*)')")
    private val ITEM_RE = Regex("<item[\\s>].*?</item\\s*>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL))
    private val ENTRY_RE = Regex("<entry[\\s>].*?</entry\\s*>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL))

    fun looksLikeFeed(type: String, head: String): Boolean {
        val t = type.substringBefore(';').trim().lowercase()
        val text = head.removePrefix("\ufeff").trimStart().take(2048)
        var start = text.replace(Regex("^<\\?xml[^>]*\\?>\\s*", RegexOption.IGNORE_CASE), "")
        start = start.replace(Regex("^(<!--.*?-->\\s*)+", RegexOption.DOT_MATCHES_ALL), "")
        if (!ROOT_RE.containsMatchIn(start)) return false
        return t in FEED_TYPES || t in LOOSE_TYPES
    }

    private fun entities(s: String): String = ENTITY_RE.replace(s) { m ->
        val e = m.groupValues[1]
        if (e.startsWith("#")) {
            val n = if (e.length > 1 && (e[1] == 'x' || e[1] == 'X')) e.substring(2).toIntOrNull(16) else e.substring(1).toIntOrNull()
            if (n != null && n in 1 until 0x110000 && n !in 0xd800..0xdfff) String(Character.toChars(n)) else ""
        } else ENTITIES[e.lowercase()] ?: m.value
    }

    fun decode(v: String?): String {
        val cdata = mutableListOf<String>()
        var s = CDATA_RE.replace(v ?: "") { m ->
            cdata += m.groupValues[1]
            "\u0000${cdata.size - 1}\u0000"
        }
        s = TAGS_RE.replace(s, " ")
        s = entities(s)
        s = Regex("\u0000(\\d+)\u0000").replace(s) { m -> TAGS_RE.replace(cdata[m.groupValues[1].toInt()], " ") }
        return s.replace(Regex("[\\x00-\\x1f\\x7f]"), " ").replace(Regex("\\s+"), " ").trim()
    }

    private fun attrs(text: String): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        for (m in ATTR_RE.findAll(text)) {
            val k = m.groupValues[1].lowercase()
            if (k !in out) out[k] = decode(m.groups[3]?.value ?: m.groups[4]?.value ?: "")
        }
        return out
    }

    private fun tag(block: String, name: String): String {
        val n = Regex.escape(name)
        val m = Regex("<$n(?:\\s[^>]*)?>(.*?)</$n\\s*>", setOf(RegexOption.IGNORE_CASE, RegexOption.DOT_MATCHES_ALL)).find(block)
        return if (m != null) decode(m.groupValues[1]) else ""
    }

    private fun selfClosing(block: String, name: String): List<Map<String, String>> =
        Regex("<${Regex.escape(name)}\\b([^>]*?)/?>", RegexOption.IGNORE_CASE).findAll(block).map { attrs(it.groupValues[1]) }.toList()

    fun parseDate(v: String?): String {
        val s = (v ?: "").trim()
        if (s.isEmpty()) return ""
        val d: LocalDate? = listOf<() -> LocalDate>(
            { ZonedDateTime.parse(s, DateTimeFormatter.RFC_1123_DATE_TIME).withZoneSameInstant(ZoneOffset.UTC).toLocalDate() },
            { OffsetDateTime.parse(s).withOffsetSameInstant(ZoneOffset.UTC).toLocalDate() },
            { ZonedDateTime.parse(s).withZoneSameInstant(ZoneOffset.UTC).toLocalDate() },
            { LocalDate.parse(s.take(10)) },
            {
                val m = Regex("(\\d{1,2})\\s+([A-Za-z]{3})[a-z]*\\s+(\\d{4})").find(s) ?: throw IllegalArgumentException()
                val mon = MONTHS.indexOf(m.groupValues[2].lowercase())
                if (mon < 0) throw IllegalArgumentException()
                LocalDate.of(m.groupValues[3].toInt(), mon + 1, m.groupValues[1].toInt())
            },
        ).firstNotNullOfOrNull {
            try {
                it()
            } catch (e: Exception) {
                null
            }
        }
        if (d == null || d.year < 1990 || d.year > 2200) return ""
        return d.toString()
    }

    fun parseDuration(v: String?): Int {
        val s = (v ?: "").trim()
        if (Regex("^\\d+$").matches(s)) return (s.toLongOrNull() ?: 0L).coerceAtMost(1_000_000L).toInt()
        val m = Regex("^(?:(\\d+):)?(\\d{1,2}):(\\d{1,2})$").find(s) ?: return 0
        val h = m.groups[1]?.value?.toIntOrNull() ?: 0
        return (h.coerceAtMost(10000) * 3600) + m.groupValues[2].toInt() * 60 + m.groupValues[3].toInt()
    }

    private fun count(v: String?): Long {
        val n = (v ?: "").trim().toLongOrNull() ?: return 0
        return if (n in 1..999_999_999_999_999L) n else 0
    }

    private fun webLink(raw: String?, base: String): String {
        if (raw.isNullOrBlank()) return ""
        val u = try {
            URL(URL(base), raw.trim()).toString()
        } catch (e: Exception) {
            return ""
        }
        return Links.normalize(u).first?.url ?: ""
    }

    fun parse(xml: String, feedUrl: String): FeedInfo {
        val start = xml.take(4096)
        val atom = Regex("<feed[\\s>]", RegexOption.IGNORE_CASE).containsMatchIn(start) && !Regex("<rss[\\s>]", RegexOption.IGNORE_CASE).containsMatchIn(start)
        val blocks = (if (atom) ENTRY_RE else ITEM_RE).findAll(xml).map { it.value }.toList()
        val first = Regex(if (atom) "<entry[\\s>]" else "<item[\\s>]", RegexOption.IGNORE_CASE).find(xml)?.range?.first ?: -1
        val head = if (first > 0) xml.substring(0, first) else xml
        val title = tag(head, "title").ifEmpty { "Feed" }.take(200)
        val episodes = mutableListOf<Episode>()
        val seen = HashSet<String>()
        var total = 0
        for (b in blocks) {
            var url = ""
            var type = ""
            var size = 0L
            if (atom) {
                val enc = selfClosing(b, "link").firstOrNull { (it["rel"] ?: "").lowercase() == "enclosure" }
                if (enc != null) {
                    url = webLink(enc["href"], feedUrl)
                    type = enc["type"] ?: ""
                    size = count(enc["length"])
                }
            } else {
                val enc = selfClosing(b, "enclosure").firstOrNull()
                if (enc != null) {
                    url = webLink(enc["url"], feedUrl)
                    type = enc["type"] ?: ""
                    size = count(enc["length"])
                }
                if (url.isEmpty()) {
                    val media = selfClosing(b, "media:content").firstOrNull { !it["url"].isNullOrEmpty() }
                    if (media != null) {
                        url = webLink(media["url"], feedUrl)
                        type = media["type"] ?: ""
                        size = count(media["filesize"])
                    }
                }
            }
            if (url.isEmpty()) continue
            total += 1
            val key = tag(b, if (atom) "id" else "guid").ifEmpty { url }.take(500)
            if (!seen.add(key)) continue
            if (episodes.size >= MAX_EPISODES) continue
            val date = parseDate(if (atom) tag(b, "published").ifEmpty { tag(b, "updated") } else tag(b, "pubDate").ifEmpty { tag(b, "dc:date") })
            episodes += Episode(
                key,
                tag(b, "title").ifEmpty { Names.fromUrl(url) }.ifEmpty { "Episode" }.take(200),
                date, url, type.lowercase().take(80), size, parseDuration(tag(b, "itunes:duration")),
            )
        }
        return FeedInfo(feedUrl, title, episodes.sortedByDescending { it.date }, total)
    }

    fun extFor(e: Episode): String {
        val path = try {
            URLDecoder.decode((URI(e.url).rawPath ?: "").replace("+", "%2B"), "UTF-8")
        } catch (x: Exception) {
            ""
        }
        val dot = path.lastIndexOf('.')
        val ext = if (dot >= 0 && dot > path.lastIndexOf('/')) path.substring(dot).lowercase() else ""
        if (Regex("^\\.[a-z0-9]{2,5}$").matches(ext)) return ext
        return EXT_OF_TYPE[e.type.substringBefore(';').trim()] ?: ""
    }

    fun episodeName(show: String, e: Episode): String {
        var stem = listOf(show.trim(), e.date, e.title.trim()).filter { it.isNotEmpty() }.joinToString(" - ").replace(Regex("[\\\\/:*?\"<>|]"), "_")
        val ext = extFor(e)
        if (stem.length > 140 - ext.length) stem = stem.take(140 - ext.length).trim()
        return Names.safe(stem + ext)
    }

    fun newEpisodes(episodes: List<Episode>, seenKeys: Collection<String>): List<Episode> {
        val seen = seenKeys.toHashSet()
        return episodes.filter { it.key !in seen }.sortedBy { it.date }
    }
}
