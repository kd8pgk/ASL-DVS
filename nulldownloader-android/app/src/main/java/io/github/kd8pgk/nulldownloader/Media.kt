package io.github.kd8pgk.nulldownloader

import java.net.URI
import java.net.URLDecoder

object Media {
    private const val KEEP = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_.!~*'()"

    fun component(s: String): String {
        val b = StringBuilder()
        for (byte in s.toByteArray(Charsets.UTF_8)) {
            val c = byte.toInt() and 0xff
            if (c < 128 && KEEP.indexOf(c.toChar()) >= 0) b.append(c.toChar()) else b.append('%').append("0123456789ABCDEF"[c shr 4]).append("0123456789ABCDEF"[c and 15])
        }
        return b.toString()
    }

    fun text(v: Any?, max: Int): String {
        val one = if (v is List<*>) v.filter { it is String || it is Double }.joinToString("; ") { MiniJson.text(it, 100000) } else MiniJson.text(v, 100000)
        return one.replace(Regex("<[^>]*>"), " ").replace(Regex("[\\x00-\\x1f\\x7f]"), " ").replace(Regex("\\s+"), " ").trim().take(max)
    }

    fun plain(v: Any?, max: Int): String = (if (v is String || v is Double) MiniJson.text(v, 100000) else "").replace(Regex("[\\x00-\\x1f\\x7f]"), " ").replace(Regex("\\s+"), " ").trim().take(max)

    fun whole(v: Any?): Long {
        val d = when (v) {
            is Double -> v
            is String -> v.trim().toDoubleOrNull() ?: 0.0
            else -> 0.0
        }
        return if (d > 0 && d == Math.floor(d) && d < 9.0e15) d.toLong() else 0L
    }

    fun yes(v: Any?): Boolean = v == true || (v is String && v.lowercase() == "true")

    fun ext(name: String, fallback: String = ""): String = Regex("\\.[A-Za-z0-9]{2,5}$").find(name)?.value?.lowercase() ?: fallback

    fun host(url: String): String = try {
        URI(url).host?.lowercase() ?: ""
    } catch (e: Exception) {
        ""
    }

    fun linkOn(v: Any?, ok: List<String>): String {
        val link = Links.normalize(plain(v, Links.MAX_URL)).first ?: return ""
        return if (host(link.url) in ok) link.url else ""
    }

    fun stem(book: BookInfo): String = listOfNotNull(book.authors.firstOrNull(), book.title).filter { it.isNotEmpty() }.joinToString(" - ").replace(Regex("[\\\\/:*?\"<>|]"), "_")

    fun natural(a: String, b: String): Int {
        var i = 0
        var j = 0
        while (i < a.length && j < b.length) {
            if (a[i].isDigit() && b[j].isDigit()) {
                var x = i
                while (x < a.length && a[x].isDigit()) x++
                var y = j
                while (y < b.length && b[y].isDigit()) y++
                val na = a.substring(i, x).trimStart('0')
                val nb = b.substring(j, y).trimStart('0')
                if (na.length != nb.length) return na.length - nb.length
                val c = na.compareTo(nb)
                if (c != 0) return c
                i = x
                j = y
            } else {
                val c = a[i].lowercaseChar().compareTo(b[j].lowercaseChar())
                if (c != 0) return c
                i++
                j++
            }
        }
        return (a.length - i) - (b.length - j)
    }
}

object Archive {
    const val SITE = "archive"
    const val MAX_JSON_BYTES = 8 * 1024 * 1024
    const val MAX_GROUPS = 24
    const val MAX_FILES = 500
    val HOSTS = listOf("archive.org", "www.archive.org")
    private val ID_RE = Regex("^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
    val SKIP_FORMATS = setOf(
        "metadata", "archive bittorrent", "item tile", "thumbnail", "spectrogram", "columbia peaks", "item cdx index", "item cdx meta-index",
        "warc cdx index", "djvu xml", "scandata", "abbyy gz", "abbyy xml", "hocr", "chocr", "ocr page index", "ocr search text", "page numbers json",
        "single page processed jp2 zip", "single page original jp2 tar", "single page processed jp2 tar", "single page library jp2 zip", "json", "activity json", "storj upload log",
    )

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
        if (parts.size < 2 || parts[0] != "details") return null
        val id = try {
            URLDecoder.decode(parts[1].replace("+", "%2B"), "UTF-8")
        } catch (e: Exception) {
            return null
        }
        if (!ID_RE.matches(id)) return null
        val base = "$scheme://${u.rawAuthority}"
        return BookMatch(SITE, "$base/metadata/$id", "$base/details/$id", base, id)
    }

    fun fileUrl(base: String, id: String, name: String): String = "$base/download/${Media.component(id)}/${name.split('/').joinToString("/") { Media.component(it) }}"

    private class Group(val format: String) {
        var original = false
        val files = mutableListOf<Pair<String, BookFile>>()
    }

    fun parseMetadata(body: String?, m: BookMatch): BookParse {
        val data = MiniJson.map(MiniJson.parse(body)) ?: return BookParse(null, if (MiniJson.parse(body) == null) "the Internet Archive did not answer with an item record" else "the Internet Archive has no item with that name")
        val md = MiniJson.map(data["metadata"]) ?: return BookParse(null, "the Internet Archive has no item with that name")
        if (Media.yes(data["is_dark"])) return BookParse(null, "this Internet Archive item is not available")
        if (Media.yes(md["access-restricted-item"]) || Media.yes(data["access-restricted-item"])) return BookParse(null, "this is a lending library item: the Internet Archive lends it only in its own reader, so Null Downloader leaves it alone")
        if (Media.text(md["mediatype"], 40).lowercase() == "collection") return BookParse(null, "this is an Internet Archive collection: open one of its items and add that link")
        val id = Media.text(md["identifier"], 100).ifEmpty { m.id }
        val groups = LinkedHashMap<String, Group>()
        for (raw in MiniJson.list(data["files"]) ?: emptyList()) {
            val f = MiniJson.map(raw) ?: continue
            val name = Media.text(f["name"], 400)
            val format = Media.text(f["format"], 80)
            if (name.isEmpty() || name.contains("..") || name.startsWith("/") || Media.yes(f["private"]) || f["source"] == "metadata") continue
            if (format.isEmpty() || format.lowercase() in SKIP_FORMATS || Regex("_(meta|files)\\.xml$|\\.torrent$|^__ia_thumb\\.", RegexOption.IGNORE_CASE).containsMatchIn(name)) continue
            val link = Links.normalize(fileUrl(m.base, id, name)).first ?: continue
            val g = groups.getOrPut(format) { Group(format) }
            if (f["source"] == "original") g.original = true
            if (g.files.size < MAX_FILES) g.files += name to BookFile(link.url, name.substringAfterLast('/'), Media.whole(Media.text(f["size"], 20)), Math.round(Media.text(f["length"], 20).toDoubleOrNull() ?: 0.0).toInt())
        }
        val formats = groups.values.mapIndexed { i, g ->
            val files = g.files.sortedWith { a, b -> Media.natural(a.first, b.first) }.map { it.second }
            val label = "${g.format}${if (g.original) " (original)" else ""}${if (files.size > 1) ", ${files.size} files" else ""}"
            BookFormat("f${i + 1}", label.take(80), Media.ext(files[0].name), if (files.size == 1) files[0].url else "", files.sumOf { it.size }, files)
        }.sortedBy { if (it.size > 0) it.size else Long.MAX_VALUE }
        val licence = Media.text(md["licenseurl"], 300)
        return BookParse(
            BookInfo(
                SITE, 0, Media.text(md["title"], 300).ifEmpty { id },
                ((md["creator"] as? List<*>) ?: listOf(md["creator"])).map { Media.text(it, 120) }.filter { it.isNotEmpty() }.take(10),
                ((md["language"] as? List<*>) ?: listOf(md["language"])).map { Media.text(it, 20) }.filter { it.isNotEmpty() }.take(3).joinToString(", "),
                Media.text(md["rights"], 300).ifEmpty { if (licence.isNotEmpty()) "Licence: $licence" else "See the item page for its rights." },
                formats.take(MAX_GROUPS), emptyList(), 0, m.page,
                ident = id, date = Media.text(md["date"], 40), licence = licence,
            ),
        )
    }

    fun fileName(book: BookInfo, f: BookFormat, file: BookFile): String {
        if (f.files.size == 1) {
            var s = Media.stem(book)
            if (s.length > 136 - f.ext.length) s = s.take(136 - f.ext.length).trim()
            return Names.safe("$s${Media.ext(file.name)}")
        }
        var s = "${Media.stem(book)} - ${file.name.replace(Regex("[\\\\/:*?\"<>|]"), "_")}"
        if (s.length > 140) s = "${s.take(120).trim()} - ${file.name.takeLast(18)}"
        return Names.safe(s)
    }

    fun credit(book: BookInfo): String = Books.lines(
        listOf(
            book.title,
            if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "",
            "",
            "Internet Archive item ${book.ident}",
            "Source: ${book.source}",
            if (book.date.isNotEmpty()) "Date: ${book.date}" else "",
            if (book.language.isNotEmpty()) "Language: ${book.language}" else "",
            if (book.licence.isNotEmpty()) "Licence: ${book.licence}" else "",
            "Rights: ${book.rights}",
            "",
            "This file is from the Internet Archive (archive.org). Check the item's licence or",
            "rights above before you share it or use it elsewhere.",
            "",
        ),
    )
}

object Commons {
    const val SITE = "commons"
    const val MAX_JSON_BYTES = 1024 * 1024
    const val SCALED_WIDTH = 1280
    val HOSTS = listOf("commons.wikimedia.org", "commons.m.wikimedia.org")
    val FILE_HOSTS = listOf("upload.wikimedia.org")
    private val LICENCE_HOSTS = listOf("creativecommons.org", "www.gnu.org", "opensource.org", "en.wikipedia.org", "commons.wikimedia.org")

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
        val path = u.rawPath ?: ""
        var title = try {
            if (path.startsWith("/wiki/")) URLDecoder.decode(path.substring(6).replace("+", "%2B"), "UTF-8")
            else if (path == "/w/index.php") (u.rawQuery ?: "").split('&').firstOrNull { it.startsWith("title=") }?.let { URLDecoder.decode(it.substring(6), "UTF-8") } ?: ""
            else ""
        } catch (e: Exception) {
            return null
        }
        title = title.replace('_', ' ').trim()
        val m = Regex("^(?:file|image):\\s*(.+)$", RegexOption.IGNORE_CASE).find(title) ?: return null
        val name = m.groupValues[1]
        if (name.length > 240 || Regex("[#<>\\[\\]{}|\\x00-\\x1f]").containsMatchIn(name)) return null
        val authority = if (host == "commons.m.wikimedia.org") "commons.wikimedia.org${if (u.port >= 0) ":${u.port}" else ""}" else u.rawAuthority
        val base = "$scheme://$authority"
        val lookup = "$base/w/api.php?action=query&format=json&formatversion=2&prop=imageinfo&iiprop=url%7Csize%7Cmime%7Cextmetadata&iiurlwidth=$SCALED_WIDTH&titles=${Media.component("File:$name")}"
        return BookMatch(SITE, lookup, "$base/wiki/${Media.component("File:$name".replace(' ', '_'))}", base, name)
    }

    private fun meta(ext: Map<String, Any?>, key: String, max: Int): String {
        val v = MiniJson.map(ext[key])?.get("value")
        val s = if (v is String || v is Double) MiniJson.text(v, 100000) else ""
        return Feed.decode(s.replace(Regex("&nbsp;|&#160;", RegexOption.IGNORE_CASE), " ")).take(max)
    }

    private fun num(v: Any?): Long = if (v is Double && v > 0 && v == Math.floor(v) && v < 9.0e15) v.toLong() else 0L

    fun parseApi(body: String?, ok: List<String> = FILE_HOSTS): BookParse {
        val root = MiniJson.map(MiniJson.parse(body)) ?: return BookParse(null, "Wikimedia Commons did not answer with a file record")
        val p = MiniJson.map(MiniJson.list(MiniJson.map(root["query"])?.get("pages"))?.firstOrNull())
        if (p == null || p["missing"] != null && p["missing"] != false || p["invalid"] != null && p["invalid"] != false) return BookParse(null, "Wikimedia Commons has no file with that name")
        val info = MiniJson.map(MiniJson.list(p["imageinfo"])?.firstOrNull()) ?: return BookParse(null, "Wikimedia Commons has no file with that name")
        val ext = MiniJson.map(info["extmetadata"]) ?: emptyMap()
        val name = MiniJson.text(p["title"], 1000).replace(Regex("^File:", RegexOption.IGNORE_CASE), "").take(240).ifEmpty { "file" }
        val dot = Media.ext(name)
        val formats = mutableListOf<BookFormat>()
        val width = num(info["width"])
        val height = num(info["height"])
        val mime = MiniJson.text(info["mime"], 60)
        val original = Media.linkOn(info["url"], ok)
        val thumb = Media.linkOn(info["thumburl"], ok)
        val tw = num(info["thumbwidth"])
        if (thumb.isNotEmpty() && tw > 0 && width > 0 && tw < width && mime.startsWith("image/")) {
            val tdot = Media.ext(try { URI(thumb).path ?: "" } catch (e: Exception) { "" }, dot)
            formats += BookFormat("scaled", "Smaller copy, $tw × ${num(info["thumbheight"]).takeIf { it > 0 } ?: "?"}", tdot, thumb, 0)
        }
        if (original.isNotEmpty()) formats += BookFormat("original", "Original file${if (width > 0 && height > 0) ", $width × $height" else ""}${if (mime.isNotEmpty()) ", $mime" else ""}".take(80), dot, original, num(info["size"]))
        val artist = meta(ext, "Artist", 200)
        val licence = meta(ext, "LicenseShortName", 120).ifEmpty { meta(ext, "UsageTerms", 200) }
        return BookParse(
            BookInfo(
                SITE, 0, meta(ext, "ObjectName", 300).ifEmpty { name.replace(Regex("\\.[A-Za-z0-9]{2,5}$"), "") },
                if (artist.isNotEmpty()) listOf(artist) else emptyList(), "",
                if (licence.isNotEmpty()) "Licence: $licence" else "See the file page for its licence.",
                formats, emptyList(), 0, Media.linkOn(info["descriptionurl"], listOf("commons.wikimedia.org")),
                licence = licence, licenceUrl = Media.linkOn(meta(ext, "LicenseUrl", 400), LICENCE_HOSTS),
                creditLine = meta(ext, "Credit", 300), attribution = meta(ext, "AttributionRequired", 10).lowercase() == "true", fileName = name,
            ),
        )
    }

    fun fileName(book: BookInfo, f: BookFormat): String {
        val base = book.fileName.replace(Regex("\\.[A-Za-z0-9]{2,5}$"), "").replace(Regex("[\\\\/:*?\"<>|]"), "_").take(120)
        return Names.safe("$base${if (f.key == "scaled") " (smaller)" else ""}${f.ext}")
    }

    fun credit(book: BookInfo): String = Books.lines(
        listOf(
            book.title,
            if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "",
            "",
            "Wikimedia Commons file: ${book.fileName}",
            if (book.source.isNotEmpty()) "Source: ${book.source}" else "",
            if (book.licence.isNotEmpty()) "Licence: ${book.licence}${if (book.licenceUrl.isNotEmpty()) " (${book.licenceUrl})" else ""}" else "",
            if (book.creditLine.isNotEmpty()) "Credit: ${book.creditLine}" else "",
            "",
            "Files on Wikimedia Commons are free to use under the licence above.",
            if (book.attribution) "This licence asks you to credit the author and name the licence when you share the file." else "Check the licence for what it asks when you share the file.",
            "",
        ),
    )
}

object PeerTube {
    const val SITE = "peertube"
    const val MAX_JSON_BYTES = 2 * 1024 * 1024
    const val MAX_FILES = 20
    private val SHORT_RE = Regex("^[1-9A-HJ-NP-Za-km-z]{16,24}$")
    private val UUID_RE = Regex("^[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}$", RegexOption.IGNORE_CASE)

    fun match(url: String): BookMatch? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        val scheme = (u.scheme ?: "").lowercase()
        if (scheme != "http" && scheme != "https") return null
        if (u.rawQuery != null || u.host.isNullOrEmpty()) return null
        val parts = (u.rawPath ?: "").split('/').filter { it.isNotEmpty() }
        val id = when {
            parts.size == 2 && parts[0] == "w" && (SHORT_RE.matches(parts[1]) || UUID_RE.matches(parts[1])) -> parts[1]
            parts.size == 3 && parts[0] == "videos" && parts[1] == "watch" && (UUID_RE.matches(parts[2]) || SHORT_RE.matches(parts[2])) -> parts[2]
            else -> return null
        }
        val base = "$scheme://${u.rawAuthority}"
        return BookMatch(SITE, "$base/api/v1/videos/$id", "$base/w/$id", base, id)
    }

    fun looksLikeVideo(data: Map<String, Any?>?): Boolean {
        if (data == null) return false
        val uuid = data["uuid"] as? String ?: return false
        return UUID_RE.matches(uuid) && data["name"] is String && (data["files"] is List<*> || data["streamingPlaylists"] is List<*>)
    }

    private fun fileLink(v: Any?, base: String): String {
        val link = Links.normalize(Media.plain(v, 4096)).first ?: return ""
        if (!link.secure && !base.startsWith("http:")) return ""
        return link.url
    }

    fun parseVideo(body: String?, m: BookMatch): BookParse? {
        val data = MiniJson.map(MiniJson.parse(body))
        if (!looksLikeVideo(data)) return null
        data!!
        if (data["isLive"] == true) return BookParse(null, "this PeerTube video is a live stream, which is not downloaded")
        if (data["downloadEnabled"] == false) return BookParse(null, "the owner of this PeerTube video turned downloads off, so Null Downloader leaves it alone")
        val found = LinkedHashMap<Long, BookFormat>()
        fun add(list: Any?, hls: Boolean) {
            for (raw in MiniJson.list(list) ?: emptyList()) {
                val f = MiniJson.map(raw) ?: continue
                val dl = f["fileDownloadUrl"]
                val url = fileLink(if (dl is String && dl.isNotEmpty()) dl else f["fileUrl"], m.base)
                if (url.isEmpty()) continue
                val res = MiniJson.map(f["resolution"]) ?: emptyMap()
                val r = res["id"]
                val rid = if (r is Double && r >= 0 && r == Math.floor(r) && r < 1e9) r.toLong() else -1L
                if (rid < 0 || found.containsKey(rid)) continue
                val ext = Media.ext(try { URI(url).path ?: "" } catch (e: Exception) { "" }, ".mp4")
                val size = Media.whole(f["size"].takeIf { it is Double })
                val label = Media.plain(res["label"], 30).ifEmpty { if (rid == 0L) "Audio only" else "${rid}p" }
                found[rid] = BookFormat("r$rid", "$label (${ext.drop(1).uppercase()}${if (hls) ", from the stream" else ""})", ext, url, size)
            }
        }
        add(data["files"], false)
        for (pl in MiniJson.list(data["streamingPlaylists"]) ?: emptyList()) MiniJson.map(pl)?.let { add(it["files"], true) }
        val formats = found.values.sortedBy { if (it.size > 0) it.size else Long.MAX_VALUE }.take(MAX_FILES)
        val account = MiniJson.map(data["account"]) ?: emptyMap()
        val channel = MiniJson.map(data["channel"]) ?: emptyMap()
        val who = Media.plain(channel["displayName"], 120).ifEmpty { Media.plain(account["displayName"], 120) }.ifEmpty { Media.plain(account["name"], 120) }
        val licence = Media.plain(MiniJson.map(data["licence"])?.get("label"), 120)
        val language = Media.plain(MiniJson.map(data["language"])?.get("label"), 40)
        val shortId = Media.plain(data["shortUUID"], 30)
        val d = data["duration"]
        val seconds = if (d is Double && d > 0 && d == Math.floor(d) && d < 1e9) d.toInt() else 0
        return BookParse(
            BookInfo(
                SITE, 0, Media.plain(data["name"], 300).ifEmpty { "Video" }, if (who.isNotEmpty()) listOf(who) else emptyList(), language,
                if (licence.isNotEmpty()) "Licence: $licence" else "No licence is given; check with the owner before sharing it.",
                formats, emptyList(), seconds, "${m.base}/w/${if (SHORT_RE.matches(shortId)) shortId else data["uuid"]}",
                licence = licence,
            ),
        )
    }

    fun fileName(book: BookInfo, f: BookFormat): String {
        val res = f.label.replace(Regex("\\s*\\(.*$"), "")
        var s = Media.stem(book)
        if (s.length > 120) s = s.take(120).trim()
        return Names.safe("$s ($res)${f.ext}")
    }

    fun credit(book: BookInfo): String = Books.lines(
        listOf(
            book.title,
            if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "",
            "",
            "PeerTube video",
            "Source: ${book.source}",
            if (book.language.isNotEmpty()) "Language: ${book.language}" else "",
            "Rights: ${book.rights}",
            "",
            "Downloaded from a PeerTube server where the owner allows downloads. Check the",
            "licence above before you share it.",
            "",
        ),
    )
}
