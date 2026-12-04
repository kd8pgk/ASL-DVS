package io.github.kd8pgk.nulldownloader

import java.io.ByteArrayOutputStream

class Region(val label: String, val start: Int, val end: Int)

class Look(val kind: DlKind?, val regions: List<Region>, val excerpt: String, val cut: Boolean, val size: Int)

class CleanCopy(val bytes: ByteArray?, val name: String, val kind: DlKind?, val removed: Int, val error: String)

object Suspect {
    const val MAX_EXCERPT = 48 * 1024
    const val WINDOW = 4096
    private val PNG_SIG = byteArrayOf(0x89.toByte(), 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a)
    private val PNG_KEEP = setOf("IHDR", "PLTE", "IDAT", "IEND", "tRNS", "gAMA", "cHRM", "sRGB", "iCCP", "sBIT", "pHYs", "bKGD", "acTL", "fcTL", "fdAT")
    private val WEBP_KEEP = setOf("VP8 ", "VP8L", "VP8X", "ALPH", "ANIM", "ANMF", "ICCP")
    private val WEB_TAG_RE = Regex("<(script|html|iframe|object|embed)\\b", RegexOption.IGNORE_CASE)

    private class Part(val tag: String, val start: Int, val end: Int, val dataStart: Int = start, val dataEnd: Int = end)

    private fun u8(b: ByteArray, at: Int) = b[at].toInt() and 0xff
    private fun u16be(b: ByteArray, at: Int) = (u8(b, at) shl 8) or u8(b, at + 1)
    private fun u32be(b: ByteArray, at: Int): Long = (u8(b, at).toLong() shl 24) or (u8(b, at + 1).toLong() shl 16) or (u8(b, at + 2).toLong() shl 8) or u8(b, at + 3).toLong()
    private fun u32le(b: ByteArray, at: Int): Long = (u8(b, at + 3).toLong() shl 24) or (u8(b, at + 2).toLong() shl 16) or (u8(b, at + 1).toLong() shl 8) or u8(b, at).toLong()
    private fun latin(b: ByteArray, from: Int, to: Int) = String(b, from, maxOf(0, minOf(to, b.size) - from), Charsets.ISO_8859_1)

    private val CLEANABLE = setOf(DlKind.PNG, DlKind.JPG, DlKind.GIF, DlKind.WEBP, DlKind.MP3, DlKind.WAV, DlKind.WEBM, DlKind.MP4)
    const val MAX_CLEAN = 64L * 1024 * 1024
    private val WAV_KEEP = setOf("fmt ", "data", "fact")
    private val MP4_KEEP = setOf("ftyp", "styp", "moov", "mdat", "moof", "sidx", "mfra")
    private val MP4_FREE = setOf("free", "skip", "wide")
    private val MP4_NEST = setOf("udta", "meta", "uuid")

    fun kindOf(b: ByteArray): DlKind? = DlChecks.kindOfHead(b.copyOfRange(0, minOf(64, b.size)))?.takeIf { it in CLEANABLE }

    private fun noun(kind: DlKind?) = if (kind?.image == true) "picture" else "file"

    private fun png(b: ByteArray): Pair<List<Part>, Int>? {
        if (b.size < 8 || !b.copyOfRange(0, 8).contentEquals(PNG_SIG)) return null
        val out = mutableListOf<Part>()
        var at = 8
        while (at + 12 <= b.size) {
            val len = u32be(b, at)
            val type = latin(b, at + 4, at + 8)
            if (len > 0x7fffffff || at + 12 + len > b.size || !Regex("^[A-Za-z]{4}$").matches(type)) return null
            val end = at + 12 + len.toInt()
            out += Part(type, at, end, at + 8, at + 8 + len.toInt())
            at = end
            if (type == "IEND") return out to at
        }
        return null
    }

    private fun jpeg(b: ByteArray): Pair<List<Part>, Int>? {
        if (b.size < 4 || u8(b, 0) != 0xff || u8(b, 1) != 0xd8) return null
        val out = mutableListOf<Part>()
        var at = 2
        while (at + 4 <= b.size) {
            if (u8(b, at) != 0xff) return null
            var m = u8(b, at + 1)
            while (m == 0xff && at + 2 < b.size) {
                at += 1
                m = u8(b, at + 1)
            }
            if (m == 0xd9) return out to at + 2
            if (m in 0xd0..0xd7 || m == 0x01) {
                at += 2
                continue
            }
            val len = u16be(b, at + 2)
            if (len < 2 || at + 2 + len > b.size) return null
            var end = at + 2 + len
            if (m == 0xda) {
                var p = end
                while (p + 1 < b.size) {
                    if (u8(b, p) == 0xff) {
                        val n = u8(b, p + 1)
                        if (n != 0x00 && n !in 0xd0..0xd7 && n != 0xff) break
                    }
                    p += 1
                }
                if (p + 1 >= b.size) return null
                end = p
            }
            out += Part(m.toString(), at, end)
            at = end
        }
        return null
    }

    private fun gif(b: ByteArray): Pair<List<Part>, Int>? {
        if (b.size < 13 || !Regex("^GIF8[79]a$").matches(latin(b, 0, 6))) return null
        val flags = u8(b, 10)
        var at = 13 + if (flags and 0x80 != 0) 3 * (1 shl ((flags and 7) + 1)) else 0
        if (at > b.size) return null
        val out = mutableListOf(Part("head", 0, at))
        fun sub(start: Int): Int {
            var p = start
            while (p < b.size) {
                val n = u8(b, p)
                p += 1 + n
                if (n == 0) return p
            }
            return -1
        }
        while (at < b.size) {
            when (u8(b, at)) {
                0x3b -> return out to at + 1
                0x2c -> {
                    if (at + 10 > b.size) return null
                    val f = u8(b, at + 9)
                    val p = sub(at + 10 + (if (f and 0x80 != 0) 3 * (1 shl ((f and 7) + 1)) else 0) + 1)
                    if (p < 0) return null
                    out += Part("image", at, p)
                    at = p
                }
                0x21 -> {
                    if (at + 2 > b.size) return null
                    val label = u8(b, at + 1)
                    val p = sub(at + 2)
                    if (p < 0) return null
                    val tag = when (label) {
                        0xf9 -> "control"
                        0xfe -> "comment"
                        0xff -> if (latin(b, at + 3, at + 14) == "NETSCAPE2.0") "loop" else "app"
                        else -> "other"
                    }
                    out += Part(tag, at, p)
                    at = p
                }
                else -> return null
            }
        }
        return null
    }

    private fun webp(b: ByteArray): Pair<List<Part>, Int>? {
        if (b.size < 12 || latin(b, 0, 4) != "RIFF" || latin(b, 8, 12) != "WEBP") return null
        val riffEnd = minOf(b.size.toLong(), 8 + u32le(b, 4)).toInt()
        val out = mutableListOf<Part>()
        var at = 12
        while (at + 8 <= riffEnd) {
            val type = latin(b, at, at + 4)
            val len = u32le(b, at + 4)
            val end = at + 8 + len + (len and 1)
            if (end > b.size) return null
            out += Part(type, at, end.toInt(), at + 8, end.toInt())
            at = end.toInt()
        }
        return out to riffEnd
    }

    private val MP3_BITRATES = arrayOf(
        intArrayOf(32, 64, 96, 128, 160, 192, 224, 256, 288, 320, 352, 384, 416, 448),
        intArrayOf(32, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320, 384),
        intArrayOf(32, 40, 48, 56, 64, 80, 96, 112, 128, 160, 192, 224, 256, 320),
        intArrayOf(32, 48, 56, 64, 80, 96, 112, 128, 144, 160, 176, 192, 224, 256),
        intArrayOf(8, 16, 24, 32, 40, 48, 56, 64, 80, 96, 112, 128, 144, 160),
    )
    private val MP3_RATES = arrayOf(intArrayOf(11025, 12000, 8000), intArrayOf(0, 0, 0), intArrayOf(22050, 24000, 16000), intArrayOf(44100, 48000, 32000))

    private fun mp3Frame(b: ByteArray, at: Int): Int {
        if (at + 4 > b.size || u8(b, at) != 0xff || (u8(b, at + 1) and 0xe0) != 0xe0) return 0
        val ver = (u8(b, at + 1) shr 3) and 3
        val layer = (u8(b, at + 1) shr 1) and 3
        val br = u8(b, at + 2) shr 4
        val sr = (u8(b, at + 2) shr 2) and 3
        val pad = (u8(b, at + 2) shr 1) and 1
        if (ver == 1 || layer == 0 || br == 0 || br == 15 || sr == 3) return 0
        val l = 4 - layer
        val row = if (ver == 3) l - 1 else if (l == 1) 3 else 4
        val rate = MP3_RATES[ver][sr]
        val kbps = MP3_BITRATES[row][br - 1] * 1000
        val len = if (l == 1) (12 * kbps / rate + pad) * 4 else (if (l == 3 && ver != 3) 72 else 144) * kbps / rate + pad
        return if (len < 4) 0 else len
    }

    private fun mp3Chain(b: ByteArray, at: Int): Boolean {
        val len = mp3Frame(b, at)
        if (len == 0 || at + len > b.size) return false
        return at + len == b.size || mp3Frame(b, at + len) > 0 || (b.size - (at + len) >= 3 && latin(b, at + len, at + len + 3) == "TAG")
    }

    private fun mp3(b: ByteArray): Pair<List<Part>, Int>? {
        val out = mutableListOf<Part>()
        var at = 0
        if (b.size >= 10 && latin(b, 0, 3) == "ID3") {
            for (i in 6..9) if (u8(b, i) and 0x80 != 0) return null
            at = 10 + ((u8(b, 6) shl 21) or (u8(b, 7) shl 14) or (u8(b, 8) shl 7) or u8(b, 9)) + (if (u8(b, 5) and 0x10 != 0) 10 else 0)
            if (at > b.size) return null
            out += Part("id3v2", 0, at)
        }
        var frames = 0
        var runStart = -1
        var last = at
        while (at < b.size) {
            val len = mp3Frame(b, at)
            if (len > 0 && at + len <= b.size && (frames > 0 || mp3Chain(b, at))) {
                if (runStart < 0) runStart = at
                frames++
                at += len
                last = at
                continue
            }
            if (runStart >= 0) {
                out += Part("frames", runStart, at)
                runStart = -1
            }
            var p = at + 1
            while (p < b.size && !mp3Chain(b, p)) p++
            if (frames == 0 && p >= b.size) return null
            val tag = if (b.size - at == 128 && latin(b, at, at + 3) == "TAG") "id3v1" else if (latin(b, at, minOf(b.size, at + 8)) == "APETAGEX") "ape" else "junk"
            out += Part(tag, at, p)
            at = p
        }
        if (runStart >= 0) out += Part("frames", runStart, at)
        if (frames == 0) return null
        return out to last
    }

    private fun wav(b: ByteArray): Pair<List<Part>, Int>? {
        val r = riff(b, "WAVE") ?: return null
        val tags = r.first.map { it.tag }
        if ("fmt " !in tags || "data" !in tags) return null
        return r
    }

    private fun riff(b: ByteArray, form: String): Pair<List<Part>, Int>? {
        if (b.size < 12 || latin(b, 0, 4) != "RIFF" || latin(b, 8, 12) != form) return null
        val riffEnd = minOf(b.size.toLong(), 8 + u32le(b, 4)).toInt()
        val out = mutableListOf<Part>()
        var at = 12
        while (at + 8 <= riffEnd) {
            val type = latin(b, at, at + 4)
            val len = u32le(b, at + 4)
            val end = at + 8 + len + (len and 1)
            if (end > b.size) return null
            out += Part(type, at, end.toInt(), at + 8, minOf(end, at + 8 + len).toInt())
            at = end.toInt()
        }
        return out to riffEnd
    }

    private class Vint(val value: Long, val len: Int, val unknown: Boolean)

    private fun vint(b: ByteArray, at: Int, keepMarker: Boolean): Vint? {
        if (at >= b.size) return null
        val first = u8(b, at)
        if (first == 0) return null
        val len = Integer.numberOfLeadingZeros(first) - 23
        if (at + len > b.size) return null
        var v = (if (keepMarker) first else first and ((1 shl (8 - len)) - 1)).toLong()
        var ones = (first and ((1 shl (8 - len)) - 1)) == (1 shl (8 - len)) - 1
        for (i in 1 until len) {
            v = (v shl 8) or u8(b, at + i).toLong()
            if (u8(b, at + i) != 0xff) ones = false
        }
        return Vint(v, len, !keepMarker && ones)
    }

    private val WEBM_NAMES = mapOf(
        0x1a45dfa3L to "EBML", 0x18538067L to "Segment", 0x114d9b74L to "SeekHead", 0x1549a966L to "Info", 0x1654ae6bL to "Tracks",
        0x1f43b675L to "Cluster", 0x1c53bb6bL to "Cues", 0x1254c367L to "Tags", 0x1941a469L to "Attachments", 0x1043a770L to "Chapters", 0xecL to "Void",
    )
    private val WEBM_KEEP = setOf("Info", "Tracks", "Cluster")

    private fun webm(b: ByteArray): Pair<List<Part>, Int>? {
        val out = mutableListOf<Part>()
        val id = vint(b, 0, true) ?: return null
        if (id.value != 0x1a45dfa3L) return null
        val size = vint(b, id.len, false) ?: return null
        if (size.unknown) return null
        val headEnd = id.len + size.len + size.value
        if (headEnd > b.size) return null
        out += Part("EBML", 0, headEnd.toInt())
        val sid = vint(b, headEnd.toInt(), true) ?: return null
        if (sid.value != 0x18538067L) return null
        val ssize = vint(b, headEnd.toInt() + sid.len, false) ?: return null
        if (ssize.unknown) return null
        val dataStart = headEnd.toInt() + sid.len + ssize.len
        val segEnd = dataStart + ssize.value
        if (segEnd > b.size) return null
        out += Part("Segment", headEnd.toInt(), dataStart)
        var at = dataStart
        while (at < segEnd) {
            val cid = vint(b, at, true) ?: return null
            val csize = vint(b, at + cid.len, false) ?: return null
            if (csize.unknown) return null
            val cs = at + cid.len + csize.len
            val ce = cs + csize.value
            if (ce > segEnd) return null
            out += Part(WEBM_NAMES[cid.value] ?: "unknown", at, ce.toInt(), cs, ce.toInt())
            at = ce.toInt()
        }
        if (out.none { it.tag == "Tracks" } || out.none { it.tag == "Cluster" }) return null
        return out to segEnd.toInt()
    }

    private fun boxAt(b: ByteArray, at: Int, limit: Int): Part? {
        if (at + 8 > limit) return null
        var size = u32be(b, at)
        var head = 8
        if (size == 1L) {
            if (at + 16 > limit) return null
            size = (u32be(b, at + 8) shl 32) or u32be(b, at + 12)
            head = 16
        } else if (size == 0L) size = (limit - at).toLong()
        if (size < head || at + size > limit) return null
        return Part(latin(b, at + 4, at + 8), at, (at + size).toInt(), at + head, (at + size).toInt())
    }

    private fun mp4Scan(b: ByteArray): Triple<List<Part>, List<Part>, Int>? {
        val top = mutableListOf<Part>()
        var at = 0
        while (true) {
            val box = boxAt(b, at, b.size) ?: break
            top += box
            at = box.end
        }
        if (top.isEmpty() || top[0].tag != "ftyp" || top.none { it.tag == "moov" || it.tag == "mdat" || it.tag == "moof" }) return null
        val drops = mutableListOf<Part>()
        fun walk(box: Part, nested: Boolean) {
            val free = box.tag in MP4_FREE
            if (free) {
                if ((box.dataStart until box.end).any { b[it].toInt() != 0 }) drops += box
            } else if (box.tag in MP4_NEST || (!nested && box.tag !in MP4_KEEP)) {
                drops += box
            } else if (box.tag == "moov" || box.tag == "trak") {
                var p = box.dataStart
                while (true) {
                    val c = boxAt(b, p, box.end) ?: break
                    walk(c, true)
                    p = c.end
                }
            }
        }
        for (t in top) walk(t, false)
        return Triple(top, drops, at)
    }

    private fun mp4(b: ByteArray): Pair<List<Part>, Int>? = mp4Scan(b)?.let { (_, drops, end) -> drops to end }

    fun imageEnd(kind: DlKind?, b: ByteArray): Int = when (kind) {
        DlKind.PNG -> png(b)?.second
        DlKind.JPG -> jpeg(b)?.second
        DlKind.GIF -> gif(b)?.second
        DlKind.WEBP -> webp(b)?.second
        DlKind.MP3 -> mp3(b)?.second
        DlKind.WAV -> wav(b)?.second
        DlKind.WEBM -> webm(b)?.second
        DlKind.MP4 -> mp4(b)?.second
        else -> null
    } ?: 0

    private fun textRegions(kind: DlKind?, b: ByteArray): List<Region> {
        val out = mutableListOf<Region>()
        when (kind) {
            DlKind.PNG -> png(b)?.first?.forEach { if (it.tag !in PNG_KEEP) out += Region("the ${noun(kind)}'s ${it.tag} block", it.dataStart, it.dataEnd) }
            DlKind.JPG -> jpeg(b)?.first?.forEach {
                val m = it.tag.toInt()
                if (m == 0xfe || (m in 0xe1..0xef && m != 0xee)) out += Region(if (m == 0xfe) "the picture's comment" else "the picture's APP${m - 0xe0} block", it.start + 4, it.end)
            }
            DlKind.GIF -> gif(b)?.first?.forEach { if (it.tag == "comment" || it.tag == "app" || it.tag == "other") out += Region("the picture's ${if (it.tag == "comment") "comment" else "extension"} block", it.start, it.end) }
            DlKind.WEBP -> webp(b)?.first?.forEach { if (it.tag !in WEBP_KEEP) out += Region("the picture's ${it.tag.trim()} block", it.dataStart, it.dataEnd) }
            DlKind.MP3 -> mp3(b)?.first?.forEach {
                when (it.tag) {
                    "id3v2" -> out += Region("the file's ID3 tag", it.start, it.end)
                    "id3v1" -> out += Region("the file's ID3v1 tag", it.start, it.end)
                    "ape" -> out += Region("the file's APE tag", it.start, it.end)
                    "junk" -> out += Region("extra data between the audio frames", it.start, it.end)
                }
            }
            DlKind.WAV -> wav(b)?.first?.forEach { if (it.tag !in WAV_KEEP) out += Region("the file's ${it.tag.trim()} block", it.dataStart, it.dataEnd) }
            DlKind.WEBM -> webm(b)?.first?.forEach { if (it.tag !in WEBM_KEEP && it.tag != "EBML" && it.tag != "Segment") out += Region("the file's ${it.tag} block", it.dataStart, it.dataEnd) }
            DlKind.MP4 -> mp4(b)?.first?.forEach { out += Region("the file's ${it.tag.trim()} box", it.dataStart, it.dataEnd) }
            else -> {}
        }
        return out
    }

    private fun peAt(b: ByteArray, at: Int): Boolean {
        if (at + 0x40 > b.size) return false
        val lf = u32le(b, at + 0x3c)
        if (lf < 0x40 || lf > 0x1000) return false
        val pe = at + lf.toInt()
        return pe + 4 <= b.size && latin(b, pe, pe + 4) == "PE\u0000\u0000"
    }

    fun findings(kind: DlKind?, b: ByteArray): List<Region> {
        val regions = mutableListOf<Region>()
        val end = if (kind != null) imageEnd(kind, b) else 0
        if (end > 0 && end < b.size) regions += Region("data after the end of the ${noun(kind)}", end, b.size)
        regions += textRegions(kind, b)
        val text = String(b, Charsets.ISO_8859_1)
        val lower = text.lowercase()
        for (m in WEB_TAG_RE.findAll(text)) {
            val close = lower.indexOf("</" + m.groupValues[1].lowercase(), m.range.first)
            val stop = if (close > 0) minOf(close + 12, m.range.first + WINDOW * 4) else minOf(b.size, m.range.first + WINDOW)
            regions += Region("web page code (<${m.groupValues[1].lowercase()}>)", m.range.first, minOf(stop, b.size))
            if (regions.size >= 50) break
        }
        var s = text.indexOf("#!/")
        while (s >= 0 && regions.size < 50) {
            regions += Region("a script (#!)", s, minOf(b.size, s + WINDOW))
            s = text.indexOf("#!/", s + 3)
        }
        var e = text.indexOf("\u007fELF")
        while (e >= 0 && regions.size < 50) {
            regions += Region("a Linux program (ELF)", e, minOf(b.size, e + WINDOW))
            e = text.indexOf("\u007fELF", e + 4)
        }
        var z = text.indexOf("MZ")
        while (z >= 0 && regions.size < 50) {
            if (peAt(b, z)) regions += Region("a Windows program (MZ)", z, minOf(b.size, z + WINDOW))
            z = text.indexOf("MZ", z + 2)
        }
        return merge(regions)
    }

    private fun merge(regions: List<Region>): List<Region> {
        val out = mutableListOf<Region>()
        for (r in regions.filter { it.end > it.start }.sortedBy { it.start }) {
            val last = out.lastOrNull()
            if (last != null && r.start <= last.end) {
                out[out.size - 1] = Region(if (last.label.contains(r.label)) last.label else "${last.label}; ${r.label}", last.start, maxOf(last.end, r.end))
            } else out += r
        }
        return out
    }

    fun printable(b: ByteArray, from: Int = 0, to: Int = b.size): String {
        val runs = mutableListOf<String>()
        val cur = StringBuilder()
        for (i in from until to) {
            val c = u8(b, i)
            if ((c in 0x20..0x7e) || c == 0x09 || c == 0x0a || c == 0x0d) cur.append(c.toChar())
            else {
                if (cur.trim().length >= 4) runs += cur.toString()
                cur.setLength(0)
            }
        }
        if (cur.trim().length >= 4) runs += cur.toString()
        return runs.joinToString("\n")
    }

    private fun hex(b: ByteArray, from: Int, to: Int) = (from until minOf(to, from + 64)).joinToString(" ") { String.format(java.util.Locale.US, "%02x", u8(b, it)) }

    fun excerpt(regions: List<Region>, b: ByteArray): Pair<String, Boolean> {
        val out = StringBuilder()
        for (r in regions) {
            val block = "--- ${r.label}, bytes ${r.start}-${r.end - 1} (${r.end - r.start} bytes) ---\nfirst bytes (hex): ${hex(b, r.start, r.end)}\nreadable text:\n${printable(b, r.start, r.end)}\n\n"
            if (out.length + block.length > MAX_EXCERPT) {
                out.append(block, 0, maxOf(0, MAX_EXCERPT - out.length))
                return out.toString() to true
            }
            out.append(block)
        }
        return out.toString() to false
    }

    fun inspect(b: ByteArray): Look {
        val kind = kindOf(b)
        val regions = findings(kind, b)
        val (text, cut) = excerpt(regions, b)
        return Look(kind, regions, text, cut, b.size)
    }

    private fun join(parts: List<ByteArray>): ByteArray {
        val o = ByteArrayOutputStream()
        for (p in parts) o.write(p)
        return o.toByteArray()
    }

    fun clean(kind: DlKind, b: ByteArray): ByteArray? = when (kind) {
        DlKind.PNG -> png(b)?.let { (parts, _) -> join(listOf(PNG_SIG) + parts.filter { it.tag in PNG_KEEP }.map { b.copyOfRange(it.start, it.end) }) }
        DlKind.JPG -> jpeg(b)?.let { (parts, _) ->
            val keep = parts.filter {
                val m = it.tag.toInt()
                m == 0xdb || m == 0xc4 || m == 0xdd || m == 0xda || m == 0xe0 || m == 0xee || (m in 0xc0..0xcf && m != 0xc4 && m != 0xc8 && m != 0xcc)
            }
            join(listOf(byteArrayOf(0xff.toByte(), 0xd8.toByte())) + keep.map { b.copyOfRange(it.start, it.end) } + listOf(byteArrayOf(0xff.toByte(), 0xd9.toByte())))
        }
        DlKind.GIF -> gif(b)?.let { (parts, _) -> join(parts.filter { it.tag in setOf("head", "image", "control", "loop") }.map { b.copyOfRange(it.start, it.end) } + listOf(byteArrayOf(0x3b))) }
        DlKind.WEBP -> webp(b)?.let { (parts, _) ->
            val chunks = parts.filter { it.tag in WEBP_KEEP }.map {
                val c = b.copyOfRange(it.start, it.end)
                if (it.tag == "VP8X" && c.size >= 9) c[8] = (c[8].toInt() and 0x0c.inv()).toByte()
                c
            }
            val body = join(listOf("WEBP".toByteArray(Charsets.ISO_8859_1)) + chunks)
            val head = "RIFF".toByteArray(Charsets.ISO_8859_1) + byteArrayOf((body.size and 0xff).toByte(), (body.size shr 8 and 0xff).toByte(), (body.size shr 16 and 0xff).toByte(), (body.size shr 24 and 0xff).toByte())
            head + body
        }
        DlKind.MP3 -> mp3(b)?.let { (parts, _) -> join(parts.filter { it.tag == "frames" }.map { b.copyOfRange(it.start, it.end) }) }
        DlKind.WAV -> wav(b)?.let { (parts, _) ->
            val body = join(listOf("WAVE".toByteArray(Charsets.ISO_8859_1)) + parts.filter { it.tag in WAV_KEEP }.map { b.copyOfRange(it.start, it.end) })
            le32("RIFF", body.size) + body
        }
        DlKind.WEBM -> webm(b)?.let { (parts, _) ->
            val body = join(parts.filter { it.tag in WEBM_KEEP }.map { b.copyOfRange(it.start, it.end) })
            val seg = byteArrayOf(0x18, 0x53, 0x80.toByte(), 0x67, 0x01) + ByteArray(7) { (body.size.toLong() shr (8 * (6 - it)) and 0xff).toByte() }
            join(listOf(b.copyOfRange(0, parts[0].end), seg, body))
        }
        DlKind.MP4 -> mp4Scan(b)?.let { (_, drops, end) ->
            val out = b.copyOfRange(0, end)
            for (d in drops) {
                for (i in d.start until d.end) out[i] = 0
                val big = d.dataStart - d.start == 16
                val size = (d.end - d.start).toLong()
                val head = if (big) byteArrayOf(0, 0, 0, 1) else byteArrayOf((size shr 24).toByte(), (size shr 16).toByte(), (size shr 8).toByte(), size.toByte())
                head.copyInto(out, d.start)
                "free".toByteArray(Charsets.ISO_8859_1).copyInto(out, d.start + 4)
                if (big) for (i in 0 until 8) out[d.start + 8 + i] = (size shr (8 * (7 - i))).toByte()
            }
            out
        }
        else -> null
    }

    private fun le32(tag: String, n: Int) = tag.toByteArray(Charsets.ISO_8859_1) + byteArrayOf((n and 0xff).toByte(), (n shr 8 and 0xff).toByte(), (n shr 16 and 0xff).toByte(), (n shr 24 and 0xff).toByte())

    fun cleanName(name: String, kind: DlKind): String = Names.safe(name.replace(Regex("\\.[A-Za-z0-9]{1,6}$"), "") + " (cleaned)" + kind.ext)

    fun cleanCopy(name: String, b: ByteArray): CleanCopy {
        val kind = kindOf(b) ?: return CleanCopy(null, "", null, 0, "only a PNG, JPG, GIF, WebP, MP3, WAV, WebM or MP4 file can be cleaned")
        if (b.size > MAX_CLEAN) return CleanCopy(null, "", kind, 0, "the file is too big to clean here")
        val out = clean(kind, b) ?: return CleanCopy(null, "", kind, 0, "the ${noun(kind)} is damaged or unfinished, so a clean copy could not be made")
        val outName = cleanName(name, kind)
        val v = Quarantine.check(outName, kind.mimes[0], out, true)
        if (v.verdict != Quarantine.CLEAN) return CleanCopy(null, outName, kind, 0, "the cleaned copy still fails the check (${v.reason})")
        if (findings(kind, out).isNotEmpty()) return CleanCopy(null, outName, kind, 0, "the cleaned copy still carries extra data")
        return CleanCopy(out, outName, kind, b.size - out.size, "")
    }
}
