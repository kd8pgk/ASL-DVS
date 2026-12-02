package io.github.kd8pgk.nullreader

class Huffcdic private constructor(
    private val dict1: LongArray,
    private val mincode: LongArray,
    private val maxcode: LongArray,
    private val phrases: ArrayList<Phrase>,
) {
    class Phrase(var data: ByteArray, var plain: Boolean)

    fun unpack(input: ByteArray, cap: Int): ByteArray {
        val out = java.io.ByteArrayOutputStream()
        unpackInto(input, out, cap, 0)
        return out.toByteArray()
    }

    private fun unpackInto(input: ByteArray, out: java.io.ByteArrayOutputStream, cap: Int, depth: Int) {
        if (depth > MAX_DEPTH) throw BookError("the e-book text is damaged")
        val data = input.copyOf(input.size + 8)
        var bitsleft = input.size.toLong() * 8
        var pos = 0
        var x = q(data, pos)
        var n = 32
        while (true) {
            if (n <= 0) {
                pos += 4
                if (pos + 8 > data.size) break
                x = q(data, pos)
                n += 32
            }
            val code = (x ushr n) and 0xffffffffL
            val entry = dict1[(code ushr 24).toInt()]
            var codelen = (entry and 0x1f).toInt()
            val term = (entry and 0x80L) != 0L
            var max = entry ushr 8
            if (!term) {
                while (codelen < 32 && code < mincode[codelen]) codelen++
                if (codelen > 32) throw BookError("the e-book text is damaged")
                max = maxcode[codelen]
            } else {
                max = ((max + 1) shl (32 - codelen)) - 1
            }
            if (codelen == 0) throw BookError("the e-book text is damaged")
            n -= codelen
            bitsleft -= codelen
            if (bitsleft < 0) break
            val r = ((max - code) ushr (32 - codelen))
            if (r < 0 || r >= phrases.size) throw BookError("the e-book text is damaged")
            val ph = phrases[r.toInt()]
            if (!ph.plain) {
                val sub = java.io.ByteArrayOutputStream()
                unpackInto(ph.data, sub, cap, depth + 1)
                ph.data = sub.toByteArray()
                ph.plain = true
            }
            out.write(ph.data)
            if (out.size() > cap) throw BookError("the e-book text is too large")
        }
    }

    companion object {
        const val MAX_DEPTH = 24
        const val MAX_PHRASES = 1 shl 20

        private fun u32(b: ByteArray, p: Int): Long =
            ((b[p].toLong() and 0xff) shl 24) or ((b[p + 1].toLong() and 0xff) shl 16) or ((b[p + 2].toLong() and 0xff) shl 8) or (b[p + 3].toLong() and 0xff)

        private fun u16(b: ByteArray, p: Int): Int = ((b[p].toInt() and 0xff) shl 8) or (b[p + 1].toInt() and 0xff)

        private fun q(b: ByteArray, p: Int): Long = (u32(b, p) shl 32) or u32(b, p + 4)

        private fun tag(b: ByteArray, text: String): Boolean =
            b.size >= 8 && String(b, 0, 4, Charsets.ISO_8859_1) == text && u32(b, 4) == (if (text == "HUFF") 0x18L else 0x10L)

        fun load(huff: ByteArray, cdics: List<ByteArray>): Huffcdic {
            if (huff.size < 16 || !tag(huff, "HUFF")) throw BookError("the e-book file is damaged")
            val off1 = u32(huff, 8).toInt()
            val off2 = u32(huff, 12).toInt()
            if (off1 < 0 || off2 < 0 || off1 + 256 * 4 > huff.size || off2 + 64 * 4 > huff.size) throw BookError("the e-book file is damaged")
            val dict1 = LongArray(256)
            for (i in 0 until 256) {
                val v = u32(huff, off1 + i * 4)
                val codelen = (v and 0x1f).toInt()
                val term = (v and 0x80L) != 0L
                if (codelen == 0 || (codelen <= 8 && !term)) throw BookError("the e-book file is damaged")
                dict1[i] = v
            }
            val mincode = LongArray(33)
            val maxcode = LongArray(33)
            for (len in 1..32) {
                val mn = u32(huff, off2 + (len - 1) * 8)
                val mx = u32(huff, off2 + (len - 1) * 8 + 4)
                mincode[len] = (mn shl (32 - len)) and 0xffffffffL
                maxcode[len] = (((mx + 1) shl (32 - len)) - 1) and 0xffffffffL
            }
            val phrases = ArrayList<Phrase>()
            for (cdic in cdics) {
                if (cdic.size < 16 || !tag(cdic, "CDIC")) throw BookError("the e-book file is damaged")
                val count = u32(cdic, 8)
                val bits = u32(cdic, 12).toInt()
                if (bits !in 0..16) throw BookError("the e-book file is damaged")
                val n = minOf(1L shl bits, count - phrases.size).toInt()
                if (n < 0 || phrases.size + n > MAX_PHRASES || 16 + n * 2 > cdic.size) throw BookError("the e-book file is damaged")
                for (i in 0 until n) {
                    val off = u16(cdic, 16 + i * 2)
                    if (16 + off + 2 > cdic.size) throw BookError("the e-book file is damaged")
                    val blen = u16(cdic, 16 + off)
                    val len = blen and 0x7fff
                    if (18 + off + len > cdic.size) throw BookError("the e-book file is damaged")
                    phrases.add(Phrase(cdic.copyOfRange(18 + off, 18 + off + len), (blen and 0x8000) != 0))
                }
            }
            return Huffcdic(dict1, mincode, maxcode, phrases)
        }
    }
}
