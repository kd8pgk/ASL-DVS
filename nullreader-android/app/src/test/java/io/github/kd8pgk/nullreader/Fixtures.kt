package io.github.kd8pgk.nullreader

import java.io.ByteArrayOutputStream
import java.util.zip.ZipEntry
import java.util.zip.ZipOutputStream

object Fixtures {
    fun zip(vararg files: Pair<String, ByteArray>, stored: Boolean = false): ByteArray {
        val out = ByteArrayOutputStream()
        ZipOutputStream(out).use { z ->
            for ((name, data) in files) {
                val e = ZipEntry(name)
                if (stored) {
                    e.method = ZipEntry.STORED
                    e.size = data.size.toLong()
                    e.compressedSize = data.size.toLong()
                    val crc = java.util.zip.CRC32()
                    crc.update(data)
                    e.crc = crc.value
                }
                z.putNextEntry(e)
                z.write(data)
                z.closeEntry()
            }
        }
        return out.toByteArray()
    }

    fun png(): ByteArray = byteArrayOf(
        0x89.toByte(), 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a, 0, 0, 0, 13, 0x49, 0x48, 0x44, 0x52,
        0, 0, 0, 1, 0, 0, 0, 1, 8, 6, 0, 0, 0, 0x1f, 0x15, 0xc4.toByte(), 0x89.toByte(),
    )

    fun epub(chapters: List<String>, title: String = "A Test Book", extra: List<Pair<String, ByteArray>> = emptyList(), encryption: String? = null): ByteArray {
        val manifest = chapters.indices.joinToString("") { "<item id=\"c$it\" href=\"text/c$it.xhtml\" media-type=\"application/xhtml+xml\"/>" }
        val spine = chapters.indices.joinToString("") { "<itemref idref=\"c$it\"/>" }
        val opf = "<?xml version=\"1.0\"?><package xmlns=\"http://www.idpf.org/2007/opf\"><metadata xmlns:dc=\"http://purl.org/dc/elements/1.1/\"><dc:title>$title</dc:title></metadata><manifest>$manifest</manifest><spine>$spine</spine></package>"
        val container = "<?xml version=\"1.0\"?><container xmlns=\"urn:oasis:names:tc:opendocument:xmlns:container\"><rootfiles><rootfile full-path=\"OEBPS/content.opf\" media-type=\"application/oebps-package+xml\"/></rootfiles></container>"
        val files = ArrayList<Pair<String, ByteArray>>()
        files.add("mimetype" to "application/epub+zip".toByteArray())
        files.add("META-INF/container.xml" to container.toByteArray())
        if (encryption != null) files.add("META-INF/encryption.xml" to encryption.toByteArray())
        files.add("OEBPS/content.opf" to opf.toByteArray())
        chapters.forEachIndexed { i, c -> files.add("OEBPS/text/c$i.xhtml" to "<html><head><title>x</title></head><body>$c</body></html>".toByteArray()) }
        files.addAll(extra)
        return zip(*files.toTypedArray())
    }

    fun palmdocStore(text: ByteArray): ByteArray = text

    fun mobi(html: String, compression: Int = 1, encryption: Int = 0): ByteArray {
        val text = html.toByteArray(Charsets.ISO_8859_1)
        val r0 = ByteArray(16 + 232)
        fun p16(o: Int, v: Int) {
            r0[o] = (v shr 8).toByte()
            r0[o + 1] = v.toByte()
        }
        fun p32(o: Int, v: Long) {
            r0[o] = (v shr 24).toByte()
            r0[o + 1] = (v shr 16).toByte()
            r0[o + 2] = (v shr 8).toByte()
            r0[o + 3] = v.toByte()
        }
        p16(0, compression)
        p16(8, 1)
        p16(10, 4096)
        p16(12, encryption)
        "MOBI".toByteArray().copyInto(r0, 16)
        p32(20, 232)
        p32(28, 1252)
        p32(36, 6)
        p32(108, 0xffffffffL)
        val recs = listOf(r0, text)
        val head = ByteArray(78 + recs.size * 8 + 2)
        "TestBook".toByteArray().copyInto(head, 0)
        "BOOKMOBI".toByteArray().copyInto(head, 60)
        head[76] = 0
        head[77] = recs.size.toByte()
        var off = head.size.toLong()
        for ((i, r) in recs.withIndex()) {
            val o = 78 + i * 8
            head[o] = (off shr 24).toByte()
            head[o + 1] = (off shr 16).toByte()
            head[o + 2] = (off shr 8).toByte()
            head[o + 3] = off.toByte()
            off += r.size
        }
        val out = ByteArrayOutputStream()
        out.write(head)
        for (r in recs) out.write(r)
        return out.toByteArray()
    }
}
