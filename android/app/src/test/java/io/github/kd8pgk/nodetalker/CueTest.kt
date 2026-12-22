package io.github.kd8pgk.nodetalker

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test
import kotlin.math.abs

class CueTest {
    @Test
    fun everyCueIsShortQuietAndHasSound() {
        for (c in Cue.entries) {
            val s = c.samples(0)
            val peak = s.maxOf { abs(it.toInt()) }
            assertTrue(s.size < Cue.RATE * 6 / 10)
            assertTrue(peak in 6000..7300)
            assertEquals(0, s.last().toInt())
        }
    }

    @Test
    fun theLeadIsSilent() {
        val s = Cue.READY.samples(150)
        assertTrue(s.take(Cue.RATE * 150 / 1000).all { it.toInt() == 0 })
        assertEquals(Cue.READY.samples(0).size + Cue.RATE * 150 / 1000, s.size)
    }

    @Test
    fun theWarningComesTenSecondsBeforeTheEarlierLimit() {
        assertEquals(50_000L, Cue.warnAfter(60_000, 0.0))
        assertEquals(50_000L, Cue.warnAfter(60_000, 180.0))
        assertEquals(35_000L, Cue.warnAfter(120_000, 45.0))
        assertEquals(-1L, Cue.warnAfter(15_000, 0.0))
    }
}
