package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class GateTest {
    @Test
    fun startsOffAndUsesOnce() {
        var now = 1000L
        val g = Gate({ now })
        assertFalse(g.armed())
        assertFalse(g.use())
        g.arm()
        assertTrue(g.armed())
        assertTrue(g.use())
        assertFalse(g.armed())
        assertFalse(g.use())
    }

    @Test
    fun turnsItselfOffAfterTheLimit() {
        var now = 1000L
        val g = Gate({ now }, 60000L)
        g.arm()
        now += 59000L
        assertTrue(g.armed())
        now += 2000L
        assertFalse(g.armed())
        assertFalse(g.use())
    }

    @Test
    fun toggleSwitchesAndDisarmTurnsOff() {
        var now = 1000L
        val g = Gate({ now })
        assertTrue(g.toggle())
        assertFalse(g.toggle())
        g.arm()
        g.disarm()
        assertFalse(g.armed())
    }
}
