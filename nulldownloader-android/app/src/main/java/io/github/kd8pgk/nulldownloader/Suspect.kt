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

    fun kindOf(b: ByteArray): DlKind? = DlChecks.kindOfHead(b.copyOfRange(0, minOf(64, b.size)))?.takeIf { it.image }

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

    fun imageEnd(kind: DlKind?, b: ByteArray): Int = when (kind) {
        DlKind.PNG -> png(b)?.second
        DlKind.JPG -> jpeg(b)?.second
        DlKind.GIF -> gif(b)?.second
        DlKind.WEBP -> webp(b)?.second
        else -> null
    } ?: 0

    private fun textRegions(kind: DlKind?, b: ByteArray): List<Region> {
        val out = mutableListOf<Region>()
        when (kind) {
            DlKind.PNG -> png(b)?.first?.forEach { if (it.tag !in PNG_KEEP) out += Region("the picture's ${it.tag} block", it.dataStart, it.dataEnd) }
            DlKind.JPG -> jpeg(b)?.first?.forEach {
                val m = it.tag.toInt()
                if (m == 0xfe || (m in 0xe1..0xef && m != 0xee)) out += Region(if (m == 0xfe) "the picture's comment" else "the picture's APP${m - 0xe0} block", it.start + 4, it.end)
            }
            DlKind.GIF -> gif(b)?.first?.forEach { if (it.tag == "comment" || it.tag == "app" || it.tag == "other") out += Region("the picture's ${if (it.tag == "comment") "comment" else "extension"} block", it.start, it.end) }
            DlKind.WEBP -> webp(b)?.first?.forEach { if (it.tag !in WEBP_KEEP) out += Region("the picture's ${it.tag.trim()} block", it.dataStart, it.dataEnd) }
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
        if (end > 0 && end < b.size) regions += Region("data after the end of the picture", end, b.size)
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
        else -> null
    }

    fun cleanName(name: String, kind: DlKind): String = Names.safe(name.replace(Regex("\\.[A-Za-z0-9]{1,6}$"), "") + " (cleaned)" + kind.ext)

    fun cleanCopy(name: String, b: ByteArray): CleanCopy {
        val kind = kindOf(b) ?: return CleanCopy(null, "", null, 0, "only a PNG, JPG, GIF or WebP picture can be cleaned")
        val out = clean(kind, b) ?: return CleanCopy(null, "", kind, 0, "the picture is damaged, so a clean copy could not be made")
        val outName = cleanName(name, kind)
        val v = Quarantine.check(outName, kind.mimes[0], out, true)
        if (v.verdict != Quarantine.CLEAN) return CleanCopy(null, outName, kind, 0, "the cleaned copy still fails the check (${v.reason})")
        if (findings(kind, out).isNotEmpty()) return CleanCopy(null, outName, kind, 0, "the cleaned copy still carries extra data")
        return CleanCopy(out, outName, kind, b.size - out.size, "")
    }
}
