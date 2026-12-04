package io.github.kd8pgk.nulldownloader

import com.sun.net.httpserver.HttpServer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetSocketAddress
import java.nio.file.Files

class ExpectTest {
    private val hex = "a".repeat(32) + "0123456789".repeat(3) + "ab"

    @Test
    fun aDigestIsFoundInCommonForms() {
        assertEquals(hex, Expect.parse(hex))
        assertEquals(hex, Expect.parse("  ${hex.uppercase()}\n"))
        assertEquals(hex, Expect.parse("sha256:$hex"))
        assertEquals(hex, Expect.parse("$hex  NullDownloaderMobile-0.18.0.apk"))
        assertEquals(hex, Expect.parse("SHA256 (x.apk) = $hex"))
        assertEquals(hex, Expect.parse("$hex $hex"))
    }

    @Test
    fun anythingUnclearIsRefused() {
        assertEquals("", Expect.parse(null))
        assertEquals("", Expect.parse(""))
        assertEquals("", Expect.parse(hex.take(63)))
        assertEquals("", Expect.parse(hex + "ab"))
        assertEquals("", Expect.parse("0".repeat(128)))
        assertEquals("", Expect.parse("$hex ${"b".repeat(64)}"))
        assertEquals("", Expect.parse("z".repeat(64)))
        assertEquals("", Expect.parse(hex + " ".repeat(2000)))
    }

    @Test
    fun gitHubDigestsMustBeSha256() {
        assertEquals(hex, Expect.fromGitHub("sha256:$hex"))
        assertEquals(hex, Expect.fromGitHub("SHA256:${hex.uppercase()}"))
        assertEquals("", Expect.fromGitHub("sha512:$hex"))
        assertEquals("", Expect.fromGitHub("sha256:abc"))
        assertEquals("", Expect.fromGitHub(null))
        assertEquals("", Expect.fromGitHub(12))
    }

    @Test
    fun aMatchKeepsTheVerdictAndAMismatchHoldsTheFile() {
        val v = Verdict(Quarantine.PROGRAM, "program", "it is an Android app (APK)")
        val ok = Expect.judge(v, hex, hex)
        assertEquals(Quarantine.PROGRAM, ok.verdict)
        assertTrue(ok.reason.startsWith("it is an Android app (APK); SHA-256 matches"))
        val bad = Expect.judge(Verdict(Quarantine.CLEAN, "PDF", ""), hex, "b".repeat(64))
        assertEquals(Quarantine.HELD, bad.verdict)
        assertEquals("PDF", bad.label)
        assertTrue(bad.reason.startsWith("SHA-256 does not match"))
        assertTrue(!Offenders.disguised(bad.verdict, bad.reason))
        assertEquals(Quarantine.CLEAN, Expect.judge(Verdict(Quarantine.CLEAN, "PDF", ""), hex, "").verdict)
        assertEquals("", Expect.judge(Verdict(Quarantine.CLEAN, "PDF", ""), hex, "").reason)
    }

    @Test
    fun theReleaseListCarriesThePublishedDigest() {
        val url = "https://github.com/kd8pgk/ASL-DVS/releases/download/android-v1.0.0/A-1.0.0.apk"
        val body = """[{"tag_name":"android-v1.0.0","published_at":"2026-12-01T00:00:00Z","assets":[
            {"name":"A-1.0.0.apk","size":1000,"digest":"sha256:$hex","browser_download_url":"$url"},
            {"name":"B-1.0.0.apk","size":1000,"digest":"md5:zz","browser_download_url":"https://github.com/kd8pgk/ASL-DVS/releases/download/android-v1.0.0/B-1.0.0.apk"}]}]"""
        val assets = GitHub.assetsFrom(body, "kd8pgk", "ASL-DVS")!!
        val files = GitHub.build(assets).page.files
        assertEquals(hex, files.first { it.name == "A-1.0.0.apk" }.digest)
        assertTrue(files.first { it.name == "A-1.0.0.apk" }.note.endsWith("SHA-256 published"))
        assertEquals("", files.first { it.name == "B-1.0.0.apk" }.digest)
    }

    @Test
    fun aDownloadIsCheckedAgainstItsExpectedDigest() {
        val body = "%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n".toByteArray(Charsets.ISO_8859_1)
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            ex.responseHeaders.add("Content-Type", "application/pdf")
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.write(body)
            ex.close()
        }
        server.start()
        val dir = Files.createTempDirectory("ndm-exp").toFile()
        try {
            val d = Downloader(dir, Meter(), { false }, { true }, {}, {}, { it })
            val url = "http://127.0.0.1:${server.address.port}/r.pdf"
            val real = DlChecks.sha256(body)
            val good = Item(1, url, "127.0.0.1", "r.pdf")
            good.expect = real
            val rg = d.run(good)!!
            assertEquals("clean", rg.verdict)
            assertTrue(rg.reason, rg.reason.contains("SHA-256 matches"))
            val bad = Item(2, url, "127.0.0.1", "r.pdf")
            bad.expect = "c".repeat(64)
            val rb = d.run(bad)!!
            assertEquals(DownloadQueue.READY, rb.state)
            assertEquals("held", rb.verdict)
            assertTrue(rb.reason, rb.reason.startsWith("SHA-256 does not match"))
            val none = Item(3, url, "127.0.0.1", "r.pdf")
            val rn = d.run(none)!!
            assertEquals("clean", rn.verdict)
            assertEquals("", rn.reason)
        } finally {
            server.stop(0)
            dir.deleteRecursively()
        }
    }

    @Test
    fun theExpectedDigestSurvivesARestart() {
        val it = Item(5, "https://example.com/a.pdf", "example.com", "a.pdf")
        it.expect = "d".repeat(64)
        val back = QueueStore.decode(QueueStore.encode(listOf(it), false))!!.items.single()
        assertEquals("d".repeat(64), back.expect)
    }
}
