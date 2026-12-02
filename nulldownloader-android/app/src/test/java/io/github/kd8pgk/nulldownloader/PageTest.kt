package io.github.kd8pgk.nulldownloader

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetSocketAddress
import java.nio.file.Files

class PageTest {
    @After
    fun clean() = Signins.clear()

    @Test
    fun onlyAModestHtmlAnswerIsAPage() {
        assertTrue(Page.isPage("text/html; charset=utf-8", 1000))
        assertTrue(Page.isPage("application/xhtml+xml", 10))
        assertFalse(Page.isPage("text/html", 0))
        assertFalse(Page.isPage("text/html", Page.MAX_PAGE_BYTES + 1))
        assertFalse(Page.isPage("application/pdf", 1000))
    }

    @Test
    fun fileLinksAreFoundAndPagesAreCounted() {
        val html = """
            <html><head><base href="/files/"></head><body>
            <!-- <a href="hidden.pdf">x</a> -->
            <script>var a = '<a href="evil.zip">';</script>
            <a href="report.pdf">Report</a>
            <a href='Book%20One.epub#ch1'>Book</a>
            <a href="report.pdf">again</a>
            <a href="about.html">About</a>
            <a href="/contact">Contact</a>
            <a href="getfile?id=3" download>Get</a>
            <a href="javascript:alert(1)">bad</a>
            <a href="https://u:p@other.example/x.zip">pw</a>
            <a href="mailto:a@b">mail</a>
            <img src="https://cdn.example/pic.jpg">
            <video src="clip.webm"></video>
            <a href="https://other.example/song.mp3?x=1&amp;y=2">Song</a>
            <a href="data.weird">odd ext</a>
            <a href="https://a.example/files/">self-ish</a>
            </body></html>
        """.trimIndent()
        val p = Page.filesOn(html, "https://a.example/dir/index.html")
        val hrefs = p.files.map { it.href }
        assertEquals(
            listOf(
                "https://a.example/files/report.pdf",
                "https://a.example/files/Book%20One.epub",
                "https://a.example/files/getfile?id=3",
                "https://cdn.example/pic.jpg",
                "https://a.example/files/clip.webm",
                "https://other.example/song.mp3?x=1&y=2",
                "https://a.example/files/data.weird",
            ),
            hrefs,
        )
        assertEquals("Book One.epub", p.files[1].name)
        assertTrue(p.files[3].media)
        assertFalse(p.files[0].media)
        assertEquals(3, p.others)
        assertEquals(7, p.total)
        assertTrue(hrefs.none { it.contains("hidden") || it.contains("evil") })
    }

    @Test
    fun aLongPageIsCappedButCounted() {
        val html = (1..250).joinToString("") { "<a href=\"f$it.zip\">x</a>" }
        val p = Page.filesOn(html, "https://a.example/")
        assertEquals(Page.MAX_LINKS, p.files.size)
        assertEquals(250, p.total)
    }

    @Test
    fun entitiesAreReadCarefully() {
        assertEquals("a&b<c\"d'e é", Page.unescape("a&amp;b&lt;c&quot;d&#39;e &#xe9;"))
        assertEquals("x", Page.unescape("x&#xd800;"))
        assertEquals("&bogus;", Page.unescape("&bogus;"))
    }

    @Test
    fun signInsAreCheckedHeldAndPruned() {
        assertEquals("Choose Cookie or Authorization.", Signins.clean("X-Token", "a").second)
        assertEquals("Paste the value first.", Signins.clean("Cookie", "  ").second)
        assertEquals("The value must be on one line.", Signins.clean("Cookie", "a=1\nb=2").second)
        assertEquals("That value is too long (8 KB at most).", Signins.clean("Cookie", "a".repeat(9000)).second)
        assertEquals("Cookie" to "sid=1; t=2", Signins.clean("Cookie", "Cookie: sid=1; t=2").first)
        assertEquals("Authorization" to "Bearer abc", Signins.clean("Authorization", "authorization: Bearer abc").first)
        Signins.put(1, "Cookie" to "a=1")
        Signins.put(2, "Cookie" to "b=2")
        Signins.put(3, "Cookie" to "c=3")
        Signins.prune { id -> mapOf(1 to DownloadQueue.LOGIN, 2 to DownloadQueue.READY)[id] }
        assertTrue(Signins.has(1))
        assertFalse(Signins.has(2))
        assertFalse(Signins.has(3))
    }

    @Test
    fun aPageAnswerListsItsFilesAndARefusedSignInIsForgotten() {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        val cookies = mutableListOf<String>()
        server.createContext("/") { ex ->
            cookies += ex.requestHeaders.getFirst("Cookie") ?: ""
            if (ex.requestURI.path == "/locked") {
                ex.sendResponseHeaders(403, -1)
            } else {
                val body = "<a href=\"a.pdf\">a</a><a href=\"b.html\">b</a>".toByteArray()
                ex.responseHeaders.add("Content-Type", "text/html; charset=utf-8")
                ex.sendResponseHeaders(200, body.size.toLong())
                ex.responseBody.write(body)
            }
            ex.close()
        }
        server.start()
        val dir = Files.createTempDirectory("ndm-page").toFile()
        try {
            val base = "http://127.0.0.1:${server.address.port}"
            Signins.put(2, "Cookie" to "sid=no")
            val d = Downloader(dir, Meter(), { false }, { true }, {}, {}, secretOf = { Signins.get(it.id) }, refused = { Signins.drop(it.id) })
            val page = Item(1, "$base/list", "127.0.0.1", "list")
            val r = d.run(page)!!
            assertEquals(DownloadQueue.PAGE, r.state)
            assertEquals(listOf("$base/a.pdf"), r.page!!.files.map { it.href })
            assertEquals(1, r.page!!.others)
            assertFalse(d.partOf(page).exists())
            page.asFile = true
            val again = d.run(page)!!
            assertEquals(DownloadQueue.READY, again.state)
            assertNull(again.page)
            val locked = Item(2, "$base/locked", "127.0.0.1", "locked")
            val rl = d.run(locked)!!
            assertEquals(DownloadQueue.LOGIN, rl.state)
            assertTrue(rl.reason.contains("not accepted"))
            assertFalse(Signins.has(2))
            assertEquals("sid=no", cookies.last())
        } finally {
            server.stop(0)
            dir.deleteRecursively()
        }
    }

    @Test
    fun aPageIsNotKeptAcrossARestart() {
        val it = Item(4, "https://a.example/list", "a.example", "list")
        it.state = DownloadQueue.PAGE
        it.reason = "a web page"
        val other = Item(5, "https://a.example/f", "a.example", "f")
        other.asFile = true
        val r = QueueStore.decode(QueueStore.encode(listOf(it, other), false))!!
        assertEquals(DownloadQueue.WAITING, r.items[0].state)
        assertEquals("", r.items[0].reason)
        assertTrue(r.items[1].asFile)
        assertFalse(QueueStore.encode(listOf(it), false).contains("sid"))
    }
}
