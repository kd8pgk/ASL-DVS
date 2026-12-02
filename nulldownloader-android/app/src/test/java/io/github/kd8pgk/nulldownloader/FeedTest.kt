package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.net.InetSocketAddress
import java.nio.file.Files

class FeedTest {
    private val rss = """<?xml version="1.0" encoding="UTF-8"?>
<!-- a comment -->
<rss version="2.0" xmlns:itunes="http://www.itunes.com/dtds/podcast-1.0.dtd" xmlns:media="http://search.yahoo.com/mrss/">
<channel>
<title><![CDATA[Ham & <b>Eggs</b> Show]]></title>
<item><title>Episode One &amp; Two</title><guid>ep-1</guid><pubDate>Mon, 01 Jan 2024 10:00:00 GMT</pubDate>
<enclosure url="https://cdn.example/ep1.mp3" length="12345" type="audio/mpeg"/><itunes:duration>1:02:03</itunes:duration></item>
<item><title>No file</title><guid>ep-x</guid></item>
<item><title>Third</title><guid>ep-3</guid><pubDate>15 Mar 2024</pubDate>
<media:content url="/media/three?id=3" type="audio/mp4" filesize="99"/><itunes:duration>754</itunes:duration></item>
<item><title>Dup</title><guid>ep-1</guid><enclosure url="https://cdn.example/dup.mp3" type="audio/mpeg"/></item>
<item><title>Bad link</title><guid>ep-4</guid><enclosure url="javascript:alert(1)" type="audio/mpeg"/></item>
<item><title>Second</title><guid>ep-2</guid><pubDate>2024-02-10T08:00:00Z</pubDate><enclosure url='https://cdn.example/two.ogg' type='audio/ogg'/></item>
</channel></rss>"""

    @Test
    fun anRssFeedIsReadAsText() {
        val f = Feed.parse(rss, "https://show.example/feed.xml")
        assertEquals("Ham & Eggs Show", f.title)
        assertEquals(listOf("ep-3", "ep-2", "ep-1"), f.episodes.map { it.key })
        assertEquals(4, f.total)
        val one = f.episodes.first { it.key == "ep-1" }
        assertEquals("Episode One & Two", one.title)
        assertEquals("2024-01-01", one.date)
        assertEquals(3723, one.duration)
        assertEquals(12345L, one.size)
        val three = f.episodes.first { it.key == "ep-3" }
        assertEquals("https://show.example/media/three?id=3", three.url)
        assertEquals("2024-03-15", three.date)
        assertEquals(754, three.duration)
        assertEquals("2024-02-10", f.episodes[1].date)
    }

    @Test
    fun anAtomFeedIsReadToo() {
        val atom = """<feed xmlns="http://www.w3.org/2005/Atom"><title>Talks</title>
<entry><id>tag:a,1</id><title>Talk A</title><updated>2023-05-06T01:02:03+02:00</updated>
<link rel="alternate" href="https://a.example/a"/><link rel="enclosure" href="https://a.example/a.webm" type="video/webm" length="10"/></entry>
<entry><id>tag:a,2</id><title>No enclosure</title><link href="https://a.example/b"/></entry></feed>"""
        val f = Feed.parse(atom, "https://a.example/atom")
        assertEquals("Talks", f.title)
        assertEquals(1, f.episodes.size)
        assertEquals("https://a.example/a.webm", f.episodes[0].url)
        assertEquals("2023-05-05", f.episodes[0].date)
    }

    @Test
    fun onlyAFeedRootLooksLikeAFeed() {
        assertTrue(Feed.looksLikeFeed("application/rss+xml", rss))
        assertTrue(Feed.looksLikeFeed("", "﻿<feed xmlns='x'>"))
        assertTrue(Feed.looksLikeFeed("text/html", "<rss>"))
        assertFalse(Feed.looksLikeFeed("text/html", "<html><rss>"))
        assertFalse(Feed.looksLikeFeed("audio/mpeg", "<rss>"))
        assertFalse(Feed.looksLikeFeed("text/xml", "<?xml version='1.0'?><svg>"))
    }

    @Test
    fun entitiesAreNotExpandedFromTheFeed() {
        assertEquals("a &ent; b", Feed.decode("a &ent; b"))
        assertEquals("x y", Feed.decode("x\u0001\ny"))
        assertEquals("", Feed.parseDate("1066-10-14"))
        assertEquals("", Feed.parseDate("someday"))
        assertEquals(0, Feed.parseDuration("soon"))
        assertEquals(90, Feed.parseDuration("1:30"))
    }

    @Test
    fun episodesGetTidyNames() {
        val e = Episode("k", "Part 1: The \"Start\"?", "2024-01-01", "https://cdn.example/x/ep%201.MP3?t=1", "audio/mpeg", 0, 0)
        assertEquals(".mp3", Feed.extFor(e))
        assertEquals("Show - 2024-01-01 - Part 1_ The _Start__.mp3", Feed.episodeName("Show", e))
        val noExt = Episode("k", "T", "", "https://cdn.example/stream", "audio/ogg", 0, 0)
        assertEquals("Show - T.ogg", Feed.episodeName("Show", noExt))
        val long = Episode("k", "x".repeat(300), "", "https://cdn.example/a.mp3", "", 0, 0)
        assertTrue(Feed.episodeName("S", long).length <= 140)
        assertTrue(Feed.episodeName("S", long).endsWith(".mp3"))
    }

    @Test
    fun newEpisodesAreTheUnseenOnesOldestFirst() {
        val f = Feed.parse(rss, "https://show.example/feed.xml")
        assertEquals(listOf("ep-2", "ep-3"), Feed.newEpisodes(f.episodes, listOf("ep-1")).map { it.key })
    }

    @Test
    fun followedFeedsAreKeptAndCleaned() {
        val f = Feeds.clean("https://show.example/feed.xml", "Show\u0007", listOf("a", "b", "a", "x".repeat(600)), 1000, "ok")!!
        assertEquals("Show", f.title)
        assertEquals(listOf("b", "a"), f.seen)
        val back = Feeds.decode(Feeds.encode(listOf(f)))!!
        assertEquals(1, back.size)
        assertEquals(f.url, back[0].url)
        assertEquals(1000L, back[0].checked)
        assertEquals(listOf("b", "a"), back[0].seen)
        assertNull(Feeds.decode("{\"format\":9,\"feeds\":[]}"))
        assertNull(Feeds.decode("nope"))
        val messy = """{"format":1,"feeds":[{"url":"https://youtube.com/feeds/videos.xml"},{"url":"ftp://x"},{"url":"https://ok.example/f","seen":[1,"k"],"checked":-5},{"url":"https://ok.example/f"}]}"""
        val m = Feeds.decode(messy)!!
        assertEquals(1, m.size)
        assertEquals(listOf("k"), m[0].seen)
        assertEquals(0L, m[0].checked)
    }

    @Test
    fun aFeedIsDueAtStartAndEverySixHours() {
        val f = Feeds.clean("https://a.example/f", "A", emptyList(), 0, "")!!
        assertTrue(Feeds.due(f, 10, 0))
        val checked = Feeds.clean("https://a.example/f", "A", emptyList(), 1_000_000, "")!!
        assertTrue(Feeds.due(checked, 1_000_001, 2_000_000))
        assertFalse(Feeds.due(checked, 1_000_001, 500))
        assertTrue(Feeds.due(checked, 1_000_000 + Feeds.EVERY_MS, 500))
    }

    @Test
    fun atMostTwentyNewOnesAreTakenPerCheck() {
        val eps = (1..30).map { Episode("k$it", "E$it", String.format("2024-01-%02d", it), "https://a.example/$it.mp3", "", 0, 0) }
        val f = Feeds.clean("https://a.example/f", "A", emptyList(), 0, "")!!
        val after = Feeds.afterCheck(f, "A", eps.reversed(), Feed.newEpisodes(eps, emptyList()), 5000, "")
        assertEquals(Feeds.MAX_NEW_PER_CHECK, after.take.size)
        assertEquals("k30", after.take.last().key)
        assertEquals(10, after.skipped)
        assertEquals(30, after.feed.seen.size)
        assertEquals(5000L, after.feed.checked)
    }

    @Test
    fun aFeedAnswerIsListedAndAnEpisodeKeepsItsName() {
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            val body = if (ex.requestURI.path == "/feed") rss.toByteArray() else "%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n".toByteArray()
            ex.responseHeaders.add("Content-Type", if (ex.requestURI.path == "/feed") "application/rss+xml" else "application/pdf")
            ex.responseHeaders.add("Content-Disposition", "attachment; filename=\"server-name.pdf\"")
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.write(body)
            ex.close()
        }
        server.start()
        val dir = Files.createTempDirectory("ndm-feed").toFile()
        try {
            val base = "http://127.0.0.1:${server.address.port}"
            val d = Downloader(dir, Meter(), { false }, { true }, {}, {})
            val r = d.run(Item(1, "$base/feed", "127.0.0.1", "feed"))!!
            assertEquals(DownloadQueue.FEED, r.state)
            assertEquals("Ham & Eggs Show", r.name)
            assertEquals(3, r.feed!!.episodes.size)
            val ep = Item(2, "$base/doc", "127.0.0.1", "Show - 2024 - Notes")
            ep.fixedName = "Show - 2024 - Notes"
            assertEquals("Show - 2024 - Notes.pdf", d.run(ep)!!.name)
            val keep = Item(3, "$base/doc2", "127.0.0.1", "Show - Ep.mp3")
            keep.fixedName = "Show - Ep.mp3"
            assertEquals("Show - Ep.mp3", d.run(keep)!!.name)
            val restored = QueueStore.decode(QueueStore.encode(listOf(ep, Item(4, "$base/feed", "127.0.0.1", "f").also { it.state = DownloadQueue.FEED }), false))!!
            assertEquals("Show - 2024 - Notes", restored.items[0].fixedName)
            assertEquals(DownloadQueue.WAITING, restored.items[1].state)
        } finally {
            server.stop(0)
            dir.deleteRecursively()
        }
    }
}
