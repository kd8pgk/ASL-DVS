package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class BulkTest {
    private fun waitFor(what: String, fn: () -> Boolean) {
        val until = System.currentTimeMillis() + 3000
        while (!fn()) {
            if (System.currentTimeMillis() > until) throw AssertionError("timed out waiting for $what")
            Thread.sleep(10)
        }
    }

    @Test
    fun onlyCleanReadyFilesAreReleasedAndRemoveAllFollowsTheQueue() {
        val fake = QueueTest.Fake()
        val discarded = mutableListOf<Int>()
        val q = DownloadQueue(fake) { discarded += it.id }
        val items = q.add((1..5).map { Triple("https://example.com/$it", "example.com", "f$it.pdf") })
        val ids = items.map { it.id }
        fake.results[ids[1]] = ItemResult(DownloadQueue.READY, verdict = "held")
        fake.results[ids[2]] = ItemResult(DownloadQueue.FAILED, "no")
        fake.results[ids[3]] = ItemResult(DownloadQueue.READY, verdict = "program")
        for (id in ids) fake.finish(id)
        waitFor("all done") { q.snapshot().none { it.state == DownloadQueue.WAITING || it.state == DownloadQueue.FETCHING } }
        assertEquals(listOf(ids[0], ids[4]), DownloadQueue.releasable(q.snapshot()))
        assertEquals(5, q.removeAll())
        assertTrue(q.snapshot().isEmpty())
        assertEquals(listOf(ids[0], ids[1], ids[2], ids[3], ids[4]), discarded.filter { it in ids })
    }
}
