package io.github.kd8pgk.nulldownloader

import java.net.URI
import java.net.URLDecoder
import java.util.Locale

class HlsSegment(val url: String, val seconds: Double)

class HlsVariant(val url: String, val bandwidth: Long, val width: Int, val height: Int, val codecs: String, val audio: String)

class HlsAudio(val group: String, val name: String, val language: String, val url: String)

class HlsList(
    val kind: String,
    val variants: List<HlsVariant> = emptyList(),
    val audio: List<HlsAudio> = emptyList(),
    val keys: List<Map<String, String>> = emptyList(),
    val segments: List<HlsSegment> = emptyList(),
    val map: String = "",
    val ended: Boolean = false,
    val byterange: Boolean = false,
    val bad: Int = 0,
    val seconds: Int = 0,
)

class HlsOutput(val ext: String, val type: String)

object Hls {
    const val SITE = "hls"
    const val MAX_PLAYLIST_BYTES = 2 * 1024 * 1024
    const val MAX_SEGMENTS = 20000
    const val MAX_VARIANTS = 24
    private val GENERIC = setOf("index", "master", "playlist", "prog_index", "stream", "manifest", "main", "video", "audio", "chunklist", "media", "mono", "hls")
    private val ATTR = Regex("([A-Z0-9-]+)=(\"[^\"]*\"|[^,]*)")

    fun looksLikePlaylist(head: String?): Boolean = Regex("^\uFEFF?\\s*#EXTM3U").containsMatchIn(head ?: "")

    fun attrs(s: String): Map<String, String> {
        val out = HashMap<String, String>()
        for (m in ATTR.findAll(s)) out[m.groupValues[1]] = m.groupValues[2].removePrefix("\"").removeSuffix("\"")
        return out
    }

    fun resolve(uri: String, base: String): String {
        val abs = try {
            URI(base.replace(" ", "%20")).resolve(uri.trim().replace(" ", "%20")).toString()
        } catch (e: Exception) {
            return ""
        }
        val (link, _) = Links.normalize(abs)
        if (link == null) return ""
        if (!link.secure && base.lowercase().startsWith("https:")) return ""
        return link.url
    }

    fun parse(text: String?, base: String): HlsList {
        val lines = (text ?: "").removePrefix("\uFEFF").split(Regex("\r?\n")).map { it.trim() }
        if (lines.isEmpty() || !lines[0].startsWith("#EXTM3U")) return HlsList("none")
        val master = lines.any { it.startsWith("#EXT-X-STREAM-INF") }
        val media = lines.any { it.startsWith("#EXT-X-TARGETDURATION") }
        if (!master && !media) return HlsList("none")
        val keys = mutableListOf<Map<String, String>>()
        if (master) {
            val variants = mutableListOf<HlsVariant>()
            val audio = mutableListOf<HlsAudio>()
            var i = 0
            while (i < lines.size) {
                val l = lines[i]
                if (l.startsWith("#EXT-X-SESSION-KEY:")) {
                    keys += attrs(l.substring(19))
                } else if (l.startsWith("#EXT-X-MEDIA:")) {
                    val a = attrs(l.substring(13))
                    val uri = a["URI"].orEmpty()
                    if (a["TYPE"] == "AUDIO" && uri.isNotEmpty()) {
                        val url = resolve(uri, base)
                        if (url.isNotEmpty()) audio += HlsAudio(a["GROUP-ID"].orEmpty(), (a["NAME"]?.takeIf { it.isNotEmpty() } ?: a["LANGUAGE"]?.takeIf { it.isNotEmpty() } ?: "Sound").take(60), a["LANGUAGE"].orEmpty().take(20), url)
                    }
                } else if (l.startsWith("#EXT-X-STREAM-INF:")) {
                    val a = attrs(l.substring(18))
                    var j = i + 1
                    while (j < lines.size && (lines[j].isEmpty() || lines[j].startsWith("#"))) j++
                    if (j >= lines.size) break
                    val url = resolve(lines[j], base)
                    i = j
                    if (url.isNotEmpty()) {
                        val res = Regex("^(\\d{1,5})x(\\d{1,5})$").find(a["RESOLUTION"].orEmpty())
                        val bw = (a["AVERAGE-BANDWIDTH"]?.takeIf { it.isNotEmpty() } ?: a["BANDWIDTH"].orEmpty()).toLongOrNull() ?: 0L
                        variants += HlsVariant(url, bw, res?.groupValues?.get(1)?.toInt() ?: 0, res?.groupValues?.get(2)?.toInt() ?: 0, a["CODECS"].orEmpty().take(80), a["AUDIO"].orEmpty())
                    }
                }
                i++
            }
            return HlsList("master", variants = variants, audio = audio, keys = keys)
        }
        val segments = mutableListOf<HlsSegment>()
        var map = ""
        var ended = false
        var byterange = false
        var pending = 0.0
        var total = 0.0
        var bad = 0
        for (l in lines) {
            when {
                l.startsWith("#EXT-X-KEY:") -> keys += attrs(l.substring(11))
                l.startsWith("#EXT-X-MAP:") -> {
                    val a = attrs(l.substring(11))
                    if (!a["BYTERANGE"].isNullOrEmpty()) byterange = true
                    val uri = a["URI"].orEmpty()
                    if (uri.isNotEmpty() && map.isEmpty()) map = resolve(uri, base).ifEmpty { "-" }
                }
                l.startsWith("#EXT-X-BYTERANGE") -> byterange = true
                l.startsWith("#EXT-X-ENDLIST") -> ended = true
                l.startsWith("#EXTINF:") -> pending = maxOf(0.0, Regex("^[0-9.]+").find(l.substring(8))?.value?.toDoubleOrNull() ?: 0.0)
                l.isNotEmpty() && !l.startsWith("#") -> {
                    val url = resolve(l, base)
                    if (url.isNotEmpty()) segments += HlsSegment(url, pending) else bad++
                    total += pending
                    pending = 0.0
                }
            }
        }
        return HlsList("media", keys = keys, segments = segments, map = map, ended = ended, byterange = byterange, bad = bad, seconds = Math.round(total).toInt())
    }

    fun encryption(keys: List<Map<String, String>>): String {
        val k = keys.firstOrNull { val m = it["METHOD"].orEmpty(); m.isNotEmpty() && m.uppercase() != "NONE" } ?: return ""
        return k["METHOD"].orEmpty().uppercase().take(20)
    }

    fun refusal(pl: HlsList): String {
        val enc = encryption(pl.keys)
        if (enc.isNotEmpty()) return "this stream is encrypted ($enc): Null Downloader downloads only open streams and never removes DRM"
        if (pl.kind == "master") return if (pl.variants.isNotEmpty()) "" else "the stream lists no versions it can download"
        if (!pl.ended) return "this is a live stream, which is not downloaded"
        if (pl.byterange) return "this stream keeps its parts as ranges of one file, which Null Downloader does not read yet"
        if (pl.map == "-" || pl.bad > 0) return "some parts of this stream are on plain http or are not web links, so it is not downloaded"
        if (pl.segments.isEmpty()) return "the stream lists no parts"
        if (pl.segments.size > MAX_SEGMENTS) return "the stream has more than $MAX_SEGMENTS parts"
        return ""
    }

    fun rate(bits: Long): String = when {
        bits <= 0 -> ""
        bits >= 1_000_000 -> String.format(Locale.US, "%.1f Mb/s", bits / 1e6)
        else -> "${maxOf(1L, Math.round(bits / 1e3))} kb/s"
    }

    fun streamName(url: String): String {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return "stream"
        }
        var parts = (u.rawPath ?: "").split('/').filter { it.isNotEmpty() }.map { p ->
            try {
                URLDecoder.decode(p.replace("+", "%2B"), "UTF-8")
            } catch (e: Exception) {
                p
            }
        }
        if (parts.isEmpty()) parts = listOf(u.host ?: "stream")
        val strip = Regex("\\.m3u8?$", RegexOption.IGNORE_CASE)
        var stem = parts.last().replace(strip, "")
        if (stem.lowercase() in GENERIC && parts.size > 1) stem = parts[parts.size - 2].replace(strip, "")
        return Names.safe(stem.take(120).ifEmpty { "stream" })
    }

    fun masterBook(pl: HlsList, url: String, name: String): BookInfo {
        val groups = pl.audio.map { it.group }.toSet()
        val variants = pl.variants.sortedWith(compareBy<HlsVariant> { it.bandwidth }.thenBy { it.height })
        val seen = HashSet<String>()
        val formats = mutableListOf<BookFormat>()
        for (v in variants) {
            if (!seen.add(v.url)) continue
            val silent = v.audio.isNotEmpty() && v.audio in groups
            val what = if (v.height > 0) "${v.height}p" else if (Regex("^(mp4a|ac-3|ec-3)").containsMatchIn(v.codecs)) "Sound only" else "Version"
            val label = what + (if (v.bandwidth > 0) ", ${rate(v.bandwidth)}" else "") + if (silent) " (picture only; the sound is separate)" else ""
            formats += BookFormat("v${formats.size + 1}", label.take(80), "", v.url, 0)
            if (formats.size >= MAX_VARIANTS) break
        }
        val heard = LinkedHashSet<String>()
        for (a in pl.audio) {
            if (a.url in heard || formats.size >= MAX_VARIANTS + 8) continue
            heard += a.url
            val label = "Sound: ${a.name}" + if (a.language.isNotEmpty() && a.language != a.name) " (${a.language})" else ""
            formats += BookFormat("a${heard.size}", label.take(80), "", a.url, 0)
        }
        return BookInfo(SITE, 0, name, emptyList(), "", "", formats, emptyList(), source = url)
    }

    fun entryName(book: BookInfo, f: BookFormat): String {
        val what = f.label.replace(Regex("\\s*\\(.*$"), "").replace(Regex(",.*$"), "").replace(Regex("^Sound: "), "sound ")
        return Names.safe("${book.title} ($what)".take(140))
    }

    fun outputOf(pl: HlsList): HlsOutput {
        if (pl.map.isNotEmpty()) return HlsOutput(".mp4", "video/mp4")
        val aac = pl.segments.isNotEmpty() && pl.segments.all { s ->
            try {
                (URI(s.url).rawPath ?: "").lowercase().endsWith(".aac")
            } catch (e: Exception) {
                false
            }
        }
        return if (aac) HlsOutput(".aac", "audio/aac") else HlsOutput(".ts", "video/mp2t")
    }

    fun parts(pl: HlsList): List<String> = (if (pl.map.isNotEmpty()) listOf(pl.map) else emptyList()) + pl.segments.map { it.url }
}
