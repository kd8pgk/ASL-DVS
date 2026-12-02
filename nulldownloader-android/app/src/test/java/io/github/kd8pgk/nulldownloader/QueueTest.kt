package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.util.concurrent.ConcurrentLinkedQueue
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicInteger

class QueueTest {
    class Fake : Runner {
        val started = ConcurrentLinkedQueue<Int>()
        val live = AtomicInteger(0)
        val maxLive = AtomicInteger(0)
        val gates = java.util.concurrent.ConcurrentHashMap<Int, CountDownLatch>()
        val results = java.util.concurrent.ConcurrentHashMap<Int, ItemResult?>()
        val aborted = ConcurrentLinkedQueue<Int>()

        override fun run(item: Item): ItemResult? {
            val g = CountDownLatch(1).also { gates[item.id] = it }
            if (item.id in aborted) g.countDown()
            started += item.id
            maxLive.set(maxOf(maxLive.get(), live.incrementAndGet()))
            g.await(5, TimeUnit.SECONDS)
            live.decrementAndGet()
            return if (aborted.remove(item.id)) null else results[item.id] ?: ItemResult(DownloadQueue.READY, verdict = "clean")
        }

        override fun abort(item: Item) {
            aborted += item.id
            gates[item.id]?.countDown()
        }

        fun finish(id: Int, r: ItemResult? = null) {
            if (r != null) results[id] = r
            val until = System.currentTimeMillis() + 3000
            while (gates[id] == null && System.currentTimeMillis() < until) Thread.sleep(5)
            gates[id]?.countDown()
        }
    }

    private fun waitFor(what: String, ms: Long = 3000, fn: () -> Boolean) {
        val until = System.currentTimeMillis() + ms
        while (!fn()) {
            if (System.currentTimeMillis() > until) throw AssertionError("timed out waiting for $what")
            Thread.sleep(10)
        }
    }

    private fun states(q: DownloadQueue) = q.snapshot().map { it.state }

    @Test
    fun oneFileAtATimeInOrder() {
        val f = Fake()
        val q = DownloadQueue(f)
        q.add(listOf(Triple("https://a/1", "a", "1"), Triple("https://a/2", "a", "2"), Triple("https://a/3", "a", "3")))
        waitFor("first starts") { states(q) == listOf("fetching", "waiting", "waiting") }
        f.finish(1)
        waitFor("second starts") { states(q) == listOf("ready", "fetching", "waiting") }
        f.finish(2, ItemResult(DownloadQueue.FAILED, "x"))
        waitFor("third starts") { q.snapshot()[2].state == "fetching" }
        f.finish(3)
        waitFor("all done") { states(q) == listOf("ready", "failed", "ready") }
        assertEquals(1, f.maxLive.get())
        assertEquals(listOf(1, 2, 3), f.started.toList())
    }

    @Test
    fun pauseMovesOnResumeRequeues() {
        val f = Fake()
        val q = DownloadQueue(f)
        q.add(listOf(Triple("https://a/1", "a", "1"), Triple("https://a/2", "a", "2")))
        waitFor("first starts") { states(q)[0] == "fetching" }
        q.pause(1)
        waitFor("second starts") { states(q) == listOf("paused", "fetching") }
        assertTrue(q.resume(1))
        f.finish(2)
        waitFor("first again") { f.started.toList() == listOf(1, 2, 1) }
    }

    @Test
    fun cancelDiscardsAndRemoveTakesOnlyFinished() {
        val f = Fake()
        val gone = ConcurrentLinkedQueue<Int>()
        val q = DownloadQueue(f) { gone += it.id }
        q.add(listOf(Triple("https://a/1", "a", "1"), Triple("https://a/2", "a", "2")))
        waitFor("first starts") { states(q)[0] == "fetching" }
        assertFalse(q.remove(1))
        q.cancel(1)
        waitFor("second starts") { states(q) == listOf("cancelled", "fetching") }
        assertEquals(listOf(1), gone.toList())
        assertTrue(q.remove(1))
    }

    @Test
    fun aHoldStopsTheQueueAndPutsTheFileBackFirst() {
        val f = Fake()
        val q = DownloadQueue(f)
        q.add(listOf(Triple("https://a/1", "a", "1"), Triple("https://a/2", "a", "2")))
        waitFor("first starts") { states(q)[0] == "fetching" }
        q.setHold("on mobile data")
        waitFor("held") { states(q) == listOf("waiting", "waiting") && !q.busy() }
        assertFalse(q.hasWork())
        Thread.sleep(100)
        assertEquals(listOf(1), f.started.toList())
        q.setHold("")
        waitFor("resumes with the first") { f.started.toList() == listOf(1, 1) }
        assertTrue(q.hasWork())
    }

    @Test
    fun moveReordersTheLine() {
        val f = Fake()
        val q = DownloadQueue(f)
        q.pauseAll()
        val added = q.add(listOf(Triple("https://a/1", "a", "1"), Triple("https://a/2", "a", "2"), Triple("https://a/3", "a", "3")))
        q.move(added[2].id, -1)
        q.move(added[2].id, -1)
        assertFalse(q.move(added[2].id, -1))
        q.resumeAll()
        waitFor("third first") { f.started.toList() == listOf(3) }
    }
}

class QueueStopTest {
    @Test
    fun aRunThatStopsOnItsOwnLeavesTheFilePausedNotStuck() {
        val q = DownloadQueue(object : Runner {
            override fun run(item: Item): ItemResult? = null
            override fun abort(item: Item) {}
        })
        q.add(listOf(Triple("https://a/1", "a", "1")))
        val until = System.currentTimeMillis() + 3000
        while (q.snapshot()[0].state != DownloadQueue.PAUSED && System.currentTimeMillis() < until) Thread.sleep(10)
        assertEquals(DownloadQueue.PAUSED, q.snapshot()[0].state)
        assertTrue(q.snapshot()[0].reason.contains("Resume"))
    }
}
