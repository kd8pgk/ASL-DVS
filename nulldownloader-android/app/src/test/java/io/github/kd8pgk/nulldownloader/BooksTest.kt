package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetSocketAddress

class BooksTest {
    private fun fixture(name: String): String = javaClass.classLoader!!.getResource(name)!!.readText(Charsets.UTF_8)

    private val rdf = fixture("gutenberg-1342.rdf")
    private val lvJson = fixture("librivox-52.json")

    @Test
    fun bookPagesOfTheTwoLibrariesAreRecognised() {
        val g = Books.match("https://www.gutenberg.org/ebooks/1342")!!
        assertEquals(Gutenberg.SITE, g.site)
        assertEquals("https://www.gutenberg.org/ebooks/1342.rdf", g.lookup)
        assertEquals("https://www.gutenberg.org/ebooks/1342", g.page)
        assertEquals("https://gutenberg.org/ebooks/84.rdf", Books.match("https://gutenberg.org/ebooks/84/")!!.lookup)
        assertNull("a direct file downloads as a file", Books.match("https://www.gutenberg.org/ebooks/1342.epub.noimages"))
        assertNull(Books.match("https://www.gutenberg.org/ebooks/search/?query=austen"))
        assertNull(Books.match("https://gutenberg.example/ebooks/1"))
        val l = Books.match("https://librivox.org/pride-and-prejudice-by-jane-austen/")!!
        assertEquals(LibriVox.SITE, l.site)
        assertEquals("https://librivox.org/pride-and-prejudice-by-jane-austen/", l.lookup)
        for (u in listOf("https://librivox.org/rss/52", "https://librivox.org/api/feed/audiobooks", "https://librivox.org/", "https://librivox.org/search?q=x", "https://librivox.org/a/b/", "ftp://librivox.org/a-book/")) assertNull(u, Books.match(u))
        assertNull(Links.notAllowed("https://www.gutenberg.org/ebooks/1"))
    }

    @Test
    fun aGutenbergRecordGivesFormatsSmallestFirstFromGutenbergOnly() {
        val p = Gutenberg.parseRdf(rdf, "https://www.gutenberg.org/ebooks/1342.rdf")
        val b = p.book!!
        assertEquals("Pride and Prejudice", b.title)
        assertEquals(listOf("Austen, Jane"), b.authors)
        assertEquals("en", b.language)
        assertEquals("Public domain in the USA.", b.rights)
        assertEquals(1342, b.id)
        assertEquals(listOf("epub-small" to 389742L, "epub3" to 24760780L, "kf8" to 25123456L, "txt" to 763083L), b.formats.map { it.key to it.size })
        assertEquals(listOf(".epub", ".epub", ".azw3", ".txt"), b.formats.map { it.ext })
        assertEquals("Austen, Jane - Pride and Prejudice.epub", Gutenberg.bookName(b, ".epub"))
        assertEquals("not a Project Gutenberg catalogue record", Gutenberg.parseRdf("<html>nope</html>", "https://www.gutenberg.org/").error)
    }

    @Test
    fun theGutenbergCreditFileMatchesTheDesktopOne() {
        val b = Gutenberg.parseRdf(rdf, "https://www.gutenberg.org/ebooks/1342.rdf").book!!
        val c = Gutenberg.credit(b, "https://www.gutenberg.org/ebooks/1342")
        assertTrue(c, c.startsWith("Pride and Prejudice\nby Austen, Jane\n\nProject Gutenberg eBook #1342\nSource: https://www.gutenberg.org/ebooks/1342\nLanguage: en\nRights: Public domain in the USA.\n"))
        assertTrue(c.contains("check the laws of your own country"))
        assertFalse(c.contains("\n\n\n"))
    }

    @Test
    fun aLibriVoxRecordGivesChaptersInOrderAndFilesOnlyFromArchiveOrg() {
        val b = LibriVox.parseApi(lvJson).book!!
        assertEquals("Pride and Prejudice", b.title)
        assertEquals(listOf("Jane Austen"), b.authors)
        assertEquals(41751, b.totalSeconds)
        assertEquals("https://librivox.org/pride-and-prejudice-by-jane-austen/", b.source)
        assertEquals(listOf(Triple(1, "Chapter 01", 601), Triple(2, "Chapter 02", 594)), b.chapters.map { Triple(it.number, it.title, it.seconds) })
        assertEquals(listOf("chapters", "zip"), b.formats.map { it.key })
        assertTrue(Regex("^https://www\\.archive\\.org/download/.*_64kb_mp3\\.zip$").matches(b.formats[1].url))
        assertEquals("Jane Austen - Pride and Prejudice - 01 - Chapter 01.mp3", LibriVox.chapterName(b, b.chapters[0]))
        assertEquals("Jane Austen - Pride and Prejudice.zip", LibriVox.zipName(b))
        assertTrue(LibriVox.credit(b).contains("Read by: Kara Shallenberg"))
        assertEquals("LibriVox has no such book", LibriVox.parseApi("{\"books\":[]}").error)
        assertEquals("LibriVox did not answer with a book record", LibriVox.parseApi("<html>").error)
        assertEquals("https://librivox.org/api/feed/audiobooks/?id=52&format=json&extended=1", LibriVox.api("https://librivox.org", 52))
        assertEquals("11:35:51", Books.clock(b.totalSeconds))
    }

    @Test
    fun theLibriVoxNumberIsFoundOnTheBookPage() {
        assertEquals(52, LibriVox.idFromPage("<a href=\"https://librivox.org/rss/52\">RSS</a>", "https://librivox.org"))
        assertEquals(52, LibriVox.idFromPage("<a href=\"/rss/52\">", "https://librivox.org"))
        assertEquals(0, LibriVox.idFromPage("<a href=\"https://evil.example/rss/52\">", "https://librivox.org"))
        assertEquals(0, LibriVox.idFromPage("<p>no feed</p>", "https://librivox.org"))
    }

    @Test
    fun aLookupAsksOnlyTheLibrarysOwnAddresses() {
        val asked = mutableListOf<String>()
        val g = Books.lookup(Books.match("https://www.gutenberg.org/ebooks/1342")!!) { url, _ ->
            asked += url
            GitHubAnswer(200, rdf)
        }
        assertEquals(DownloadQueue.BOOK, g.state)
        assertEquals("Austen, Jane - Pride and Prejudice", g.name)
        assertEquals("https://www.gutenberg.org/ebooks/1342", g.book!!.source)
        assertEquals(listOf("https://www.gutenberg.org/ebooks/1342.rdf"), asked)
        assertEquals("Project Gutenberg has no book with that number", Books.lookup(Books.match("https://www.gutenberg.org/ebooks/9999999")!!) { _, _ -> GitHubAnswer(404, null) }.reason)
        asked.clear()
        val l = Books.lookup(Books.match("https://librivox.org/pride-and-prejudice-by-jane-austen/")!!) { url, _ ->
            asked += url
            if (url.contains("/api/")) GitHubAnswer(200, lvJson) else GitHubAnswer(200, "<a href=\"https://librivox.org/rss/52\">")
        }
        assertEquals(DownloadQueue.BOOK, l.state)
        assertEquals(listOf("https://librivox.org/pride-and-prejudice-by-jane-austen/", "https://librivox.org/api/feed/audiobooks/?id=52&format=json&extended=1"), asked)
        assertEquals("this LibriVox page is not a book page", Books.lookup(Books.match("https://librivox.org/about-us/")!!) { _, _ -> GitHubAnswer(200, "<p>about</p>") }.reason)
        assertEquals(DownloadQueue.FAILED, Books.lookup(Books.match("https://librivox.org/a-book/")!!) { _, _ -> throw java.io.IOException("x") }.state)
    }

    @Test
    fun aChosenFormatBecomesNamedEntriesWithTheCreditOnTheFirstOnly() {
        val b = LibriVox.parseApi(lvJson).book!!
        val (f, chapters) = Books.entries(b, "chapters", true, "https://librivox.org/x/")!!
        assertEquals("chapters", f.key)
        assertEquals(2, chapters.size)
        assertTrue(chapters[0].credit.startsWith("Pride and Prejudice\nby Jane Austen"))
        assertEquals("", chapters[1].credit)
        assertEquals("www.archive.org", chapters[0].host)
        val (_, zip) = Books.entries(b, "zip", false, "https://librivox.org/x/")!!
        assertEquals(listOf("Jane Austen - Pride and Prejudice.zip"), zip.map { it.name })
        assertEquals("", zip[0].credit)
        assertNull(Books.entries(b, "nope", true, ""))
        val g = Gutenberg.parseRdf(rdf, "https://www.gutenberg.org/ebooks/1342.rdf").book!!
        val (_, one) = Books.entries(g, "txt", true, "https://www.gutenberg.org/ebooks/1342")!!
        assertEquals("Austen, Jane - Pride and Prejudice.txt", one[0].name)
        assertEquals("https://www.gutenberg.org/ebooks/1342.txt.utf-8", one[0].url)
        assertTrue(one[0].credit.contains("Source: https://www.gutenberg.org/ebooks/1342"))
        assertEquals("Austen, Jane - Pride and Prejudice - credit.txt", Books.creditName("Austen, Jane - Pride and Prejudice.epub"))
    }

    @Test
    fun theCreditSurvivesARestartAndABookIsReadAgain() {
        val a = Item(1, "https://www.archive.org/download/p/01.mp3", "www.archive.org", "01.mp3")
        a.fixedName = "01.mp3"
        a.credit = "Title\r\nby X\u0007\n"
        val b = Item(2, "https://librivox.org/a-book/", "librivox.org", "A book")
        b.state = DownloadQueue.BOOK
        b.reason = "LibriVox audiobook"
        val r = QueueStore.decode(QueueStore.encode(listOf(a, b), false))!!
        assertEquals("Title\nby X", r.items[0].credit)
        assertEquals(DownloadQueue.WAITING, r.items[1].state)
        assertEquals("", r.items[1].reason)
        assertEquals("x".repeat(Books.MAX_CREDIT), Books.cleanCredit("x".repeat(Books.MAX_CREDIT + 50)))
    }

    @Test
    fun theQueueAddsABookRightAfterItsRow() {
        val q = DownloadQueue(object : Runner {
            override fun run(item: Item): ItemResult? = null
            override fun abort(item: Item) {}
        })
        q.pauseAll()
        val first = q.add(listOf(Triple("https://librivox.org/a-book/", "librivox.org", "A book"), Triple("https://x.example/z", "x.example", "z")))
        val added = q.addBook(first[0].id, listOf(BookEntry("https://www.archive.org/1.mp3", "www.archive.org", "1.mp3", "credit"), BookEntry("https://www.archive.org/2.mp3", "www.archive.org", "2.mp3", "")))
        assertEquals(listOf("A book", "1.mp3", "2.mp3", "z"), q.items().map { it.name })
        assertEquals("1.mp3", added[0].fixedName)
        assertEquals("credit", added[0].credit)
    }

    @Test
    fun theSmallFetchFollowsRedirectsOnlyWithinTheLibrary() {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            val p = ex.requestURI.path
            when (p) {
                "/a" -> {
                    ex.responseHeaders.add("Location", "/b")
                    ex.sendResponseHeaders(302, -1)
                }
                "/b" -> {
                    val body = "<rdf:RDF>".toByteArray()
                    ex.sendResponseHeaders(200, body.size.toLong())
                    ex.responseBody.write(body)
                }
                "/away" -> {
                    ex.responseHeaders.add("Location", "http://localhost:${server.address.port}/b")
                    ex.sendResponseHeaders(302, -1)
                }
                "/big" -> {
                    val body = ByteArray(5000)
                    ex.sendResponseHeaders(200, body.size.toLong())
                    ex.responseBody.write(body)
                }
                else -> ex.sendResponseHeaders(404, -1)
            }
            ex.close()
        }
        server.start()
        try {
            val base = "http://127.0.0.1:${server.address.port}"
            val ok = Books.get("$base/a", 1000, listOf("127.0.0.1"), "t")
            assertEquals(200, ok.code)
            assertEquals("<rdf:RDF>", ok.body)
            assertEquals(-3, Books.get("$base/away", 1000, listOf("127.0.0.1"), "t").code)
            assertEquals(-2, Books.get("$base/big", 1000, listOf("127.0.0.1"), "t").code)
            assertEquals(404, Books.get("$base/none", 1000, listOf("127.0.0.1"), "t").code)
            assertNotNull(Books.get("$base/a", 1000, listOf("127.0.0.1"), "t").body)
        } finally {
            server.stop(0)
        }
    }
}
