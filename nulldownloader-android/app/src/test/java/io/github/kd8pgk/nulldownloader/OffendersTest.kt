package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class OffendersTest {
    @Test
    fun onlyAMismatchedHeldFileIsDisguised() {
        assertTrue(Offenders.disguised(Quarantine.HELD, "it is named like a PDF but it is a program"))
        assertTrue(Offenders.disguised(Quarantine.HELD, "it is named as a .mp3 file but it is a program"))
        assertFalse(Offenders.disguised(Quarantine.HELD, "the file is empty"))
        assertFalse(Offenders.disguised(Quarantine.CLEAN, "it is named like a PDF"))
    }

    @Test
    fun twoInTwoMinutesFlagTheHostButTwoFarApartDoNot() {
        Offenders.reset()
        assertFalse(Offenders.note("a.test", 1000))
        assertTrue(Offenders.note("a.test", 61000))
        assertEquals(listOf("a.test"), Offenders.take())
        assertEquals(emptyList<String>(), Offenders.take())
        assertFalse(Offenders.note("b.test", 1000))
        assertFalse(Offenders.note("b.test", 400000))
        assertEquals(emptyList<String>(), Offenders.take())
        assertFalse(Offenders.note("", 1))
    }

    @Test
    fun theAnnouncementIsGivenOnce() {
        Offenders.reset()
        Offenders.note("c.test", 1000)
        Offenders.note("c.test", 2000)
        assertTrue(Offenders.announcement().startsWith("c.test"))
        assertEquals("", Offenders.announcement())
    }
}
