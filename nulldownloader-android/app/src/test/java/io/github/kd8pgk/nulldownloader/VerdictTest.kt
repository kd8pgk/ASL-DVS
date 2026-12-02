package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class VerdictTest {
    private fun pdf() = "%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n".toByteArray(Charsets.ISO_8859_1)
    private fun elf() = byteArrayOf(0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0) + ByteArray(200)
    private fun pe() = ByteArray(512).also { b -> b[0] = 'M'.code.toByte(); b[1] = 'Z'.code.toByte(); b[0x3c] = 0x80.toByte(); "PE\u0000\u0000".forEachIndexed { i, c -> b[0x80 + i] = c.code.toByte() } }
    private fun zip(vararg names: String) = byteArrayOf(0x50, 0x4b, 0x03, 0x04) + ByteArray(26) + names.joinToString("").toByteArray() + ByteArray(200)

    @Test
    fun aRealPdfIsClean() {
        val v = Quarantine.check("report.pdf", "application/pdf", pdf(), true)
        assertEquals(Quarantine.CLEAN, v.verdict)
        assertEquals("PDF", v.label)
    }

    @Test
    fun programsDressedAsFilesAreHeld() {
        val v = Quarantine.check("report.pdf", "", elf(), true)
        assertEquals(Quarantine.HELD, v.verdict)
        assertTrue(v.reason.contains("named like a PDF but it is a Linux or Android program"))
        assertEquals(Quarantine.HELD, Quarantine.check("song.mp3", "", pe(), true).verdict)
        assertEquals(Quarantine.HELD, Quarantine.check("book.epub", "", elf(), true).verdict)
        assertEquals(Quarantine.HELD, Quarantine.check("photos.zip", "", zip("AndroidManifest.xml"), true).verdict)
    }

    @Test
    fun programsNamedAsProgramsNeedASecondTap() {
        val apk = Quarantine.check("app.apk", "", zip("AndroidManifest.xml", "classes.dex"), true)
        assertEquals(Quarantine.PROGRAM, apk.verdict)
        assertTrue(apk.reason.contains("Android app (APK)"))
        assertEquals(Quarantine.PROGRAM, Quarantine.check("setup.exe", "", pe(), true).verdict)
        assertEquals(Quarantine.PROGRAM, Quarantine.check("install.sh", "", "#!/bin/sh\necho hi\n".toByteArray(), true).verdict)
        assertEquals(Quarantine.PROGRAM, Quarantine.check("tool", "", elf(), true).verdict)
    }

    @Test
    fun mismatchesEicarAndEmptyFilesAreHeld() {
        val png = Quarantine.check("photo.png", "", pdf(), true)
        assertEquals(Quarantine.HELD, png.verdict)
        assertTrue(png.reason.contains("first bytes are a PDF"))
        val eicar = "X5O!P%@AP[4\\PZX54(P^)7CC)7}\$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!\$H+H*".toByteArray(Charsets.ISO_8859_1)
        assertTrue(Quarantine.check("notes.txt", "", eicar, true).reason.contains("EICAR"))
        assertEquals(Quarantine.HELD, Quarantine.check("x", "", ByteArray(0), true).verdict)
    }

    @Test
    fun anyOtherFileIsLabelledFromItsFirstBytes() {
        assertEquals("ZIP", Quarantine.check("a.zip", "", zip("readme.txt"), true).label)
        val epub = byteArrayOf(0x50, 0x4b, 0x03, 0x04) + ByteArray(26) + "mimetypeapplication/epub+zip".toByteArray() + ByteArray(100)
        assertEquals("EPUB", Quarantine.check("book.epub", "", epub, true).label)
        assertEquals("text", Quarantine.check("readme", "", "plain text here".toByteArray(), true).label)
        assertEquals("other", Quarantine.check("blob", "", byteArrayOf(1, 0, 2, 0, 3, 0, 4, 0, 5, 0, 6, 0, 7), true).label)
        val part = Quarantine.check("a.pdf", "", pdf().copyOfRange(0, 40), false)
        assertEquals(Quarantine.CLEAN, part.verdict)
        assertTrue(part.reason.contains("only its start"))
    }
}
