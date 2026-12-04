package io.github.kd8pgk.nulldownloader

import java.net.URL

class PageFile(val href: String, val name: String, val host: String, val ext: String, val media: Boolean, val note: String = "", val digest: String = "")

class PageFiles(val files: List<PageFile>, val others: Int, val total: Int)

object Page {
    const val MAX_PAGE_BYTES = 2L * 1024 * 1024
    const val MAX_LINKS = 200
    private val PAGE_TYPES = setOf("text/html", "application/xhtml+xml")
    private val PAGE_EXTS = setOf("", "html", "htm", "xhtml", "shtml", "php", "asp", "aspx", "jsp", "cgi", "pl", "cfm", "do", "action")
    private val FILE_EXTS = setOf(
        "pdf", "epub", "mobi", "txt", "csv", "json", "xml", "md", "rtf", "doc", "docx", "xls", "xlsx", "ppt", "pptx", "odt", "ods", "odp",
        "zip", "gz", "tgz", "xz", "txz", "bz2", "tbz2", "zst", "7z", "rar", "tar", "lz", "lzma", "cab",
        "iso", "img", "dmg", "vhd", "vhdx", "qcow2", "raw",
        "exe", "msi", "deb", "rpm", "apk", "appimage", "flatpak", "snap", "jar", "run", "sh", "bin", "pkg",
        "mp3", "wav", "flac", "ogg", "oga", "opus", "m4a", "aac", "wma",
        "mp4", "m4v", "mkv", "webm", "avi", "mov", "mpg", "mpeg", "wmv", "flv", "ts",
        "jpg", "jpeg", "png", "gif", "webp", "bmp", "tif", "tiff", "svg", "heic",
        "sig", "asc", "gpg", "sha1", "sha256", "sha512", "md5", "torrent", "ttf", "otf", "woff", "woff2",
    )
    private val TAG_RE = Regex("<\\s*(a|area|base|img|source|video|audio|embed|object|track)\\b([^>]*)>", RegexOption.IGNORE_CASE)
    private val ATTR_RE = Regex("([a-z][a-z0-9_:-]*)\\s*=\\s*(\"([^\"]*)\"|'([^']*)'|([^\\s\"'=<>`]+))", RegexOption.IGNORE_CASE)
    private val COMMENT_RE = Regex("<!--.*?-->", RegexOption.DOT_MATCHES_ALL)
    private val SCRIPT_RE = Regex("<(script|style)\\b.*?</\\1\\s*>", setOf(RegexOption.DOT_MATCHES_ALL, RegexOption.IGNORE_CASE))
    private val QUOTED_RE = Regex("\"[^\"]*\"|'[^']*'")
    private val BARE_DOWNLOAD = Regex("(^|\\s)download(\\s|/|$)", RegexOption.IGNORE_CASE)
    private val ENTITY_RE = Regex("&(#x[0-9a-f]+|#\\d+|[a-z]+);?", RegexOption.IGNORE_CASE)
    private val ENTITIES = mapOf("amp" to "&", "lt" to "<", "gt" to ">", "quot" to "\"", "apos" to "'", "nbsp" to " ")

    fun isPage(type: String, size: Long): Boolean {
        val t = type.substringBefore(';').trim().lowercase()
        return t in PAGE_TYPES && size > 0 && size <= MAX_PAGE_BYTES
    }

    fun unescape(v: String): String = ENTITY_RE.replace(v) { m ->
        val e = m.groupValues[1]
        if (e.startsWith("#")) {
            val n = if (e.length > 1 && (e[1] == 'x' || e[1] == 'X')) e.substring(2).toIntOrNull(16) else e.substring(1).toIntOrNull()
            if (n != null && n in 1 until 0x110000 && n !in 0xd800..0xdfff) String(Character.toChars(n)) else ""
        } else ENTITIES[e.lowercase()] ?: m.value
    }

    fun attrsOf(text: String): Map<String, String> {
        val out = LinkedHashMap<String, String>()
        for (m in ATTR_RE.findAll(text)) {
            val k = m.groupValues[1].lowercase()
            if (k in out) continue
            val v = m.groups[3]?.value ?: m.groups[4]?.value ?: m.groups[5]?.value ?: ""
            out[k] = unescape(v)
        }
        return out
    }

    fun extOf(path: String): String = Regex("\\.([A-Za-z0-9]{1,9})$").find(path)?.groupValues?.get(1)?.lowercase() ?: ""

    private fun resolve(base: URL, href: String): URL? = try {
        URL(base, href)
    } catch (e: Exception) {
        null
    }

    fun filesOn(html: String, pageUrl: String): PageFiles {
        val files = mutableListOf<PageFile>()
        var others = 0
        val self = Links.normalize(pageUrl).first?.url ?: return PageFiles(files, 0, 0)
        var base = try {
            URL(self)
        } catch (e: Exception) {
            return PageFiles(files, 0, 0)
        }
        val seen = HashSet<String>()
        val text = SCRIPT_RE.replace(COMMENT_RE.replace(html, ""), "")
        var total = 0
        for (m in TAG_RE.findAll(text)) {
            val tag = m.groupValues[1].lowercase()
            val a = attrsOf(m.groupValues[2])
            if (tag == "base") {
                val b = a["href"]?.let { resolve(base, it.trim()) }
                if (b != null && (b.protocol == "http" || b.protocol == "https")) base = b
                continue
            }
            val raw = (if (tag == "a" || tag == "area") a["href"] else if (tag == "object") a["data"] else a["src"])?.trim() ?: continue
            if (raw.isEmpty() || raw.length > Links.MAX_URL) continue
            val u = resolve(base, raw) ?: continue
            if (u.protocol != "http" && u.protocol != "https") continue
            val link = Links.normalize(u.toString()).first ?: continue
            if (link.url == self || !seen.add(link.url)) continue
            val path = try {
                URL(link.url).path
            } catch (e: Exception) {
                ""
            }
            val ext = extOf(path)
            val named = tag == "a" && (a.containsKey("download") || BARE_DOWNLOAD.containsMatchIn(QUOTED_RE.replace(m.groupValues[2], "")))
            val file = named || tag != "a" || ext in FILE_EXTS || (ext !in PAGE_EXTS && ext.isNotEmpty())
            if (!file) {
                others += 1
                continue
            }
            total += 1
            if (files.size < MAX_LINKS) files += PageFile(link.url, Names.safe(Names.fromUrl(link.url)), link.host, ext, tag != "a" && tag != "area")
        }
        return PageFiles(files, others, total)
    }
}

object Signins {
    const val MAX_VALUE = 8192
    val HEADERS = listOf("Cookie", "Authorization")
    private val KEEP = setOf(DownloadQueue.WAITING, DownloadQueue.FETCHING, DownloadQueue.PAUSED, DownloadQueue.FAILED, DownloadQueue.LOGIN)
    private val held = java.util.concurrent.ConcurrentHashMap<Int, Pair<String, String>>()

    fun clean(name: String, value: String): Pair<Pair<String, String>?, String> {
        if (name !in HEADERS) return null to "Choose Cookie or Authorization."
        val v = value.trim()
        if (v.isEmpty()) return null to "Paste the value first."
        if (v.length > MAX_VALUE) return null to "That value is too long (8 KB at most)."
        if (v.any { it == '\r' || it == '\n' || it == '\u0000' }) return null to "The value must be on one line."
        val bare = v.replace(Regex("^${name}:\\s*", RegexOption.IGNORE_CASE), "")
        if (bare.isEmpty() || bare.any { it < ' ' && it != '\t' || it == '\u007f' }) return null to "The value has characters a header cannot carry."
        return (name to bare) to ""
    }

    fun put(id: Int, s: Pair<String, String>) {
        held[id] = s
    }

    fun get(id: Int): Pair<String, String>? = held[id]

    fun has(id: Int): Boolean = held.containsKey(id)

    fun drop(id: Int): Boolean = held.remove(id) != null

    fun prune(stateOf: (Int) -> String?) {
        for (id in held.keys.toList()) if (stateOf(id) !in KEEP) held.remove(id)
    }

    fun clear() = held.clear()
}
