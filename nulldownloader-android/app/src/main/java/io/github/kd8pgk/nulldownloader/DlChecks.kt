package io.github.kd8pgk.nulldownloader


enum class DlKind(val ext: String, val label: String, val mimes: List<String>, val image: Boolean = false) {
    PDF(".pdf", "PDF", listOf("application/pdf")),
    MP3(".mp3", "MP3", listOf("audio/mpeg", "audio/mp3")),
    WAV(".wav", "WAV", listOf("audio/wav", "audio/x-wav", "audio/wave")),
    WEBM(".webm", "WebM", listOf("video/webm", "audio/webm")),
    MP4(".mp4", "MP4", listOf("video/mp4")),
    JPG(".jpg", "JPG", listOf("image/jpeg"), true),
    MPEG(".mpeg", "MPEG", listOf("video/mpeg")),
    WEBP(".webp", "WebP", listOf("image/webp"), true),
    PNG(".png", "PNG", listOf("image/png"), true),
    GIF(".gif", "GIF", listOf("image/gif"), true),
    TS(".ts", "MPEG-TS", listOf("video/mp2t")),
    AAC(".aac", "AAC", listOf("audio/aac", "audio/aacp", "audio/x-aac")),
}

object DlChecks {
    const val MAX_FILE_BYTES = 100L * 1024 * 1024
    const val MAX_BATCH_FILES = 200
    const val MAX_BATCH_BYTES = 1024L * 1024 * 1024
    const val MAX_PROBES = 100
    const val MAX_LIST = MAX_BATCH_FILES

    val EXTS: Map<String, DlKind> = mapOf(
        ".pdf" to DlKind.PDF, ".mp3" to DlKind.MP3, ".wav" to DlKind.WAV, ".webm" to DlKind.WEBM, ".mp4" to DlKind.MP4,
        ".jpg" to DlKind.JPG, ".jpeg" to DlKind.JPG, ".mpeg" to DlKind.MPEG, ".mpg" to DlKind.MPEG,
        ".webp" to DlKind.WEBP, ".png" to DlKind.PNG, ".gif" to DlKind.GIF, ".aac" to DlKind.AAC,
    )
    val DYNAMIC = listOf("php", "asp", "aspx", "jsp", "cgi", "do", "action", "pl", "py", "cfm", "ashx", "axd")

    class Result(val ok: Boolean, val reason: String = "")

    private fun has(b: ByteArray, at: Int, vararg v: Int): Boolean {
        if (at < 0 || b.size < at + v.size) return false
        for (i in v.indices) if ((b[at + i].toInt() and 0xff) != v[i]) return false
        return true
    }

    private fun hasText(b: ByteArray, at: Int, s: String): Boolean {
        if (at < 0 || b.size < at + s.length) return false
        for (i in s.indices) if (b[at + i].toInt() != s[i].code) return false
        return true
    }

    fun indexOf(b: ByteArray, pat: ByteArray, from: Int = 0, to: Int = b.size): Int {
        if (pat.isEmpty()) return -1
        val end = minOf(to, b.size) - pat.size
        var i = maxOf(0, from)
        while (i <= end) {
            var j = 0
            while (j < pat.size && b[i + j] == pat[j]) j++
            if (j == pat.size) return i
            i++
        }
        return -1
    }

    private fun ascii(s: String): ByteArray = s.toByteArray(Charsets.ISO_8859_1)

    fun kindOfPath(pathname: String?): DlKind? {
        val p = (pathname ?: "").substringBefore('?').substringBefore('#')
        val slash = p.lastIndexOf('/')
        val name = if (slash >= 0) p.substring(slash + 1) else p
        val dot = name.lastIndexOf('.')
        if (dot <= 0) return null
        return EXTS[name.substring(dot).lowercase()]
    }

    fun kindOfMime(mime: String?): DlKind? {
        val m = (mime ?: "").substringBefore(';').trim().lowercase()
        if (m.isEmpty()) return null
        return DlKind.values().firstOrNull { it.mimes.contains(m) }
    }

    fun kindOfHead(b: ByteArray): DlKind? {
        if (b.size < 12) return null
        if (hasText(b, 0, "%PDF-")) return DlKind.PDF
        if (has(b, 0, 0x1a, 0x45, 0xdf, 0xa3)) return if (latin(b, 0, 64).contains("webm")) DlKind.WEBM else null
        if (hasText(b, 4, "ftyp")) return DlKind.MP4
        if (hasText(b, 0, "RIFF")) {
            if (hasText(b, 8, "WAVE")) return DlKind.WAV
            if (hasText(b, 8, "WEBP")) return DlKind.WEBP
            return null
        }
        if (has(b, 0, 0xff, 0xd8, 0xff)) return DlKind.JPG
        if (has(b, 0, 0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a)) return DlKind.PNG
        if (hasText(b, 0, "GIF87a") || hasText(b, 0, "GIF89a")) return DlKind.GIF
        if (has(b, 0, 0, 0, 1, 0xba) || has(b, 0, 0, 0, 1, 0xb3)) return DlKind.MPEG
        if (b.size >= 377 && has(b, 0, 0x47) && has(b, 188, 0x47) && has(b, 376, 0x47)) return DlKind.TS
        val at = afterId3(b)
        if (isAdts(b, at)) return DlKind.AAC
        if (hasText(b, 0, "ID3")) return DlKind.MP3
        if ((b[0].toInt() and 0xff) == 0xff && (b[1].toInt() and 0xe0) == 0xe0) return DlKind.MP3
        return null
    }

    fun afterId3(b: ByteArray): Int {
        var at = 0
        while (hasText(b, at, "ID3")) {
            if (at + 10 > b.size) return -1
            for (i in 6..9) if ((b[at + i].toInt() and 0x80) != 0) return -1
            at += 10 + (((b[at + 6].toInt() and 0x7f) shl 21) or ((b[at + 7].toInt() and 0x7f) shl 14) or ((b[at + 8].toInt() and 0x7f) shl 7) or (b[at + 9].toInt() and 0x7f))
        }
        return at
    }

    fun isAdts(b: ByteArray, at: Int): Boolean = at >= 0 && at + 7 <= b.size && (b[at].toInt() and 0xff) == 0xff && (b[at + 1].toInt() and 0xf6) == 0xf0

    fun kindOfProbe(head: ByteArray, contentType: String?): DlKind? {
        val byHead = kindOfHead(head) ?: return null
        val byMime = kindOfMime(contentType)
        if (byMime != null && byMime != byHead) return null
        return byHead
    }

    private fun mp4Boxes(b: ByteArray): Set<String>? {
        val seen = HashSet<String>()
        var at = 0L
        while (at + 8 <= b.size) {
            val i = at.toInt()
            var size = u32be(b, i)
            val type = latin(b, i + 4, i + 8)
            if (size == 1L) {
                if (at + 16 > b.size) return null
                size = (u32be(b, i + 8) shl 32) or u32be(b, i + 12)
            } else if (size == 0L) {
                size = b.size - at
            }
            if (size < 8 || at + size > b.size) return null
            seen.add(type)
            at += size
        }
        if (at != b.size.toLong()) return null
        return seen
    }

    fun structureOk(kind: DlKind, b: ByteArray): Result {
        if (b.size < 16) return Result(false, "the file is too small")
        when (kind) {
            DlKind.PDF -> {
                if (!hasText(b, 0, "%PDF-")) return Result(false, "it does not start like a PDF")
                if (!latin(b, maxOf(0, b.size - 1024), b.size).contains("%%EOF")) return Result(false, "it does not end like a PDF")
                if (!Regex("/Type\\s*/Page(?!s)").containsMatchIn(latin(b, 0, b.size))) return Result(false, "it has no readable page")
            }
            DlKind.MP3 -> {
                var at = 0
                if (hasText(b, 0, "ID3")) {
                    for (i in 6..9) if ((b[i].toInt() and 0x80) != 0) return Result(false, "its tag is damaged")
                    at = 10 + (((b[6].toInt() and 0x7f) shl 21) or ((b[7].toInt() and 0x7f) shl 14) or ((b[8].toInt() and 0x7f) shl 7) or (b[9].toInt() and 0x7f))
                }
                if (at + 2 > b.size || (b[at].toInt() and 0xff) != 0xff || (b[at + 1].toInt() and 0xe0) != 0xe0) return Result(false, "it has no audio frames")
            }
            DlKind.WAV -> {
                if (!hasText(b, 0, "RIFF") || !hasText(b, 8, "WAVE")) return Result(false, "it is not a WAV file")
                if (u32le(b, 4) + 8 != b.size.toLong()) return Result(false, "its size does not match its header")
            }
            DlKind.WEBM -> {
                if (!has(b, 0, 0x1a, 0x45, 0xdf, 0xa3)) return Result(false, "it does not start like a WebM file")
                if (!latin(b, 0, 64).contains("webm")) return Result(false, "its type is not WebM")
            }
            DlKind.MP4 -> {
                val boxes = mp4Boxes(b)
                if (boxes == null || !boxes.contains("ftyp")) return Result(false, "its boxes do not add up")
                if (!boxes.contains("moov") && !boxes.contains("mdat")) return Result(false, "it has no video")
            }
            DlKind.JPG -> {
                if (!has(b, 0, 0xff, 0xd8, 0xff)) return Result(false, "it does not start like a JPG")
                if (!has(b, b.size - 2, 0xff, 0xd9)) return Result(false, "it does not end like a JPG")
            }
            DlKind.PNG -> {
                if (!has(b, 0, 0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a)) return Result(false, "it is not a PNG file")
                var at = 8L
                var first = true
                var idat = false
                var end = false
                while (at + 12 <= b.size) {
                    val i = at.toInt()
                    val len = u32be(b, i)
                    val type = latin(b, i + 4, i + 8)
                    if (len > 0x7fffffffL || at + 12 + len > b.size) return Result(false, "its pieces do not add up")
                    if (first && (type != "IHDR" || len != 13L)) return Result(false, "it has no image header")
                    first = false
                    if (type == "IDAT") idat = true
                    at += 12 + len
                    if (type == "IEND") {
                        end = true
                        break
                    }
                }
                if (!idat) return Result(false, "it has no image data")
                if (!end || at != b.size.toLong()) return Result(false, "it does not end like a PNG")
            }
            DlKind.GIF -> {
                if (!hasText(b, 0, "GIF87a") && !hasText(b, 0, "GIF89a")) return Result(false, "it is not a GIF file")
                if (u16le(b, 6) < 1 || u16le(b, 8) < 1) return Result(false, "it has no picture size")
                if ((maxOf(0, b.size - 8) until b.size).none { (b[it].toInt() and 0xff) == 0x3b }) return Result(false, "it does not end like a GIF")
            }
            DlKind.WEBP -> {
                if (!hasText(b, 0, "RIFF") || !hasText(b, 8, "WEBP")) return Result(false, "it is not a WebP file")
                if (u32le(b, 4) + 8 > b.size) return Result(false, "it is cut short")
                val chunk = latin(b, 12, 16)
                if (chunk != "VP8 " && chunk != "VP8L" && chunk != "VP8X") return Result(false, "it has no image data")
            }
            DlKind.TS -> {
                if (b.size % 188 != 0) return Result(false, "its packets do not add up")
                var at = 0
                while (at < b.size) {
                    if ((b[at].toInt() and 0xff) != 0x47) return Result(false, "its packets do not add up")
                    at += 188
                }
            }
            DlKind.AAC -> {
                if (!isAdts(b, afterId3(b))) return Result(false, "it has no audio frames")
            }
            DlKind.MPEG -> {
                val found = listOf(0xba, 0xb3).any { indexOf(b, byteArrayOf(0, 0, 1, it.toByte()), 0, 64) >= 0 }
                if (!found) return Result(false, "it has no MPEG start code")
            }
        }
        return Result(true)
    }

    private val PROGRAMS = listOf(
        byteArrayOf(0x7f, 0x45, 0x4c, 0x46),
        byteArrayOf(0xfe.toByte(), 0xed.toByte(), 0xfa.toByte(), 0xce.toByte()),
        byteArrayOf(0xfe.toByte(), 0xed.toByte(), 0xfa.toByte(), 0xcf.toByte()),
        byteArrayOf(0xce.toByte(), 0xfa.toByte(), 0xed.toByte(), 0xfe.toByte()),
        byteArrayOf(0xcf.toByte(), 0xfa.toByte(), 0xed.toByte(), 0xfe.toByte()),
    )

    private val WEB_TAGS: List<ByteArray> = listOf("script", "html", "iframe", "object", "embed").flatMap { t ->
        listOf(ascii("<$t"), ascii("<" + t.uppercase()), ascii("<" + t.substring(0, 1).uppercase() + t.substring(1)))
    }

    private fun peAt(b: ByteArray, at: Int): Boolean {
        if (at + 0x40 > b.size) return false
        val lfanew = u32le(b, at + 0x3c)
        if (lfanew < 0x40 || lfanew > 0x1000) return false
        val pe = at + lfanew.toInt()
        return pe + 4 <= b.size && has(b, pe, 0x50, 0x45, 0, 0)
    }

    private fun edges(b: ByteArray): ByteArray {
        val edge = 1024
        if (b.size <= edge * 2) return b
        return b.copyOfRange(0, edge) + b.copyOfRange(b.size - edge, b.size)
    }

    fun hiddenCodeReason(kind: DlKind, b: ByteArray): String {
        val lead = if (kind.image) edges(b) else b
        for (p in PROGRAMS) if (indexOf(lead, p) >= 0) return "it contains a program"
        val mz = ascii("MZ")
        var at = indexOf(b, mz)
        while (at >= 0) {
            if (peAt(b, at)) return "it contains a Windows program"
            at = indexOf(b, mz, at + 1)
        }
        if (indexOf(lead, ascii("#!/")) >= 0) return "it contains a script"
        for (t in WEB_TAGS) if (indexOf(b, t) >= 0) return "it contains web page code"
        if (kind == DlKind.PDF && Regex("/(JavaScript|JS|Launch|EmbeddedFile)(?![A-Za-z])").containsMatchIn(latin(b, 0, b.size))) return "it contains a PDF action that runs code"
        return ""
    }

    fun sha256(b: ByteArray): String = sha256Hex(b)

    fun check(kind: DlKind, b: ByteArray, recordedSha: String): Result {
        if (b.isEmpty()) return Result(false, "the file is empty")
        if (b.size > MAX_FILE_BYTES) return Result(false, "the file is too big")
        val hidden = hiddenCodeReason(kind, b)
        if (hidden.isNotEmpty()) return Result(false, hidden)
        val shape = structureOk(kind, b)
        if (!shape.ok) return Result(false, "not really a ${kind.label}: ${shape.reason}")
        if (recordedSha.isEmpty() || sha256(b) != recordedSha) return Result(false, "the file changed after it was checked")
        return Result(true)
    }

    fun safeName(serverName: String?, kind: DlKind): String {
        val base = (serverName ?: "").substringAfterLast('/').replace(Regex("[\\\\/:*?\"<>|\\u0000-\\u001f\\u007f]"), "_").trimStart('.').trim()
        var name = base.ifEmpty { "download" + kind.ext }
        val dot = name.lastIndexOf('.')
        val stem = if (dot > 0) name.substring(0, dot) else name
        name = stem + kind.ext
        if (name.length > 140) name = name.substring(0, 136) + kind.ext
        return name
    }

    fun uniqueName(name: String, exists: (String) -> Boolean): String? {
        if (!exists(name)) return name
        val dot = name.lastIndexOf('.')
        val stem = if (dot > 0) name.substring(0, dot) else name
        val ext = if (dot > 0) name.substring(dot) else ""
        for (i in 2 until 1000) {
            val next = "$stem-$i$ext"
            if (!exists(next)) return next
        }
        return null
    }
}
