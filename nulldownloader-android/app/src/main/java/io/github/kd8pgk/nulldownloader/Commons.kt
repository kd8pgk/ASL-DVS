package io.github.kd8pgk.nulldownloader

import java.net.URI
import java.net.URLDecoder
import java.net.URLEncoder

object Commons {
    const val API_HOST = "commons.wikimedia.org"
    const val FILE_HOST = "upload.wikimedia.org"
    const val MAX_JSON_BYTES = 512L * 1024
    const val USER_AGENT = "NullDownloaderMobile (https://github.com/kd8pgk/ASL-DVS)"
    private val FILE_PAGE = Regex("^/wiki/File:([^/]+)$", RegexOption.IGNORE_CASE)
    private val EXT = Regex("\\.([A-Za-z0-9]{1,6})$")
    private val UNSAFE = Regex("[\\x00-\\x1f\\x7f]")

    fun api(title: String): String {
        val q = listOf(
            "action" to "query",
            "titles" to title,
            "prop" to "imageinfo",
            "iiprop" to "url|size|mime|extmetadata",
            "iiextmetadatafilter" to "LicenseShortName|LicenseUrl|Artist|ObjectName",
            "format" to "json",
            "formatversion" to "2",
        ).joinToString("&") { (k, v) -> "$k=${URLEncoder.encode(v, "UTF-8")}" }
        return "https://$API_HOST/w/api.php?$q"
    }

    fun match(url: String): BookLink? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        if ((u.scheme ?: "").lowercase() != "https" || (u.host ?: "").lowercase() != API_HOST) return null
        val raw = FILE_PAGE.find(u.rawPath ?: "")?.groupValues?.get(1) ?: return null
        val name = try {
            "File:" + URLDecoder.decode(raw.replace("+", "%2B"), "UTF-8")
        } catch (e: Exception) {
            return null
        }
        if (name.length > 260 || UNSAFE.containsMatchIn(name)) return null
        return BookLink("commons", api(name), "https://$API_HOST/wiki/File:$raw", "")
    }

    fun isWikimedia(url: String): Boolean {
        val h = try {
            (URI(url).host ?: "").lowercase()
        } catch (e: Exception) {
            return false
        }
        return h == API_HOST || h == FILE_HOST
    }

    fun userAgentFor(url: String, fallback: String): String = if (isWikimedia(url)) USER_AGENT else fallback

    private fun fileUrl(v: String?): String {
        val u = try {
            URI(v ?: "")
        } catch (e: Exception) {
            return ""
        }
        return if ((u.scheme ?: "").lowercase() == "https" && (u.host ?: "").lowercase() == FILE_HOST) u.toString() else ""
    }

    private fun text(v: Any?, max: Int): String = if (v is String) Gutenberg.decode(v).take(max) else ""

    private fun parseJson(body: String): Map<String, Any?>? = try {
        MiniJson.map(MiniJson.parse(body))
    } catch (e: Exception) {
        null
    }

    fun parse(body: String, page: String): Book {
        val data = parseJson(body) ?: throw BookError("Wikimedia Commons did not answer with a file record")
        val p = MiniJson.map(MiniJson.list(MiniJson.map(data["query"])?.get("pages"))?.firstOrNull())
        if (p == null || p["missing"] == true || p["invalid"] == true) throw BookError("Wikimedia Commons has no file with that name")
        val info = MiniJson.map(MiniJson.list(p["imageinfo"])?.firstOrNull()) ?: throw BookError("Wikimedia Commons has no file information for this name")
        val meta = MiniJson.map(info["extmetadata"]) ?: emptyMap()
        fun field(k: String): String = text(MiniJson.map(meta[k])?.get("value"), 300)
        val fileName = text(p["title"], 260).ifEmpty { "File" }
        val bare = fileName.removePrefix("File:")
        val artist = field("Artist")
        val license = field("LicenseShortName")
        val url = fileUrl(info["url"] as? String)
        val size = when (val s = info["size"]) {
            is Double -> if (s > 0 && s < 1e15) s.toLong() else 0L
            else -> 0L
        }
        val mime = text(info["mime"], 60)
        val formats = if (url.isEmpty()) emptyList() else listOf(
            BookFormat("original", "Original file" + if (mime.isNotEmpty()) " ($mime)" else "", extOf(url), url, size),
        )
        val id = MiniJson.number(p["pageid"]).let { if (it.isNaN() || it <= 0 || it > 2e9) 0 else it.toInt() }
        return Book(
            "commons",
            id,
            field("ObjectName").ifEmpty { bare },
            if (artist.isNotEmpty()) listOf(artist) else emptyList(),
            "",
            license.ifEmpty { "Licence not stated on the file page" },
            page,
            formats,
            emptyList(),
            bare,
        )
    }

    fun extOf(url: String): String {
        val path = try {
            URI(url).rawPath ?: ""
        } catch (e: Exception) {
            ""
        }
        return EXT.find(path)?.groupValues?.get(1)?.let { ".${it.lowercase()}" } ?: ""
    }

    fun fileName(book: Book): String = Names.safe(book.fileName.ifEmpty { book.title })

    fun credit(book: Book, source: String): String = Books.lines(
        listOf(
            book.title,
            if (book.authors.isNotEmpty()) "by ${book.authors.joinToString("; ")}" else "",
            "",
            "Wikimedia Commons",
            "File: ${book.fileName}",
            "Source: $source",
            "Licence: ${book.rights}",
            "",
            "This file is from Wikimedia Commons (commons.wikimedia.org). Check the licence and",
            "attribution on its file page before you reuse it; the licence above is as the file",
            "page states it.",
            "",
        ),
    )
}
