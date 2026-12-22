package io.github.kd8pgk.nodetalker

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class MicGateTest {
    @Test
    fun phoneMicNeverPassesAndTheWaitEnds() {
        val g = MicGate(3000)
        assertFalse(g.pass(false, 100))
        assertFalse(g.gaveUp())
        assertFalse(g.pass(false, 3100))
        assertTrue(g.gaveUp())
        assertFalse(g.pass(true, 3200))
    }

    @Test
    fun losingTheHeadsetStops() {
        val g = MicGate(3000)
        assertFalse(g.pass(false, 0))
        assertTrue(g.pass(true, 500))
        assertFalse(g.pass(false, 600))
        assertTrue(g.gaveUp())
    }
}
