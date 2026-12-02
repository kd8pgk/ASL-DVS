package io.github.kd8pgk.nullreader

import java.nio.charset.Charset

object Mobi {
    const val MAX_TEXT = 64 * 1024 * 1024
    private val IMG = Regex("^kindle:embed:([0-9A-Va-v]{1,6})")

    private fun u16(b: ByteArray, p: Int): Int = ((b[p].toInt() and 0xff) shl 8) or (b[p + 1].toInt() and 0xff)

    private fun u32(b: ByteArray, p: Int): Long =
        (u16(b, p).toLong() shl 16) or u16(b, p + 2).toLong()

    private fun latin(b: ByteArray, from: Int, to: Int): String = String(b, from, to - from, Charsets.ISO_8859_1)

    fun isMobi(buf: ByteArray): Boolean {
        if (buf.size < 86) return false
        val kind = latin(buf, 60, 68)
        return kind == "BOOKMOBI" || kind == "TEXtREAd"
    }

    private fun records(buf: ByteArray): List<ByteArray> {
        val n = u16(buf, 76)
        if (n == 0 || 78 + n * 8 > buf.size) throw BookError("the e-book file is damaged")
        val offs = LongArray(n) { u32(buf, 78 + it * 8) }
        return offs.indices.map { k ->
            val o = offs[k]
            val end = if (k + 1 < n) offs[k + 1] else buf.size.toLong()
            if (o > end || end > buf.size) throw BookError("the e-book file is damaged")
            buf.copyOfRange(o.toInt(), end.toInt())
        }
    }

    fun palmdoc(input: ByteArray, cap: Int = MAX_TEXT): ByteArray {
        var buf = ByteArray(minOf(cap, maxOf(4096, input.size * 8)))
        var o = 0
        var i = 0
        fun ensure(n: Int) {
            if (o + n <= buf.size) return
            if (o + n > cap) throw BookError("the e-book text is too large")
            buf = buf.copyOf(minOf(cap, maxOf(buf.size * 2, o + n)))
        }
        while (i < input.size) {
            val c = input[i++].toInt() and 0xff
            if (c in 1..8) {
                ensure(c)
                var k = 0
                while (k < c && i < input.size) {
                    buf[o++] = input[i++]
                    k++
                }
            } else if (c < 0x80) {
                ensure(1)
                buf[o++] = c.toByte()
            } else if (c >= 0xc0) {
                ensure(2)
                buf[o++] = 0x20
                buf[o++] = (c xor 0x80).toByte()
            } else {
                if (i >= input.size) break
                val x = ((c shl 8) or (input[i++].toInt() and 0xff)) and 0x3fff
                val dist = x shr 3
                val len = (x and 7) + 3
                if (dist == 0 || dist > o) throw BookError("the e-book text is damaged")
                ensure(len)
                for (k in 0 until len) {
                    buf[o] = buf[o - dist]
                    o++
                }
            }
        }
        return buf.copyOf(o)
    }

    private fun trailingEntrySize(data: ByteArray, sizeIn: Int): Int {
        var size = sizeIn
        var bitpos = 0
        var result = 0
        while (size > 0) {
            val v = data[size - 1].toInt() and 0xff
            result = result or ((v and 0x7f) shl bitpos)
            bitpos += 7
            size--
            if ((v and 0x80) != 0 || bitpos >= 28) break
        }
        return result
    }

    fun trailingSize(data: ByteArray, flags: Int): Int {
        var num = 0
        var f = flags shr 1
        while (f != 0) {
            if (f and 1 != 0) num += trailingEntrySize(data, data.size - num)
            f = f shr 1
        }
        if (flags and 1 != 0 && data.size - num - 1 >= 0) num += (data[data.size - num - 1].toInt() and 0x3) + 1
        return minOf(num, data.size)
    }

    fun base32(s: String): Int {
        var n = 0L
        for (ch in s.uppercase()) {
            val d = Character.digit(ch, 32)
            if (d < 0) return -1
            n = n * 32 + d
        }
        return if (n > Int.MAX_VALUE) -1 else n.toInt()
    }

    fun readMobi(buf: ByteArray): Doc {
        if (!isMobi(buf)) throw BookError("this is not a MOBI or AZW3 e-book")
        val recs = records(buf)
        val r0 = recs[0]
        if (r0.size < 16) throw BookError("the e-book file is damaged")
        val compression = u16(r0, 0)
        val textRecords = u16(r0, 8)
        val encryption = u16(r0, 12)
        if (encryption != 0) throw BookError("this e-book is locked with DRM, so it cannot be read")
        if (compression != 1 && compression != 2 && compression != 17480) throw BookError("this e-book uses a compression Null Reader does not know")
        val mobi = r0.size >= 24 && latin(r0, 16, 20) == "MOBI"
        val hlen = if (mobi) u32(r0, 20) else 0L
        val encoding = if (mobi) u32(r0, 28) else 1252L
        val version = if (mobi && r0.size >= 40) u32(r0, 36) else 0L
        var title = ""
        var firstImage = -1L
        var extra = 0
        var fdst = -1L
        if (mobi) {
            val nameOff = u32(r0, 84)
            val nameLen = u32(r0, 88)
            if (nameOff + nameLen <= r0.size && nameLen < 4096) {
                title = String(r0, nameOff.toInt(), nameLen.toInt(), if (encoding == 65001L) Charsets.UTF_8 else Charsets.ISO_8859_1)
            }
            if (r0.size >= 112) firstImage = u32(r0, 108)
            if (hlen >= 0xe4 && r0.size >= 0xf4) extra = u16(r0, 0xf2)
            if (version >= 8 && hlen >= 0xb8 && r0.size >= 0xc4) fdst = u32(r0, 0xc0)
        }
        if (textRecords < 1 || textRecords >= recs.size) throw BookError("the e-book file is damaged")
        var huff: Huffcdic? = null
        if (compression == 17480) {
            val first = if (r0.size >= 120) u32(r0, 112) else 0L
            val count = if (r0.size >= 120) u32(r0, 116) else 0L
            if (first <= 0 || count < 2 || first + count > recs.size) throw BookError("the e-book file is damaged")
            huff = Huffcdic.load(recs[first.toInt()], (1 until count.toInt()).map { recs[first.toInt() + it] })
        }
        val all = java.io.ByteArrayOutputStream()
        var total = 0
        for (k in 1..textRecords) {
            var rec = recs[k]
            if (extra != 0) rec = rec.copyOf(rec.size - trailingSize(rec, extra))
            val plain = when (compression) {
                2 -> palmdoc(rec, MAX_TEXT - total)
                17480 -> huff!!.unpack(rec, MAX_TEXT - total)
                else -> rec
            }
            total += plain.size
            if (total > MAX_TEXT) throw BookError("the e-book text is too large")
            all.write(plain)
        }
        var raw = all.toByteArray()
        if (fdst > 0 && fdst < recs.size) {
            val f = recs[fdst.toInt()]
            if (f.size >= 20 && latin(f, 0, 4) == "FDST") {
                val end = u32(f, 16)
                if (end > 0 && end <= raw.size) raw = raw.copyOf(end.toInt())
            }
        }
        val html = String(raw, if (encoding == 65001L) Charsets.UTF_8 else Charset.forName("windows-1252"))
        val images = Images()
        val image = { src: String, el: Node ->
            var n = -1
            val rec = el.attrs["recindex"]
            if (!rec.isNullOrEmpty()) {
                n = rec.toIntOrNull() ?: -1
            } else {
                val m = IMG.find(src)
                if (m != null) n = base32(m.groupValues[1])
            }
            if (n <= 0 || firstImage < 0 || firstImage == 0xffffffffL) {
                null
            } else {
                val idx = firstImage + n - 1
                if (idx <= 0 || idx >= recs.size) null else images.take(recs[idx.toInt()])
            }
        }
        val blocks = Html.htmlToBlocks(html, image)
        if (blocks.isEmpty()) throw BookError("no text was found in this e-book")
        return Blocks.finish(blocks, title)
    }
}
