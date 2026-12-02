package io.github.kd8pgk.nullreader

import java.util.zip.DataFormatException
import java.util.zip.Inflater

class BookError(message: String) : Exception(message)

class ZipArchive private constructor(private val buf: ByteArray, private val entries: LinkedHashMap<String, Entry>) {
    class Entry(val name: String, val flags: Int, val method: Int, val csize: Long, val size: Long, val local: Long)

    private var used = 0L

    fun names(): List<String> = entries.keys.toList()

    fun has(name: String): Boolean = entries.containsKey(cleanName(name))

    fun size(name: String): Long = entries[cleanName(name)]?.size ?: 0L

    fun read(name: String, cap: Long = MAX_ENTRY_BYTES): ByteArray? {
        val e = entries[cleanName(name)] ?: return null
        if (e.flags and 1 != 0) throw BookError("the archive is encrypted")
        if (e.size > cap || e.size > MAX_ENTRY_BYTES) throw BookError("${e.name} is too large")
        if (used + e.size > MAX_TOTAL_BYTES) throw BookError("the archive unpacks to too much data")
        val h = e.local
        if (h + 30 > buf.size || u32(buf, h.toInt()) != 0x04034b50L) throw BookError("the zip file is damaged")
        val start = h + 30 + u16(buf, h.toInt() + 26) + u16(buf, h.toInt() + 28)
        if (start + e.csize > buf.size) throw BookError("the zip file is cut short")
        val out: ByteArray
        when (e.method) {
            0 -> {
                if (e.csize != e.size) throw BookError("${e.name} is damaged")
                out = buf.copyOfRange(start.toInt(), (start + e.csize).toInt())
            }
            8 -> {
                val inf = Inflater(true)
                try {
                    inf.setInput(buf, start.toInt(), e.csize.toInt())
                    out = ByteArray(e.size.toInt())
                    var n = 0
                    while (n < out.size) {
                        val got = inf.inflate(out, n, out.size - n)
                        if (got == 0 && (inf.finished() || inf.needsInput() || inf.needsDictionary())) break
                        n += got
                    }
                    if (n != out.size) throw BookError("${e.name} is damaged")
                } catch (x: DataFormatException) {
                    throw BookError("${e.name} could not be unpacked")
                } finally {
                    inf.end()
                }
            }
            else -> throw BookError("${e.name} uses a packing method that is not read")
        }
        used += out.size
        return out
    }

    fun text(name: String, cap: Long = MAX_ENTRY_BYTES): String? {
        val b = read(name, cap) ?: return null
        return String(b, Charsets.UTF_8).removePrefix("\uFEFF")
    }

    companion object {
        const val MAX_ENTRIES = 20000
        const val MAX_ENTRY_BYTES = 64L * 1024 * 1024
        const val MAX_TOTAL_BYTES = 256L * 1024 * 1024

        private fun u16(b: ByteArray, p: Int): Int = (b[p].toInt() and 0xff) or ((b[p + 1].toInt() and 0xff) shl 8)

        private fun u32(b: ByteArray, p: Int): Long =
            (u16(b, p).toLong()) or (u16(b, p + 2).toLong() shl 16)

        fun isZip(buf: ByteArray): Boolean = buf.size >= 4 && u32(buf, 0) == 0x04034b50L

        fun cleanName(name: String): String {
            var s = name.replace('\\', '/')
            while (s.startsWith("./")) s = s.substring(2)
            return s.trimStart('/')
        }

        private fun findEnd(buf: ByteArray): Int {
            val stop = maxOf(0, buf.size - 65557)
            var i = buf.size - 22
            while (i >= stop) {
                if (u32(buf, i) == 0x06054b50L) return i
                i--
            }
            return -1
        }

        private fun decodeName(raw: ByteArray, utf8: Boolean): String {
            if (utf8) return String(raw, Charsets.UTF_8)
            return try {
                Charsets.UTF_8.newDecoder()
                    .onMalformedInput(java.nio.charset.CodingErrorAction.REPORT)
                    .onUnmappableCharacter(java.nio.charset.CodingErrorAction.REPORT)
                    .decode(java.nio.ByteBuffer.wrap(raw)).toString()
            } catch (_: java.nio.charset.CharacterCodingException) {
                String(raw, Charsets.ISO_8859_1)
            }
        }

        fun open(buf: ByteArray): ZipArchive {
            if (buf.size < 22 || u32(buf, 0) != 0x04034b50L) throw BookError("not a zip file")
            val end = findEnd(buf)
            if (end < 0) throw BookError("the zip file is cut short")
            val count = u16(buf, end + 10)
            val cdSize = u32(buf, end + 12)
            val cdOffset = u32(buf, end + 16)
            if (count == 0xffff || cdOffset == 0xffffffffL) throw BookError("large (zip64) archives are not read")
            if (count > MAX_ENTRIES) throw BookError("the archive has too many files")
            if (cdOffset + cdSize > buf.size) throw BookError("the zip file is damaged")
            val entries = LinkedHashMap<String, Entry>()
            var p = cdOffset.toInt()
            for (n in 0 until count) {
                if (p + 46 > buf.size || u32(buf, p) != 0x02014b50L) throw BookError("the zip file is damaged")
                val flags = u16(buf, p + 8)
                val method = u16(buf, p + 10)
                val csize = u32(buf, p + 20)
                val size = u32(buf, p + 24)
                val nlen = u16(buf, p + 28)
                val xlen = u16(buf, p + 30)
                val clen = u16(buf, p + 32)
                val local = u32(buf, p + 42)
                if (p + 46 + nlen > buf.size) throw BookError("the zip file is damaged")
                val name = cleanName(decodeName(buf.copyOfRange(p + 46, p + 46 + nlen), flags and 0x800 != 0))
                p += 46 + nlen + xlen + clen
                if (name.isEmpty() || name.endsWith("/")) continue
                if (!entries.containsKey(name)) entries[name] = Entry(name, flags, method, csize, size, local)
            }
            return ZipArchive(buf, entries)
        }
    }
}
