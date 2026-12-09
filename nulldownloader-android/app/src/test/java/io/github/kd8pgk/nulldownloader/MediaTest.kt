package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class MediaTest {
    private fun fixture(name: String): String = javaClass.classLoader!!.getResource(name)!!.readText(Charsets.UTF_8)

    private val iaJson = fixture("archive-item.json")
    private val wcJson = fixture("commons-file.json")
    private val ptJson = fixture("peertube-video.json")
    private val iaMatch = Archive.match("https://archive.org/details/night_of_the_living_dead")!!
    private val ptMatch = PeerTube.match("https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv")!!

    @Test
    fun theThreeSitesAreRecognisedAfterTheLibraries() {
        val ia = Books.match("https://archive.org/details/night_of_the_living_dead")!!
        assertEquals(listOf(Archive.SITE, "night_of_the_living_dead", "https://archive.org/metadata/night_of_the_living_dead", "https://archive.org/details/night_of_the_living_dead", "https://archive.org"), listOf(ia.site, ia.id, ia.lookup, ia.page, ia.base))
        assertEquals(Archive.SITE, Books.match("https://archive.org/details/night_of_the_living_dead/night.mp4")!!.site)
        for (u in listOf("https://archive.org/download/x/y.mp4", "https://archive.org/details/", "https://archive.org/search?query=x", "https://archive.org/details/bad%20id")) assertNull(u, Books.match(u))
        val c = Books.match("https://commons.wikimedia.org/wiki/File:Example_photo.jpg")!!
        assertEquals(Commons.SITE, c.site)
        assertEquals("Example photo.jpg", c.id)
        assertEquals("https://commons.wikimedia.org/w/api.php?action=query&format=json&formatversion=2&prop=imageinfo&iiprop=url%7Csize%7Cmime%7Cextmetadata&iiurlwidth=1280&titles=File%3AExample%20photo.jpg", c.lookup)
        assertEquals("https://commons.wikimedia.org/wiki/File%3AExample_photo.jpg", c.page)
        assertTrue("the mobile site asks the main API", Books.match("https://commons.m.wikimedia.org/wiki/File:A.png")!!.lookup.startsWith("https://commons.wikimedia.org/w/api.php"))
        assertEquals("A.png", Books.match("https://commons.wikimedia.org/w/index.php?title=File:A.png")!!.id)
        for (u in listOf("https://commons.wikimedia.org/wiki/Category:Cats", "https://upload.wikimedia.org/wikipedia/commons/a/a9/Example.jpg", "https://commons.wikimedia.org/wiki/Main_Page")) assertNull(u, Books.match(u))
        val p = Books.match("https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv")!!
        assertEquals(listOf(PeerTube.SITE, "kkGMgK9ZtnKfYAgnEtQxbv", "https://framatube.org/api/v1/videos/kkGMgK9ZtnKfYAgnEtQxbv"), listOf(p.site, p.id, p.lookup))
        assertEquals(listOf("framatube.org"), Books.hostsFor(p))
        assertEquals("9c9de5e8-0a1e-484a-b099-e80766180a6d", Books.match("https://tube.example/videos/watch/9c9de5e8-0a1e-484a-b099-e80766180a6d")!!.id)
        for (u in listOf("https://framatube.org/w/p/kkGMgK9ZtnKfYAgnEtQxbv", "https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv?start=10", "https://framatube.org/w/short", "https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxb0")) assertNull(u, Books.match(u))
        assertEquals("the libraries are still matched first", Gutenberg.SITE, Books.match("https://www.gutenberg.org/ebooks/1342")!!.site)
    }

    @Test
    fun anArchiveRecordGroupsFilesByFormatSmallestFirst() {
        val b = Archive.parseMetadata(iaJson, iaMatch).book!!
        assertEquals("Night of the Living Dead", b.title)
        assertEquals(listOf("George A. Romero"), b.authors)
        assertEquals("night_of_the_living_dead", b.ident)
        assertEquals("http://creativecommons.org/publicdomain/mark/1.0/", b.licence)
        assertEquals(listOf(Triple("f4", "SubRip (original), 2 files", 82000L), Triple("f2", "512Kb MPEG4", 320000000L), Triple("f3", "Ogg Video", 410000000L), Triple("f1", "MPEG2 (original)", 1530000000L)), b.formats.map { Triple(it.key, it.label, it.size) })
        assertEquals(listOf("https://archive.org/download/night_of_the_living_dead/subs/part%201.srt", "https://archive.org/download/night_of_the_living_dead/subs/part%202.srt"), b.formats[0].files.map { it.url })
        assertEquals("https://archive.org/download/night_of_the_living_dead/night_of_the_living_dead_512kb.mp4", b.formats[1].url)
        assertEquals("a group of several files has no single link", "", b.formats[0].url)
        assertEquals("George A. Romero - Night of the Living Dead.mp4", Archive.fileName(b, b.formats[1], b.formats[1].files[0]))
        assertEquals("George A. Romero - Night of the Living Dead - part 2.srt", Archive.fileName(b, b.formats[0], b.formats[0].files[1]))
        val m = Archive.match("https://archive.org/details/x")!!
        assertTrue(Archive.parseMetadata("{\"metadata\":{\"identifier\":\"x\",\"access-restricted-item\":\"true\"},\"files\":[]}", m).error.contains("lending library item"))
        assertTrue(Archive.parseMetadata("{\"metadata\":{\"identifier\":\"x\",\"mediatype\":\"collection\"},\"files\":[]}", m).error.contains("collection"))
        assertTrue(Archive.parseMetadata("{\"is_dark\":true,\"metadata\":{\"identifier\":\"x\"}}", m).error.contains("not available"))
        assertEquals("the Internet Archive has no item with that name", Archive.parseMetadata("{}", m).error)
        assertEquals("the Internet Archive did not answer with an item record", Archive.parseMetadata("<html>", m).error)
        val c = Archive.credit(b)
        assertTrue(c, c.startsWith("Night of the Living Dead\nby George A. Romero\n\nInternet Archive item night_of_the_living_dead\nSource: https://archive.org/details/night_of_the_living_dead\nDate: 1968\nLanguage: eng\nLicence: http://creativecommons.org/publicdomain/mark/1.0/"))
        assertFalse(c.contains("\n\n\n"))
        assertTrue(Media.natural("part 2.srt", "part 10.srt") < 0)
    }

    @Test
    fun aCommonsRecordGivesASmallerCopyAndTheOriginal() {
        val b = Commons.parseApi(wcJson).book!!
        assertEquals("Example photo", b.title)
        assertEquals(listOf("Some One"), b.authors)
        assertEquals("CC BY-SA 4.0", b.licence)
        assertEquals("https://creativecommons.org/licenses/by-sa/4.0", b.licenceUrl)
        assertEquals("Own work", b.creditLine)
        assertTrue(b.attribution)
        assertEquals(listOf(listOf("scaled", "Smaller copy, 1280 × 960", "0", ".jpg"), listOf("original", "Original file, 4000 × 3000, image/jpeg", "3456789", ".jpg")), b.formats.map { listOf(it.key, it.label, it.size.toString(), it.ext) })
        assertEquals("Example photo (smaller).jpg", Commons.fileName(b, b.formats[0]))
        assertEquals("Example photo.jpg", Commons.fileName(b, b.formats[1]))
        val c = Commons.credit(b)
        assertTrue(c, c.contains("by Some One\n\nWikimedia Commons file: Example photo.jpg\nSource: https://commons.wikimedia.org/wiki/File:Example_photo.jpg\nLicence: CC BY-SA 4.0 (https://creativecommons.org/licenses/by-sa/4.0)\nCredit: Own work"))
        assertTrue(c.contains("asks you to credit the author"))
        assertEquals("Wikimedia Commons has no file with that name", Commons.parseApi("{\"query\":{\"pages\":[{\"title\":\"File:Nope.jpg\",\"missing\":true}]}}").error)
        assertEquals("files only from upload.wikimedia.org", 0, Commons.parseApi(wcJson.replace("upload.wikimedia.org", "evil.example")).book!!.formats.size)
    }

    @Test
    fun aPeerTubeRecordGivesOneFilePerResolutionAndRespectsTheOwner() {
        val b = PeerTube.parseVideo(ptJson, ptMatch)!!.book!!
        assertEquals("What is PeerTube?", b.title)
        assertEquals(listOf("Join PeerTube"), b.authors)
        assertEquals("Licence: Attribution", b.rights)
        assertEquals(113, b.totalSeconds)
        assertEquals("https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv", b.source)
        assertEquals("a plain-http file from an https server is left out", listOf(Triple("r360", "360p (MP4)", 8000000L), Triple("r720", "720p (MP4)", 21000000L), Triple("r1080", "1080p (MP4, from the stream)", 45000000L)), b.formats.map { Triple(it.key, it.label, it.size) })
        assertEquals("the download link is preferred", "https://framatube.org/download/streaming-playlists/hls/videos/9c9de5e8-1080-fragmented.mp4", b.formats[2].url)
        assertEquals("Join PeerTube - What is PeerTube_ (360p).mp4", PeerTube.fileName(b, b.formats[0]))
        assertTrue(PeerTube.parseVideo(ptJson.replace("\"downloadEnabled\": true", "\"downloadEnabled\": false").replace("\"downloadEnabled\":true", "\"downloadEnabled\":false"), ptMatch)!!.error.contains("owner of this PeerTube video turned downloads off"))
        assertTrue(PeerTube.parseVideo(ptJson.replace("\"isLive\": false", "\"isLive\": true").replace("\"isLive\":false", "\"isLive\":true"), ptMatch)!!.error.contains("live stream"))
        assertNull("another site with a link of the same shape downloads as usual", PeerTube.parseVideo("<html>not a video</html>", ptMatch))
        assertNull(PeerTube.parseVideo("{\"name\":\"x\"}", ptMatch))
        assertTrue(PeerTube.credit(b).contains("PeerTube video\nSource: https://framatube.org/w/kkGMgK9ZtnKfYAgnEtQxbv\nLanguage: English\nRights: Licence: Attribution"))
    }

    @Test
    fun aLookupAsksOnlyTheSiteAndFallsBackWhenALinkIsNotPeerTube() {
        val asked = mutableListOf<String>()
        val ia = Books.lookup(iaMatch) { url, _ -> asked += url; GitHubAnswer(200, iaJson) }
        assertEquals(DownloadQueue.BOOK, ia.state)
        assertEquals(listOf("https://archive.org/metadata/night_of_the_living_dead"), asked)
        assertEquals("the Internet Archive did not answer (HTTP 500)", Books.lookup(iaMatch) { _, _ -> GitHubAnswer(500, null) }.reason)
        val wc = Books.lookup(Books.match("https://commons.wikimedia.org/wiki/File:Example_photo.jpg")!!) { _, _ -> GitHubAnswer(200, wcJson) }
        assertEquals(DownloadQueue.BOOK, wc.state)
        val pt = Books.lookup(ptMatch) { _, _ -> GitHubAnswer(200, ptJson) }
        assertEquals(DownloadQueue.BOOK, pt.state)
        assertFalse(pt.noSite)
        val other = Books.lookup(ptMatch) { _, _ -> GitHubAnswer(200, "<html></html>") }
        assertEquals(DownloadQueue.WAITING, other.state)
        assertTrue(other.noSite)
        assertTrue(Books.lookup(ptMatch) { _, _ -> GitHubAnswer(404, null) }.noSite)
        assertEquals("this PeerTube video is private or needs a sign-in", Books.lookup(ptMatch) { _, _ -> GitHubAnswer(403, null) }.reason)
        assertEquals("no downloadable file was listed", Books.lookup(iaMatch) { _, _ -> GitHubAnswer(200, "{\"metadata\":{\"identifier\":\"x\"},\"files\":[]}") }.reason)
    }

    @Test
    fun aChosenFormatBecomesNamedEntriesWithTheCreditOnTheFirstOnly() {
        val ia = Archive.parseMetadata(iaJson, iaMatch).book!!
        val (_, subs) = Books.entries(ia, ia.formats[0].key, true, "")!!
        assertEquals(listOf(Triple("George A. Romero - Night of the Living Dead - part 1.srt", "archive.org", true), Triple("George A. Romero - Night of the Living Dead - part 2.srt", "archive.org", false)), subs.map { Triple(it.name, it.host, it.credit.isNotEmpty()) })
        assertTrue(Books.note(ia, ia.formats[0]).contains("each file resumes on its own"))
        val wc = Commons.parseApi(wcJson).book!!
        val (_, one) = Books.entries(wc, "original", false, "")!!
        assertEquals(listOf(Triple("https://upload.wikimedia.org/wikipedia/commons/a/a9/Example_photo.jpg", "Example photo.jpg", "")), one.map { Triple(it.url, it.name, it.credit) })
        val pt = PeerTube.parseVideo(ptJson, ptMatch)!!.book!!
        assertEquals("Join PeerTube - What is PeerTube_ (720p).mp4", Books.entries(pt, "r720", true, "")!!.second[0].name)
        assertEquals(listOf("Internet Archive item", "Wikimedia Commons file", "PeerTube video"), listOf(Archive.SITE, Commons.SITE, PeerTube.SITE).map { Books.siteName(it) })
    }

    @Test
    fun aLinkThatIsNotPeerTubeDownloadsAsAFileAfterTheLookup() {
        val q = DownloadQueue(object : Runner {
            override fun run(item: Item): ItemResult? = if (item.noSite) ItemResult(DownloadQueue.FAILED, "fetched") else ItemResult(DownloadQueue.WAITING, "", noSite = true)
            override fun abort(item: Item) {}
        })
        val added = q.add(listOf(Triple("https://example.com/w/kkGMgK9ZtnKfYAgnEtQxbv", "example.com", "x")))
        val deadline = System.currentTimeMillis() + 5000
        while (q.get(added[0].id)?.state != DownloadQueue.FAILED && System.currentTimeMillis() < deadline) Thread.sleep(20)
        assertEquals("fetched", q.get(added[0].id)!!.reason)
        assertTrue(q.get(added[0].id)!!.noSite)
    }
}
