package io.github.kd8pgk.nodetalker

import java.util.TimeZone
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Test

class LiveTextTest {
    private fun samples(b: ByteArray) = (0 until b.size / 2).map {
        ((b[2 * it].toInt() and 0xff) or (b[2 * it + 1].toInt() shl 8)).toShort().toInt()
    }

    @Test
    fun upsamplesTwiceWithMidpoints() {
        val up = Upsampler()
        assertEquals(listOf(50, 100, -50, -200), samples(up.up2(shortArrayOf(100, -200))))
        assertEquals(listOf(-100, 0, 16383, 32767), samples(up.up2(shortArrayOf(0, 32767))))
        assertEquals(listOf(-16384, -32768), samples(Upsampler().up2(shortArrayOf(-32768))))
    }

    @Test
    fun linesAreStampedCleanedAndCapped() {
        val utc = TimeZone.getTimeZone("UTC")
        val l = LiveLines(3)
        assertEquals("[19:00:05] KD8PGK this is a test", l.add(68405000L, "  KD8PGK\tthis\n is a test ", utc))
        assertNull(l.add(0L, " \u0007 ", utc))
        l.add(68406000L, "two", utc)
        l.add(68407000L, "three", utc)
        l.add(68408000L, "four", utc)
        assertEquals(3, l.size)
        assertEquals("[19:00:06] two\n[19:00:07] three\n[19:00:08] four", l.text())
        assertEquals(600, LiveLines.clean("x".repeat(900)).length)
        l.clear()
        assertEquals("", l.text())
    }
}
