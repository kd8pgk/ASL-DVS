package io.github.kd8pgk.nulldownloader

import java.net.URI
import java.net.URLDecoder
import java.net.URLEncoder

class ArchiveMatch(val id: String, val lookup: String, val page: String)

class ArchiveList(val page: PageFiles, val reason: String)

object Archive {
    const val HOST = "archive.org"
    const val MAX_JSON_BYTES = 4L * 1024 * 1024
    const val MAX_FILES = 200
    private val HOSTS = listOf("archive.org", "www.archive.org")
    private val ID = Regex("^[A-Za-z0-9][A-Za-z0-9._-]{0,99}$")
    private val DETAILS = Regex("^/details/([^/]+)/?$")
    private val META_NAME = Regex("^(?:__ia_thumb\\.jpg|_.*|.*_(?:meta|files|reviews)\\.xml)$", RegexOption.IGNORE_CASE)
    private val EXT = Regex("\\.([A-Za-z0-9]{1,9})$")
    private val TAGS = Regex("<[^>]*>")
    private val CONTROL = Regex("[\\x00-\\x1f\\x7f]")
    private val SPACES = Regex("\\s+")

    private fun enc(s: String): String = URLEncoder.encode(s, "UTF-8")
        .replace("+", "%20")
        .replace("%21", "!")
        .replace("%27", "'")
        .replace("%28", "(")
        .replace("%29", ")")
        .replace("%7E", "~")
        .replace("%2A", "*")

    fun match(url: String): ArchiveMatch? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        if ((u.scheme ?: "").lowercase() != "https" || (u.host ?: "").lowercase() !in HOSTS) return null
        val raw = DETAILS.find(u.rawPath ?: "")?.groupValues?.get(1) ?: return null
        val id = try {
            URLDecoder.decode(raw.replace("+", "%2B"), "UTF-8")
        } catch (e: Exception) {
            return null
        }
        if (!ID.matches(id)) return null
        return ArchiveMatch(id, "https://$HOST/metadata/${enc(id)}", "https://$HOST/details/${enc(id)}")
    }

    fun downloadUrl(id: String, name: String): String = "https://$HOST/download/${enc(id)}/" + name.split('/').joinToString("/") { enc(it) }

    private fun text(v: Any?, max: Int): String = if (v is String) v.replace(TAGS, " ").replace(CONTROL, " ").replace(SPACES, " ").trim().take(max) else ""

    private fun parseJson(body: String): Map<String, Any?>? = try {
        MiniJson.map(MiniJson.parse(body))
    } catch (e: Exception) {
        null
    }

    fun parse(body: String, id: String): ArchiveList {
        val data = parseJson(body) ?: throw BookError("Internet Archive did not answer with an item record")
        val files = MiniJson.list(data["files"]) ?: throw BookError("Internet Archive has no item with that identifier")
        val meta = MiniJson.map(data["metadata"]) ?: emptyMap()
        val title = text(meta["title"], 300).ifEmpty { id }
        val licence = text(meta["licenseurl"], 300).ifEmpty { "not stated" }
        val out = mutableListOf<PageFile>()
        var total = 0
        for (raw in files) {
            val f = MiniJson.map(raw) ?: continue
            val source = f["source"]
            if (source != null && source != "original") continue
            val name = text(f["name"], 1000)
            if (name.isEmpty() || META_NAME.matches(name.substringAfterLast('/'))) continue
            total += 1
            if (out.size >= MAX_FILES) continue
            val size = when (val s = f["size"]) {
                is String -> s.toLongOrNull() ?: 0L
                is Double -> if (s > 0 && s < 1e15) s.toLong() else 0L
                else -> 0L
            }
            val note = listOf(text(f["format"], 60), if (size > 0) "${maxOf(1L, Math.round(size / 1024.0))} KB" else "").filter { it.isNotEmpty() }.joinToString(" · ")
            out += PageFile(
                downloadUrl(id, name),
                Names.safe(name.substringAfterLast('/')),
                HOST,
                EXT.find(name)?.groupValues?.get(1)?.lowercase() ?: "",
                false,
                note,
            )
        }
        if (total == 0) throw BookError("this Internet Archive item has no original files")
        return ArchiveList(
            PageFiles(out, 0, total),
            "Internet Archive $title: $total original file${if (total == 1) "" else "s"}; licence: $licence",
        )
    }

    fun lookup(m: ArchiveMatch, fetch: (String, Long) -> Fetched): ItemResult {
        val r = fetch(m.lookup, MAX_JSON_BYTES)
        if (!r.ok) {
            return ItemResult(
                DownloadQueue.FAILED,
                if (r.reason.contains("404")) "Internet Archive has no item with that identifier" else "Internet Archive did not answer (${r.reason})",
            )
        }
        return try {
            val list = parse(r.body ?: "", m.id)
            ItemResult(DownloadQueue.PAGE, list.reason, page = list.page)
        } catch (e: BookError) {
            ItemResult(DownloadQueue.FAILED, e.message ?: "the item could not be read")
        }
    }
}
