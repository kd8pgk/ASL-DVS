package io.github.kd8pgk.nullbrowser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class DlTest {
    private fun s(text: String): ByteArray = text.toByteArray(Charsets.ISO_8859_1)
    private fun bytes(vararg v: Int): ByteArray = ByteArray(v.size) { v[it].toByte() }
    private fun pad(n: Int, v: Int = 0): ByteArray = ByteArray(n) { v.toByte() }

    private fun pdf(extra: String = ""): ByteArray = s("%PDF-1.4\n<</Type /Page>>\n$extra" + " ".repeat(2000) + "\n%%EOF\n")
    private fun mp3(): ByteArray = bytes(0xff, 0xfb, 0x90, 0x00) + pad(400)
    private fun le32(n: Int): ByteArray = bytes(n and 0xff, (n shr 8) and 0xff, (n shr 16) and 0xff, (n shr 24) and 0xff)
    private fun be32(n: Int): ByteArray = bytes((n shr 24) and 0xff, (n shr 16) and 0xff, (n shr 8) and 0xff, n and 0xff)
    private fun wav(): ByteArray = s("RIFF") + le32(392) + s("WAVE") + pad(388)
    private fun webm(): ByteArray = bytes(0x1a, 0x45, 0xdf, 0xa3) + s("....B.webm") + pad(300)
    private fun mp4(): ByteArray = be32(16) + s("ftyp") + pad(8) + be32(8) + s("moov")
    private fun jpg(): ByteArray = bytes(0xff, 0xd8, 0xff, 0xe0) + pad(300) + bytes(0xff, 0xd9)
    private fun mpeg(): ByteArray = bytes(0, 0, 1, 0xba) + pad(300)
    private fun webp(): ByteArray = s("RIFF") + le32(392) + s("WEBPVP8 ") + pad(384)
    private fun chunk(type: String, body: ByteArray): ByteArray = be32(body.size) + s(type) + body + pad(4)
    private fun pngOf(data: ByteArray): ByteArray = bytes(0x89, 0x50, 0x4e, 0x47, 0x0d, 0x0a, 0x1a, 0x0a) + chunk("IHDR", be32(8) + be32(8) + pad(5)) + chunk("IDAT", data) + chunk("IEND", ByteArray(0))
    private fun png(): ByteArray = pngOf(pad(300, 5))
    private fun gif(): ByteArray = (s("GIF89a") + bytes(4, 0, 4, 0) + pad(109, 1) + bytes(0x3b))

    private fun all(): Map<DlKind, ByteArray> = mapOf(
        DlKind.PDF to pdf(), DlKind.MP3 to mp3(), DlKind.WAV to wav(), DlKind.WEBM to webm(), DlKind.MP4 to mp4(),
        DlKind.JPG to jpg(), DlKind.MPEG to mpeg(), DlKind.WEBP to webp(), DlKind.PNG to png(), DlKind.GIF to gif(),
    )

    @Test
    fun eachAllowedTypePassesItsOwnCheckAndIsNamedByItsFirstBytes() {
        for ((kind, b) in all()) {
            assertTrue(kind.label, DlChecks.check(kind, b, DlChecks.sha256(b)).ok)
            assertEquals(kind.label, kind, DlChecks.kindOfHead(b))
        }
    }

    @Test
    fun aFileOfTheWrongTypeOrChangedAfterTheCheckIsRefused() {
        val j = jpg()
        assertFalse(DlChecks.check(DlKind.PDF, j, DlChecks.sha256(j)).ok)
        assertFalse(DlChecks.check(DlKind.JPG, j, "").ok)
        assertFalse(DlChecks.check(DlKind.JPG, j, DlChecks.sha256(pdf())).ok)
        assertFalse(DlChecks.check(DlKind.JPG, ByteArray(0), "x").ok)
    }

    @Test
    fun hiddenCodeIsRefusedButChanceBytesDeepInAPictureAreNot() {
        val withScript = pdf("<html><script>alert(1)</script>")
        assertFalse(DlChecks.check(DlKind.PDF, withScript, DlChecks.sha256(withScript)).ok)
        val action = pdf("/OpenAction << /S /JavaScript /JS (app.alert(1)) >>")
        assertEquals("it contains a PDF action that runs code", DlChecks.hiddenCodeReason(DlKind.PDF, action))
        val body = pad(2 * 1024 * 1024, 7)
        var i = 100000
        while (i < body.size - 100000) {
            body[i] = 0x23
            body[i + 1] = 0x21
            body[i + 2] = 0x2f
            i += 997
        }
        val big = pngOf(body)
        assertTrue(DlChecks.check(DlKind.PNG, big, DlChecks.sha256(big)).ok)
        val start = s("#!/bin/sh\n") + png()
        assertFalse(DlChecks.check(DlKind.PNG, start, DlChecks.sha256(start)).ok)
        val withScriptInPdf = pdf("#!/bin/sh")
        assertFalse(DlChecks.check(DlKind.PDF, withScriptInPdf, DlChecks.sha256(withScriptInPdf)).ok)
        val elf = bytes(0x7f, 0x45, 0x4c, 0x46) + pad(400)
        assertEquals("it contains a program", DlChecks.hiddenCodeReason(DlKind.MP3, bytes(0xff, 0xfb) + elf))
    }

    @Test
    fun pngNeedsItsSignatureHeaderDataAndAnExactEndAndGifNeedsHeaderSizeAndTrailer() {
        val p = png()
        assertFalse(DlChecks.structureOk(DlKind.PNG, p.copyOf(p.size - 12)).ok)
        assertFalse(DlChecks.structureOk(DlKind.PNG, p + s("trailing")).ok)
        assertFalse(DlChecks.structureOk(DlKind.PNG, pngOf(ByteArray(0)).also { s("XXXX").copyInto(it, 8 + 25 + 4) }).ok)
        assertFalse(DlChecks.structureOk(DlKind.PNG, jpg()).ok)
        val open = gif()
        open[open.size - 1] = 0
        assertFalse(DlChecks.structureOk(DlKind.GIF, open).ok)
        assertFalse(DlChecks.structureOk(DlKind.GIF, png()).ok)
        val cut = webp()
        le32(5000).copyInto(cut, 4)
        assertFalse(DlChecks.structureOk(DlKind.WEBP, cut).ok)
        assertFalse(DlChecks.structureOk(DlKind.WAV, webp()).ok)
    }

    @Test
    fun theTypeOfALinkComesFromItsPathItsHintsOrItsFirstBytesAndMimeAgree() {
        assertEquals(DlKind.PNG, DlChecks.kindOfPath("/a/b.PNG"))
        assertEquals(DlKind.JPG, DlChecks.kindOfPath("/a/b.jpeg?x=1"))
        assertNull(DlChecks.kindOfPath("/a/.pdf"))
        assertNull(DlChecks.kindOfPath("/a/b.zip"))
        assertEquals(DlKind.WEBM, DlChecks.kindOfMime("audio/webm; x=1"))
        assertEquals(DlKind.PNG, DlChecks.kindOfProbe(png(), "image/png"))
        assertEquals(DlKind.PNG, DlChecks.kindOfProbe(png(), "application/octet-stream"))
        assertNull(DlChecks.kindOfProbe(gif(), "image/jpeg"))
        assertNull(DlChecks.kindOfProbe(s("hello world, not a file at all"), "image/jpeg"))
    }

    @Test
    fun savedNamesGetTheRightExtensionAndNeverOverwrite() {
        assertEquals("evil.pdf", DlChecks.safeName("../../evil.exe", DlKind.PDF))
        assertEquals("strip 12.pdf", DlChecks.safeName("strip 12.PDF", DlKind.PDF))
        assertEquals("download.mp3", DlChecks.safeName("", DlKind.MP3))
        assertEquals("a_b_c_.jpg", DlChecks.safeName("a:b*c?.jpg", DlKind.JPG))
        val taken = setOf("a.pdf", "a-2.pdf")
        assertEquals("a-3.pdf", DlChecks.uniqueName("a.pdf") { taken.contains(it) })
        assertEquals("b.pdf", DlChecks.uniqueName("b.pdf") { false })
    }

    @Test
    fun linksWithAHintAreListedAndPlainPageLinksAreNot() {
        val scan = DlList.buildScan(
            listOf(
                DlLink("/files/b.pdf"), DlLink("https://cdn.test/a/song.mp3#x"), DlLink("/files/b.pdf"), DlLink("/files/evil.exe"),
                DlLink("javascript:alert(1)"), DlLink("file:///etc/passwd.pdf"), DlLink("/get?id=1", name = "strip.mp4"),
                DlLink("/blob/aaa", type = "application/pdf"), DlLink("/dl?file=song.mp3&x=1"), DlLink("/dl?id=9"), DlLink("/about.html"),
            ),
            "https://comic.test/strip/5",
        )
        assertEquals(
            listOf("https://cdn.test/a/song.mp3", "https://comic.test/blob/aaa", "https://comic.test/dl?file=song.mp3&x=1", "https://comic.test/files/b.pdf", "https://comic.test/get?id=1"),
            scan.list.map { it.href },
        )
        assertEquals("strip.mp4", scan.list.first { it.href.endsWith("get?id=1") }.name)
        assertEquals("song.mp3", scan.list.first { it.host == "cdn.test" }.name)
        assertEquals(listOf("https://comic.test/dl?id=9"), scan.candidates)
    }

    @Test
    fun extensionlessLinksAreCheckedSiblingHostFirstThenSameHostThenMediaThenOtherSites() {
        val scan = DlList.buildScan(
            listOf(
                DlLink("https://other.test/go/1"), DlLink("https://cdn.comic.test/x/abc", media = true), DlLink("https://cdn.comic.test/f/9"),
                DlLink("/dl?id=42"), DlLink("/about.html"), DlLink("/files/prog.zip"), DlLink("/getit.php"), DlLink("https://www.comic.test/strip#top"),
                DlLink("https://other.test/go/1"), DlLink("mailto:a@b.test"),
            ),
            "https://www.comic.test/strip",
        )
        assertEquals(
            listOf("https://cdn.comic.test/f/9", "https://www.comic.test/dl?id=42", "https://www.comic.test/getit.php", "https://cdn.comic.test/x/abc", "https://other.test/go/1"),
            scan.candidates,
        )
        assertTrue(scan.list.isEmpty())
    }

    @Test
    fun onlyAHundredCandidatesAreCheckedAndTheListStopsAtTwoHundred() {
        val media = DlList.buildScan((0 until 150).map { DlLink("https://c.test/m/$it", media = true) }, "https://x.test/")
        assertEquals(100, media.candidates.size)
        assertEquals(50, media.skipped)
        val many = DlList.buildScan((0 until 300).map { DlLink("/f/" + it.toString().padStart(3, '0') + ".jpg") }, "https://x.test/")
        assertEquals(200, many.list.size)
        assertEquals(300, many.total)
    }

    @Test
    fun theScanResultIsReadFromJson() {
        val json = """{"items":[{"href":"https://a.test/x.pdf","name":"","type":"","media":false},{"href":"/img/abc","media":true},{"nohref":1}],"visited":3}"""
        val links = DlList.parseLinks(json)
        assertEquals(2, links.size)
        assertTrue(links[1].media)
        assertTrue(DlList.parseLinks(null).isEmpty())
        assertTrue(DlList.parseLinks("[1]").isEmpty())
        assertTrue(DlScripts.SCAN_JS.startsWith("(function scanFn"))
    }

    @Test
    fun theQueueRunsOneAtATimeInOrderAndCanCancelAndRemove() {
        val q = DlQueue()
        val e = { n: Int -> DlEntry("https://x.test/$n.pdf", DlKind.PDF, "$n.pdf", "/$n.pdf", "x.test") }
        val added = q.add(listOf(e(1), e(2), e(3)))
        val a = q.takeNext()!!
        assertEquals(added[0].id, a.id)
        assertEquals("downloading", a.state)
        assertFalse(q.remove(a.id))
        assertTrue(q.cancel(added[1].id))
        q.finish(a, true, "1.pdf", "", false)
        assertEquals("done", a.state)
        assertEquals(added[2].id, q.takeNext()!!.id)
        assertNull(q.takeNext())
        q.cancelAll()
        q.clear()
        assertTrue(q.snapshot().isEmpty())
        assertFalse(q.busy())
    }

    @Test
    fun aSignInRefusalCanBeRetried() {
        val q = DlQueue()
        val item = q.add(listOf(DlEntry("https://x.test/a.pdf", DlKind.PDF, "a.pdf", "/a.pdf", "x.test")))[0]
        val got = q.takeNext()!!
        q.finish(got, false, "", "This site asks for a sign-in.", true)
        assertEquals("login", item.state)
        assertEquals("This site asks for a sign-in.", item.reason)
    }
}
