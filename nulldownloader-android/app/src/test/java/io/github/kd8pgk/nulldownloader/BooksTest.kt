package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class BooksTest {
    private val rdf = """<?xml version="1.0" encoding="utf-8"?>
<rdf:RDF xmlns:rdf="http://www.w3.org/1999/02/22-rdf-syntax-ns#" xmlns:dcterms="http://purl.org/dc/terms/" xmlns:pgterms="http://www.gutenberg.org/2009/pgterms/">
<pgterms:ebook rdf:about="ebooks/1342">
<dcterms:title>Pride and Prejudice</dcterms:title>
<dcterms:creator><pgterms:agent rdf:about="2"><pgterms:name>Austen, Jane</pgterms:name></pgterms:agent></dcterms:creator>
<dcterms:language><rdf:Description rdf:nodeID="N1"><rdf:value>en</rdf:value></rdf:Description></dcterms:language>
<dcterms:rights>Public domain in the USA.</dcterms:rights>
<pgterms:file rdf:about="https://www.gutenberg.org/ebooks/1342.html.images"><dcterms:extent>2000000</dcterms:extent></pgterms:file>
<pgterms:file rdf:about="https://www.gutenberg.org/ebooks/1342.txt.utf-8"><dcterms:extent>720000</dcterms:extent></pgterms:file>
<pgterms:file rdf:about="https://www.gutenberg.org/ebooks/1342.epub.noimages"><dcterms:extent>312000</dcterms:extent></pgterms:file>
<pgterms:file rdf:about="https://www.gutenberg.org/ebooks/1342.epub.noimages"><dcterms:extent>1</dcterms:extent></pgterms:file>
<pgterms:file rdf:about="https://example.com/1342.txt.utf-8"><dcterms:extent>5</dcterms:extent></pgterms:file>
</pgterms:ebook>
</rdf:RDF>"""

    private val api = """{"books":[{"id":"1342","title":"Pride and Prejudice","language":"English",
"url_librivox":"https://librivox.org/pride-and-prejudice-by-jane-austen/",
"url_zip_file":"https://archive.org/compress/pride_and_prejudice_librivox/formats=64KBPS%20MP3&file=/pride_and_prejudice_librivox.zip",
"authors":[{"first_name":"Jane","last_name":"Austen"}],
"sections":[
{"section_number":"2","title":"Chapter 2","listen_url":"https://archive.org/download/pap/pap_02.mp3","readers":[{"display_name":"Bob"}]},
{"section_number":"1","title":"Chapter 1","listen_url":"https://archive.org/download/pap/pap_01.mp3","readers":[{"display_name":"Alice"},{"display_name":"Bob"}]},
{"section_number":"3","title":"Chapter 3","listen_url":"https://evil.example/x.mp3","readers":[]}
]}]}"""

    @Test
    fun gutenbergBookPagesAreMatched() {
        val m = Gutenberg.match("https://www.gutenberg.org/ebooks/1342")!!
        assertEquals("gutenberg", m.site)
        assertEquals("https://www.gutenberg.org/ebooks/1342.rdf", m.lookup)
        assertEquals("https://www.gutenberg.org/ebooks/1342", m.page)
        assertEquals("https://gutenberg.org/ebooks/1342", Gutenberg.match("https://gutenberg.org/ebooks/1342/")!!.page)
        for (u in listOf("https://www.gutenberg.org/files/1342/", "https://example.org/ebooks/1", "https://www.gutenberg.org/ebooks/12345678", "http://www.gutenberg.org/ebooks/x")) {
            assertNull(u, Gutenberg.match(u))
        }
    }

    @Test
    fun librivoxBookPagesAreMatched() {
        val m = LibriVox.match("https://librivox.org/pride-and-prejudice-by-jane-austen/")!!
        assertEquals("librivox", m.site)
        assertEquals("https://librivox.org", m.base)
        assertEquals("https://librivox.org/pride-and-prejudice-by-jane-austen/", m.page)
        for (u in listOf("https://librivox.org/api/", "https://librivox.org/author/", "https://librivox.org/a/b/", "https://example.org/some-book/", "https://librivox.org/")) {
            assertNull(u, LibriVox.match(u))
        }
    }

    @Test
    fun booksAreMatchedByEitherSite() {
        assertEquals("gutenberg", Books.match("https://www.gutenberg.org/ebooks/1342")!!.site)
        assertEquals("librivox", Books.match("https://librivox.org/pride-and-prejudice-by-jane-austen/")!!.site)
        assertNull(Books.match("https://github.com/kd8pgk"))
    }

    @Test
    fun entitiesAndSpacesAreCleaned() {
        assertEquals("Tom & Jerry — ☺ &bogus;", Gutenberg.decode("Tom &amp; Jerry &#8212; &#x263A; &bogus;"))
        assertEquals("a b", Gutenberg.decode("  a\u0001\n\tb  "))
    }

    @Test
    fun rdfCatalogueListsTheWantedFormatsOnly() {
        val book = Gutenberg.parseRdf(rdf, "https://www.gutenberg.org/ebooks/1342.rdf", "https://www.gutenberg.org/ebooks/1342")
        assertEquals(1342, book.id)
        assertEquals("Pride and Prejudice", book.title)
        assertEquals(listOf("Austen, Jane"), book.authors)
        assertEquals("en", book.language)
        assertEquals("Public domain in the USA.", book.rights)
        assertEquals(listOf("epub-small", "txt", "html"), book.formats.map { it.key })
        assertEquals(312000L, book.formats[0].size)
        assertEquals("https://www.gutenberg.org/ebooks/1342.txt.utf-8", book.formats[1].url)
        assertEquals(".txt", book.formats[1].ext)
    }

    @Test
    fun aNonCatalogueAnswerIsRefused() {
        val e = assertThrows(BookError::class.java) { Gutenberg.parseRdf("<html></html>", "https://www.gutenberg.org/ebooks/1.rdf", "") }
        assertEquals("not a Project Gutenberg catalogue record", e.message)
        val none = assertThrows(BookError::class.java) { Gutenberg.parseRdf("<rdf:RDF xmlns:rdf=\"x\"></rdf:RDF>", "https://www.gutenberg.org/ebooks/1.rdf", "") }
        assertEquals("the catalogue record has no book", none.message)
    }

    @Test
    fun gutenbergFileNamesAndCreditAreMade() {
        val book = Gutenberg.parseRdf(rdf, "https://www.gutenberg.org/ebooks/1342.rdf", "https://www.gutenberg.org/ebooks/1342")
        assertEquals("Austen, Jane - Pride and Prejudice.epub", Gutenberg.bookName(book, ".epub"))
        val credit = Gutenberg.credit(book, "https://www.gutenberg.org/ebooks/1342")
        assertTrue(credit.startsWith("Pride and Prejudice\nby Austen, Jane\n\nProject Gutenberg eBook #1342\n"))
        assertTrue(credit.contains("Source: https://www.gutenberg.org/ebooks/1342\n"))
        assertTrue(credit.contains("Language: en\n"))
        assertTrue(credit.contains("Rights: Public domain in the USA.\n"))
        assertFalse(credit.contains("\n\n\n"))
        assertTrue(credit.endsWith("\n"))
    }

    @Test
    fun librivoxPageNamesItsCatalogueRecord() {
        val html = """<link rel="alternate" href="https://librivox.org/rss/12345" />"""
        assertEquals(12345, LibriVox.idFromPage(html, "https://librivox.org"))
        assertEquals(777, LibriVox.idFromPage("<a href=\"/rss/777\">feed</a>", "https://librivox.org"))
        assertEquals(0, LibriVox.idFromPage("<p>no feed here</p>", "https://librivox.org"))
        assertEquals("https://librivox.org/api/feed/audiobooks/?id=12&format=json&extended=1", LibriVox.api("https://librivox.org", 12))
    }

    @Test
    fun librivoxCatalogueListsChaptersInOrderAndTheZip() {
        val book = LibriVox.parseApi(api, "https://librivox.org/pride-and-prejudice-by-jane-austen/")
        assertEquals(1342, book.id)
        assertEquals(listOf("Jane Austen"), book.authors)
        assertEquals(listOf("chapters", "zip"), book.formats.map { it.key })
        assertEquals(listOf(1, 2), book.chapters.map { it.number })
        assertEquals(listOf("Alice", "Bob"), book.chapters[0].readers)
        assertEquals("https://librivox.org/pride-and-prejudice-by-jane-austen/", book.source)
        assertEquals("Jane Austen - Pride and Prejudice - 01 - Chapter 1.mp3", LibriVox.chapterName(book, book.chapters[0]))
        assertEquals("Jane Austen - Pride and Prejudice.zip", LibriVox.zipName(book))
        val credit = LibriVox.credit(book)
        assertTrue(credit.contains("LibriVox recording #1342\n"))
        assertTrue(credit.contains("Read by: Alice, Bob\n"))
    }

    @Test
    fun librivoxAnswersThatAreNotBooksAreRefused() {
        assertThrows(BookError::class.java) { LibriVox.parseApi("not json", "") }
        val e = assertThrows(BookError::class.java) { LibriVox.parseApi("{\"books\":[]}", "") }
        assertEquals("LibriVox has no such book", e.message)
    }

    @Test
    fun aLookupBecomesAQueueableBookOrAFailure() {
        val link = Gutenberg.match("https://www.gutenberg.org/ebooks/1342")!!
        val ok = Books.lookup(link) { _, _ -> Fetched(true, rdf, "") }
        assertEquals(DownloadQueue.BOOK, ok.state)
        assertEquals("Austen, Jane - Pride and Prejudice", ok.name)
        assertEquals(3, ok.book!!.formats.size)
        val gone = Books.lookup(link) { _, _ -> Fetched(false, null, "HTTP 404") }
        assertEquals(DownloadQueue.FAILED, gone.state)
        assertEquals("Project Gutenberg has no book with that number", gone.reason)
        val lv = Books.lookup(LibriVox.match("https://librivox.org/pride-and-prejudice-by-jane-austen/")!!) { url, _ ->
            if (url.endsWith("/")) Fetched(true, "<a href=\"/rss/1342\">", "") else Fetched(true, api, "")
        }
        assertEquals(DownloadQueue.BOOK, lv.state)
        assertEquals("Jane Austen - Pride and Prejudice", lv.name)
    }
}
