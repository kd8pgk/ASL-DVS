package io.github.kd8pgk.nodetalker

import org.junit.Assert.assertEquals
import org.junit.Test

class RxGapTest {
    private val loud = ShortArray(160) { 2000 }
    private val quiet = ShortArray(160) { 20 }

    @Test
    fun waitsFourSecondsAfterReceive() {
        val g = RxGap()
        assertEquals(0L, g.left(0))
        g.heard(quiet, 1000)
        assertEquals(0L, g.left(1000))
        g.heard(loud, 2000)
        assertEquals(4000L, g.left(2000))
        assertEquals(1000L, g.left(5000))
        assertEquals(0L, g.left(6000))
    }

    @Test
    fun ownTailDoesNotCount() {
        val g = RxGap()
        g.unkeyed(10000)
        g.heard(loud, 11000)
        assertEquals(0L, g.left(11000))
        g.heard(loud, 12600)
        assertEquals(4000L, g.left(12600))
    }
}
