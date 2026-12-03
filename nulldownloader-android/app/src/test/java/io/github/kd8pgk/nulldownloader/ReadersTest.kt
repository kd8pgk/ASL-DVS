package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertThrows
import org.junit.Assert.assertTrue
import org.junit.Test

class ReadersTest {
    private val commonsJson = """{"batchcomplete":true,"query":{"pages":[{"ns":6,"title":"File:Harbour at dusk.jpg","pageid":1234567,
"imageinfo":[{"url":"https://upload.wikimedia.org/wikipedia/commons/a/ab/Harbour_at_dusk.jpg","size":2345678,"mime":"image/jpeg",
"extmetadata":{"ObjectName":{"value":"Harbour at dusk"},
"Artist":{"value":"<a href=\"//commons.wikimedia.org/wiki/User:Example\">Example &amp; Friends</a>"},
"LicenseShortName":{"value":"CC BY-SA 4.0"},"LicenseUrl":{"value":"https://creativecommons.org/licenses/by-sa/4.0"}}}]}]}}"""

    private val archiveJson = """{"files":[
{"name":"examplebook_meta.xml","source":"metadata","format":"Metadata","size":"512"},
{"name":"examplebook_files.xml","source":"original","format":"Internet Archive","size":"2048"},
{"name":"__ia_thumb.jpg","source":"original","format":"JPEG Thumb","size":"4096"},
{"name":"Example Book (1907).pdf","source":"original","format":"Text PDF","size":"1048576"},
{"name":"Example Book (1907).pdf","source":"derivative","format":"Image Container PDF","size":"2097152"},
{"name":"Example Book (1907)_djvu.txt","source":"derivative","format":"DjVuTXT","size":"300000"},
{"name":"scans/page 1 #2.jpg","source":"original","format":"JPEG","size":"524288"}],
"metadata":{"identifier":"examplebook","title":"Example <i>Book</i> (1907)","licenseurl":"https://creativecommons.org/publicdomain/mark/1.0/"}}"""

    @Test
    fun commonsFilePagesAreMatchedAndOtherPagesAreNot() {
        val m = Commons.match("https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg")!!
        assertEquals("commons", m.site)
        assertTrue(m.lookup.startsWith("https://commons.wikimedia.org/w/api.php?"))
        assertTrue(m.lookup.contains("titles=File%3AHarbour+at+dusk.jpg"))
        assertEquals("https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg", m.page)
        for (u in listOf(
            "https://commons.wikimedia.org/wiki/Category:Harbours",
            "https://commons.wikimedia.org/wiki/Main_Page",
            "https://commons.wikimedia.org/w/index.php?title=File:x.jpg",
            "https://upload.wikimedia.org/wikipedia/commons/a/ab/Harbour_at_dusk.jpg",
            "http://commons.wikimedia.org/wiki/File:x.jpg",
            "https://commons.wikimedia.example/wiki/File:x.jpg",
        )) assertNull(u, Commons.match(u))
    }

    @Test
    fun commonsAnswerBecomesOneOriginalFileWithItsLicence() {
        val book = Commons.parse(commonsJson, "https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg")
        assertEquals("Harbour at dusk", book.title)
        assertEquals(listOf("Example & Friends"), book.authors)
        assertEquals("CC BY-SA 4.0", book.rights)
        assertEquals("Harbour at dusk.jpg", book.fileName)
        assertEquals(1, book.formats.size)
        assertEquals("original", book.formats[0].key)
        assertEquals("Original file (image/jpeg)", book.formats[0].label)
        assertEquals("https://upload.wikimedia.org/wikipedia/commons/a/ab/Harbour_at_dusk.jpg", book.formats[0].url)
        assertEquals(2345678L, book.formats[0].size)
        assertEquals(".jpg", book.formats[0].ext)
        assertEquals("Harbour at dusk.jpg", Commons.fileName(book))
    }

    @Test
    fun aMissingOrOffSiteCommonsFileIsRefusedOrOffersNoDownload() {
        assertEquals("Wikimedia Commons did not answer with a file record", assertThrows(BookError::class.java) { Commons.parse("not json", "p") }.message)
        val missing = "{\"query\":{\"pages\":[{\"title\":\"File:x.jpg\",\"missing\":true}]}}"
        assertEquals("Wikimedia Commons has no file with that name", assertThrows(BookError::class.java) { Commons.parse(missing, "p") }.message)
        val off = commonsJson.replace("https://upload.wikimedia.org/wikipedia/commons/a/ab/Harbour_at_dusk.jpg", "https://evil.example/x.jpg")
        assertTrue(Commons.parse(off, "p").formats.isEmpty())
        val noLicence = commonsJson.replace("\"LicenseShortName\":{\"value\":\"CC BY-SA 4.0\"},", "")
        assertEquals("Licence not stated on the file page", Commons.parse(noLicence, "p").rights)
    }

    @Test
    fun theCommonsCreditNamesLicenceArtistAndSource() {
        val book = Commons.parse(commonsJson, "https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg")
        val text = Commons.credit(book, book.source)
        assertTrue(text.startsWith("Harbour at dusk\nby Example & Friends\n\nWikimedia Commons\nFile: Harbour at dusk.jpg\n"))
        assertTrue(text.contains("Source: https://commons.wikimedia.org/wiki/File:Harbour%20at%20dusk.jpg\nLicence: CC BY-SA 4.0\n"))
        assertTrue(text.endsWith("\n"))
    }

    @Test
    fun onlyWikimediaHostsGetTheIdentifyingUserAgent() {
        assertEquals(Commons.USER_AGENT, Commons.userAgentFor("https://upload.wikimedia.org/wikipedia/commons/a.jpg", "NullDownloaderMobile"))
        assertEquals(Commons.USER_AGENT, Commons.userAgentFor("https://commons.wikimedia.org/w/api.php", "NullDownloaderMobile"))
        assertEquals("NullDownloaderMobile", Commons.userAgentFor("https://example.org/a.jpg", "NullDownloaderMobile"))
    }

    @Test
    fun archiveItemPagesAreMatchedAndOtherPagesAreNot() {
        val m = Archive.match("https://archive.org/details/examplebook")!!
        assertEquals("examplebook", m.id)
        assertEquals("https://archive.org/metadata/examplebook", m.lookup)
        assertEquals("examplebook", Archive.match("https://www.archive.org/details/examplebook/")!!.id)
        for (u in listOf(
            "https://archive.org/download/examplebook/examplebook.pdf",
            "https://archive.org/details/",
            "https://archive.org/details/a/b",
            "https://archive.org/search?query=x",
            "https://archive.org/details/-bad",
            "http://archive.org/details/examplebook",
            "https://archive.example/details/examplebook",
        )) assertNull(u, Archive.match(u))
    }

    @Test
    fun anItemListsItsOriginalFilesWithTheRestLeftOut() {
        val r = Archive.parse(archiveJson, "examplebook")
        assertEquals(2, r.page.total)
        assertEquals(listOf("Example Book (1907).pdf", "page 1 #2.jpg"), r.page.files.map { it.name })
        assertEquals("https://archive.org/download/examplebook/Example%20Book%20(1907).pdf", r.page.files[0].href)
        assertEquals("pdf", r.page.files[0].ext)
        assertEquals("archive.org", r.page.files[0].host)
        assertEquals("Text PDF · 1024 KB", r.page.files[0].note)
        assertEquals("https://archive.org/download/examplebook/scans/page%201%20%232.jpg", r.page.files[1].href)
        assertEquals("Internet Archive Example Book (1907): 2 original files; licence: https://creativecommons.org/publicdomain/mark/1.0/", r.reason)
    }

    @Test
    fun anItemAnswerThatIsNotAnItemOrHasNoOriginalsIsRefused() {
        assertEquals("Internet Archive did not answer with an item record", assertThrows(BookError::class.java) { Archive.parse("not json", "x") }.message)
        assertEquals("Internet Archive has no item with that identifier", assertThrows(BookError::class.java) { Archive.parse("{}", "x") }.message)
        val none = archiveJson.replace("\"source\":\"original\"", "\"source\":\"derivative\"")
        assertEquals("this Internet Archive item has no original files", assertThrows(BookError::class.java) { Archive.parse(none, "x") }.message)
    }

    @Test
    fun aLookupBecomesAPageOfFilesOrAFailure() {
        val ok = Archive.lookup(Archive.match("https://archive.org/details/examplebook")!!) { _, _ -> Fetched(true, archiveJson, "") }
        assertEquals(DownloadQueue.PAGE, ok.state)
        assertEquals(2, ok.page!!.files.size)
        val gone = Archive.lookup(Archive.match("https://archive.org/details/examplebook")!!) { _, _ -> Fetched(false, null, "HTTP 404") }
        assertEquals(DownloadQueue.FAILED, gone.state)
        assertEquals("Internet Archive has no item with that identifier", gone.reason)
    }
}
