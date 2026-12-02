package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.nio.file.Files

class StoreTest {
    private val sha = "ab".repeat(32)

    private fun item(id: Int, url: String, state: String, name: String = "f.pdf"): Item {
        val it = Item(id, url, "a.example", name)
        it.state = state
        return it
    }

    @Test
    fun aQueueComesBackAsItWasSaved() {
        val a = item(3, "https://a.example/book.epub", DownloadQueue.PAUSED, "book.epub")
        a.reason = "paused \"by you\"\nline two"
        a.job.got = 1234
        a.job.total = 99999
        a.job.validator = "\"v1\""
        a.job.serverName = "Book – ünï.epub"
        val b = item(7, "https://a.example/x.pdf", DownloadQueue.READY)
        b.verdict = Quarantine.CLEAN
        b.label = "PDF"
        b.sha = sha
        b.size = 500
        val c = item(8, "https://a.example/gone", DownloadQueue.CANCELLED)
        val d = item(9, "https://a.example/done.pdf", DownloadQueue.RELEASED)
        d.saved = "content://media/external/downloads/12"
        d.savedName = "done (1).pdf"
        val r = QueueStore.decode(QueueStore.encode(listOf(a, b, c, d), true))!!
        assertTrue(r.stopped)
        assertEquals(listOf(3, 7, 9), r.items.map { it.id })
        val ra = r.items[0]
        assertEquals("paused \"by you\"\nline two", ra.reason)
        assertEquals(1234L, ra.job.got)
        assertEquals(99999L, ra.job.total)
        assertEquals("\"v1\"", ra.job.validator)
        assertEquals("Book – ünï.epub", ra.job.serverName)
        assertEquals(DownloadQueue.READY, r.items[1].state)
        assertEquals(sha, r.items[1].sha)
        assertEquals("content://media/external/downloads/12", r.items[2].saved)
        assertEquals("done (1).pdf", r.items[2].savedName)
    }

    @Test
    fun whatIsReadBackIsCleanedLikeNewInput() {
        val text = """{"format":1,"stopped":"yes","items":[
            {"id":1,"url":"javascript:alert(1)","state":"waiting"},
            {"id":2,"url":"https://www.youtube.com/watch?v=x","state":"waiting"},
            {"id":3,"url":"https://a.example/ok.bin","state":"bogus"},
            {"id":4,"url":"https://a.example/ok.bin","state":"waiting","name":"../../etc/passwd","got":-5,"total":1e300},
            {"id":4,"url":"https://a.example/two.bin","state":"ready","verdict":"clean","sha":"$sha"},
            {"id":5,"url":"https://a.example/r.bin","state":"ready","verdict":"clean","sha":"nothex"},
            {"id":6,"url":"https://a.example/s.bin","state":"released","saved":"file:///sdcard/x","savedName":"s.bin"},
            {"id":7,"url":"https://a.example/t.bin","state":"released","saved":"content://x/1"},
            "not an object"
        ]}"""
        val r = QueueStore.decode(text)!!
        assertFalse(r.stopped)
        assertEquals(5, r.dropped)
        val byUrl = r.items.associateBy { it.url }
        val four = byUrl["https://a.example/ok.bin"]!!
        assertEquals("passwd", four.name)
        assertEquals(0L, four.job.got)
        assertEquals(0L, four.job.total)
        val dup = byUrl["https://a.example/two.bin"]!!
        assertTrue(dup.id != 4)
        assertEquals(DownloadQueue.WAITING, dup.state)
        assertEquals(DownloadQueue.WAITING, byUrl["https://a.example/r.bin"]!!.state)
        assertEquals("", byUrl["https://a.example/s.bin"]!!.saved)
        assertEquals(r.items.size, r.items.map { it.id }.toSet().size)
    }

    @Test
    fun aDamagedFileIsSetAside() {
        assertNull(QueueStore.decode("{\"format\":1,\"items\":["))
        assertNull(QueueStore.decode("{\"format\":2,\"items\":[]}"))
        val dir = Files.createTempDirectory("ndm-store").toFile()
        try {
            val s = StoreFile(dir)
            assertEquals(null to "", s.read())
            s.file.writeText("garbage")
            val (r, why) = s.read()
            assertNull(r)
            assertTrue(why.contains("set aside"))
            assertFalse(s.file.exists())
            assertEquals("garbage", s.damaged.readText())
            assertTrue(s.write(QueueStore.encode(listOf(item(1, "https://a.example/a", DownloadQueue.WAITING)), false)))
            assertFalse(File(dir, "queue.json.tmp").exists())
            assertEquals(1, s.read().first!!.items.size)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun restartingSortsOutTheFilesOnDisk() {
        val dir = Files.createTempDirectory("ndm-rec").toFile()
        try {
            val d = Downloader(dir, Meter(), { false }, { true }, {}, {})
            val paused = item(1, "https://a.example/1", DownloadQueue.PAUSED).also { it.job.got = 10; it.job.validator = "\"v\"" }
            val fetching = item(2, "https://a.example/2", DownloadQueue.FETCHING).also { it.job.got = 50 }
            val checking = item(3, "https://a.example/3", DownloadQueue.CHECKING)
            val ready = item(4, "https://a.example/4", DownloadQueue.READY).also { it.verdict = Quarantine.CLEAN; it.sha = sha }
            val lost = item(5, "https://a.example/5", DownloadQueue.READY).also { it.verdict = Quarantine.CLEAN; it.sha = sha }
            val noPart = item(6, "https://a.example/6", DownloadQueue.WAITING).also { it.job.got = 77; it.job.validator = "\"x\"" }
            d.partOf(paused).writeBytes(ByteArray(40))
            d.partOf(fetching).writeBytes(ByteArray(30))
            d.heldOf(checking).writeBytes(ByteArray(20))
            d.heldOf(ready).writeBytes(ByteArray(5))
            File(d.dlq, "99.part").writeBytes(ByteArray(3))
            File(d.quarantine, "98.bin").writeBytes(ByteArray(3))
            val all = listOf(paused, fetching, checking, ready, lost, noPart)
            d.reconcile(all)
            assertEquals(40L, paused.job.got)
            assertEquals("\"v\"", paused.job.validator)
            assertEquals(DownloadQueue.WAITING, fetching.state)
            assertEquals(30L, fetching.job.got)
            assertEquals(DownloadQueue.WAITING, checking.state)
            assertTrue(d.partOf(checking).exists())
            assertEquals(20L, checking.job.got)
            assertEquals(DownloadQueue.READY, ready.state)
            assertEquals(DownloadQueue.WAITING, lost.state)
            assertEquals("", lost.sha)
            assertEquals(0L, noPart.job.got)
            assertEquals("", noPart.job.validator)
            assertEquals(setOf("1.part", "2.part", "3.part"), d.dlq.list()!!.toSet())
            assertEquals(setOf("4.bin"), d.quarantine.list()!!.toSet())
            val q = DownloadQueue(object : Runner {
                override fun run(item: Item): ItemResult? = null
                override fun abort(item: Item) {}
            })
            q.pauseAll()
            q.restore(all, true)
            assertTrue(q.isStopped())
            val added = q.add(listOf(Triple("https://a.example/n", "a.example", "n")))
            assertEquals(7, added[0].id)
        } finally {
            dir.deleteRecursively()
        }
    }
}
