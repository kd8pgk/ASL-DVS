package io.github.kd8pgk.nodetalker

import org.junit.Assert.assertEquals
import org.junit.Test

class HeadsetKeyTest {
    @Test
    fun onlyPressAndReleaseKey() {
        assertEquals(HeadsetKey.PRESS, HeadsetKey.parse("+ANDROID", listOf("BP", "PTT", "P")))
        assertEquals(HeadsetKey.RELEASE, HeadsetKey.parse("+ANDROID", listOf("BP", "PTT", "R")))
        for (other in listOf("T", "L", "")) assertEquals(0, HeadsetKey.parse("+ANDROID", listOf("BP", "PTT", other)))
        assertEquals(0, HeadsetKey.parse("+XEVENT", listOf("BP", "PTT", "P")))
        assertEquals(0, HeadsetKey.parse("+ANDROID", listOf("PTT", "P")))
        assertEquals(0, HeadsetKey.parse(null, emptyList()))
    }

    @Test
    fun aHeadsetPressAlwaysHasAGuard() {
        assertEquals(60.0, HeadsetKey.guard(0.0), 0.0)
        assertEquals(30.0, HeadsetKey.guard(30.0), 0.0)
    }
}
