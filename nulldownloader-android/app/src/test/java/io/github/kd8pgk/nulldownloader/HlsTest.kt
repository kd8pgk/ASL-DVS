package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.net.InetSocketAddress
import java.nio.file.Files

class HlsTest {
    private val masterText = """
        #EXTM3U
        #EXT-X-MEDIA:TYPE=AUDIO,GROUP-ID="aud",NAME="English",LANGUAGE="en",URI="audio/en.m3u8"
        #EXT-X-STREAM-INF:BANDWIDTH=2500000,RESOLUTION=1280x720,CODECS="avc1.4d401f,mp4a.40.2",AUDIO="aud"
        720/index.m3u8
        #EXT-X-STREAM-INF:BANDWIDTH=800000,AVERAGE-BANDWIDTH=640000,RESOLUTION=640x360
        360/index.m3u8
        #EXT-X-STREAM-INF:BANDWIDTH=64000,CODECS="mp4a.40.2"
        http://plain.example/sound.m3u8
    """.trimIndent()

    private fun media(parts: List<String>, extra: String = "", end: Boolean = true) =
        "#EXTM3U\n#EXT-X-VERSION:3\n#EXT-X-TARGETDURATION:6\n$extra" + parts.joinToString("") { "#EXTINF:6.0,\n$it\n" } + if (end) "#EXT-X-ENDLIST\n" else ""

    @Test
    fun aMasterListOffersItsVersionsSmallestFirst() {
        assertTrue(Hls.looksLikePlaylist("\uFEFF #EXTM3U\n"))
        assertFalse(Hls.looksLikePlaylist("<html>"))
        val pl = Hls.parse(masterText, "https://cdn.example/show/talk/master.m3u8")
        assertEquals("master", pl.kind)
        assertEquals(2, pl.variants.size)
        assertEquals(640000L, pl.variants[1].bandwidth)
        assertEquals("", Hls.refusal(pl))
        val book = Hls.masterBook(pl, "https://cdn.example/show/talk/master.m3u8", Hls.streamName("https://cdn.example/show/talk/master.m3u8"))
        assertEquals(Hls.SITE, book.site)
        assertEquals("talk", book.title)
        assertEquals(listOf("v1", "v2", "a1"), book.formats.map { it.key })
        assertEquals("360p, 640 kb/s", book.formats[0].label)
        assertEquals("720p, 2.5 Mb/s (picture only; the sound is separate)", book.formats[1].label)
        assertEquals("https://cdn.example/show/talk/720/index.m3u8", book.formats[1].url)
        assertEquals("Sound: English (en)", book.formats[2].label)
        assertEquals("talk (720p)", Hls.entryName(book, book.formats[1]))
        assertEquals("talk (sound English)", Hls.entryName(book, book.formats[2]))
        val (_, entries) = Books.entries(book, "v1", true, "https://cdn.example/show/talk/master.m3u8")!!
        assertEquals(1, entries.size)
        assertTrue(entries[0].hls)
        assertEquals("", entries[0].credit)
        assertEquals("Stream", Books.siteName(Hls.SITE))
    }

    @Test
    fun drmLiveRangesAndPlainHttpAreRefused() {
        val base = "https://cdn.example/a/index.m3u8"
        assertTrue(Hls.refusal(Hls.parse(media(listOf("s0.ts"), "#EXT-X-KEY:METHOD=AES-128,URI=\"k\"\n"), base)).contains("encrypted (AES-128)"))
        assertTrue(Hls.refusal(Hls.parse(media(listOf("s0.ts"), "#EXT-X-KEY:METHOD=SAMPLE-AES\n"), base)).contains("never removes DRM"))
        assertEquals("", Hls.refusal(Hls.parse(media(listOf("s0.ts"), "#EXT-X-KEY:METHOD=NONE\n"), base)))
        assertTrue(Hls.refusal(Hls.parse(masterText.replace("#EXTM3U", "#EXTM3U\n#EXT-X-SESSION-KEY:METHOD=SAMPLE-AES,URI=\"skd://x\""), base)).contains("encrypted"))
        assertTrue(Hls.refusal(Hls.parse(media(listOf("s0.ts"), end = false), base)).contains("live stream"))
        assertTrue(Hls.refusal(Hls.parse(media(listOf("s0.ts"), "#EXT-X-BYTERANGE:100@0\n"), base)).contains("ranges"))
        assertTrue(Hls.refusal(Hls.parse(media(listOf("http://plain.example/s0.ts")), base)).contains("plain http"))
        assertTrue(Hls.refusal(Hls.parse(media(listOf("s0.ts"), "#EXT-X-MAP:URI=\"javascript:x\"\n"), base)).contains("plain http"))
        assertTrue(Hls.refusal(Hls.parse(media(emptyList()), base)).contains("no parts"))
        assertEquals("none", Hls.parse("#EXTM3U\n#EXTINF:120,Song\nsong.mp3\n", base).kind)
        assertEquals("none", Hls.parse("<html>", base).kind)
        assertEquals("the stream lists no versions it can download", Hls.refusal(Hls.parse("#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=1\njavascript:alert(1)\n", base)))
    }

    @Test
    fun namesAndOutputs() {
        assertEquals("talk", Hls.streamName("https://a.example/talk/index.m3u8"))
        assertEquals("my show", Hls.streamName("https://a.example/v/my%20show.m3u8"))
        assertEquals("a.example", Hls.streamName("https://a.example/"))
        val base = "https://a.example/x/index.m3u8"
        assertEquals(".ts", Hls.outputOf(Hls.parse(media(listOf("s0.ts")), base)).ext)
        assertEquals("audio/aac", Hls.outputOf(Hls.parse(media(listOf("s0.aac", "s1.aac")), base)).type)
        val fmp4 = Hls.parse(media(listOf("s0.m4s"), "#EXT-X-MAP:URI=\"init.mp4\"\n"), base)
        assertEquals(".mp4", Hls.outputOf(fmp4).ext)
        assertEquals(listOf("https://a.example/x/init.mp4", "https://a.example/x/s0.m4s"), Hls.parts(fmp4))
        assertEquals("2.5 Mb/s", Hls.rate(2_500_000))
        assertEquals("1 kb/s", Hls.rate(200))
    }

    @Test
    fun tsAndAacAreRecognised() {
        val ts = ByteArray(188 * 3) { if (it % 188 == 0) 0x47 else 0 }
        assertEquals(DlKind.TS, DlChecks.kindOfHead(ts))
        assertTrue(DlChecks.structureOk(DlKind.TS, ts).ok)
        assertFalse(DlChecks.structureOk(DlKind.TS, ts + byteArrayOf(1)).ok)
        assertNull(DlChecks.kindOfPath("app.ts"))
        val adts = byteArrayOf(0xff.toByte(), 0xf1.toByte(), 0x50, 0x80.toByte(), 0x02, 0x1f, 0xfc.toByte()) + ByteArray(20)
        val id3 = "ID3".toByteArray() + byteArrayOf(4, 0, 0, 0, 0, 0, 5) + ByteArray(5)
        assertEquals(DlKind.AAC, DlChecks.kindOfHead(adts))
        assertEquals(DlKind.AAC, DlChecks.kindOfHead(id3 + adts))
        assertEquals(DlKind.MP3, DlChecks.kindOfHead(id3 + byteArrayOf(0xff.toByte(), 0xfb.toByte(), 0x90.toByte(), 0x64) + ByteArray(20)))
        assertEquals("clean", Quarantine.check("talk.ts", "video/mp2t", ts, true).verdict)
        assertEquals("held", Quarantine.check("talk.ts", "video/mp2t", "<html><script>x</script></html>".toByteArray() + ByteArray(600), true).verdict)
        assertEquals("clean", Quarantine.check("talk.aac", "audio/aac", id3 + adts, true).verdict)
    }

    @Test
    fun aStreamIsFetchedPartByPartIntoOneFileAndChecked() {
        val packet = { n: Int -> ByteArray(188 * 2) { if (it % 188 == 0) 0x47 else n.toByte() } }
        var segHits = 0
        var failAt = -1
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            val p = ex.requestURI.path
            val (type, data) = when {
                p == "/show/master.m3u8" -> "application/vnd.apple.mpegurl" to "#EXTM3U\n#EXT-X-STREAM-INF:BANDWIDTH=900000,RESOLUTION=640x360\nlo/index.m3u8\n".toByteArray()
                p == "/show/lo/index.m3u8" -> "application/vnd.apple.mpegurl" to media(listOf("s0.ts", "s1.ts", "s2.ts")).toByteArray()
                p.startsWith("/show/lo/s") -> {
                    val n = p.substring(10, 11).toInt()
                    segHits++
                    if (n == failAt) "text/plain" to ByteArray(0) else "video/mp2t" to packet(n)
                }
                else -> "text/plain" to ByteArray(0)
            }
            val code = if (data.isEmpty()) 404 else 200
            ex.responseHeaders.add("Content-Type", type)
            ex.sendResponseHeaders(code, if (data.isEmpty()) -1 else data.size.toLong())
            if (data.isNotEmpty()) ex.responseBody.write(data)
            ex.close()
        }
        server.start()
        val dir = Files.createTempDirectory("ndm-hls").toFile()
        try {
            val d = Downloader(dir, Meter(), { false }, { true }, {}, {}, { FetchDeps(meter = it.meter, backoffMs = { 1L }, slowRetryMs = 1L) })
            val base = "http://127.0.0.1:${server.address.port}"
            val master = Item(1, "$base/show/master.m3u8", "127.0.0.1", "master.m3u8")
            val rm = d.run(master)!!
            assertEquals(DownloadQueue.BOOK, rm.state)
            assertEquals("show", rm.name)
            val book = rm.book!!
            assertEquals("360p, 900 kb/s", book.formats[0].label)
            val (_, entries) = Books.entries(book, "v1", false, master.url)!!
            val q = DownloadQueue(object : Runner {
                override fun run(item: Item): ItemResult? = null
                override fun abort(item: Item) {}
            })
            q.add(listOf(Triple(master.url, "127.0.0.1", "master.m3u8")))
            val added = q.addBook(q.items()[0].id, entries)
            assertTrue(added[0].hls)
            assertEquals("show (360p)", added[0].fixedName)
            val plain = Item(2, "$base/show/lo/index.m3u8", "127.0.0.1", "index.m3u8")
            val rw = d.run(plain)!!
            assertEquals(DownloadQueue.WAITING, rw.state)
            assertTrue(plain.hls)
            assertEquals("lo", plain.fixedName)
            val stream = Item(3, "$base/show/lo/index.m3u8", "127.0.0.1", "show (360p)")
            stream.hls = true
            stream.fixedName = "show (360p)"
            failAt = 2
            val rf = d.run(stream)!!
            assertEquals(DownloadQueue.FAILED, rf.state)
            assertTrue(rf.reason, rf.reason.startsWith("part 3 of 3 did not download"))
            assertEquals(2, stream.hlsSeg)
            assertEquals(188L * 4, stream.hlsBytes)
            assertEquals(188L * 4, d.partOf(stream).length())
            failAt = -1
            segHits = 0
            val r = d.run(stream)!!
            assertEquals(1, segHits)
            assertEquals(DownloadQueue.READY, r.state)
            assertEquals("show (360p).ts", r.name)
            assertEquals("clean", r.verdict)
            assertEquals("MPEG-TS", r.label)
            assertEquals(188L * 6, r.size)
            val held = d.heldOf(stream).readBytes()
            assertEquals(1.toByte(), held[188 * 2 + 1])
            assertEquals(2.toByte(), held[188 * 4 + 1])
            assertFalse(d.partOf(stream).exists())
            val saved = QueueStore.decode(QueueStore.encode(listOf(stream), false))!!.items[0]
            assertTrue(saved.hls)
            assertEquals(3, saved.hlsSeg)
            assertEquals(188L * 6, saved.hlsBytes)
            assertEquals(3, saved.hlsCount)
        } finally {
            server.stop(0)
            dir.deleteRecursively()
        }
    }
}
