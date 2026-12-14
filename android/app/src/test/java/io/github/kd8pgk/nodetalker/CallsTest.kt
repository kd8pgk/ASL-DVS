package io.github.kd8pgk.nodetalker

import java.util.TimeZone
import org.junit.Assert.assertEquals
import org.junit.Test

class CallsTest {
    private val sample = "Victor. Les, well, so good to hear from you. Your temperature sounds good, but that Claude watch " +
        "doesn't sound like any good at all. Some parts of Florida have had a lot of rain."

    @Test
    fun phonetics() {
        assertEquals(listOf("KD8PGK"), Calls.spoken("This is kilo delta eight papa golf kilo, over."))
        assertEquals(listOf("W1AW"), Calls.spoken("W 1 A W for the net"))
        assertEquals(listOf("KD8PGK", "N9XYZ"), Calls.spoken("kilo delta 8 papa golf kilo and november nine x-ray yankee zulu"))
        assertEquals(listOf("KD8PGK"), Calls.spoken("k d 8 p g k"))
        assertEquals(listOf("KD8PGK", "W1AW"), Calls.spoken("kilo delta eight papa golf kilo, W 1 A W. Over"))
    }

    @Test
    fun noFalseCalls() {
        assertEquals(emptyList<String>(), Calls.spoken(sample))
        assertEquals(emptyList<String>(), Calls.spoken("I have a radio and I am on one two three"))
        assertEquals(emptyList<String>(), Calls.find(sample))
    }

    @Test
    fun written() {
        assertEquals(listOf("KD8PGK", "W1AW", "VE3ABC"), Calls.inText("KD8PGK checks in, W1AW too, MP3 and B12 are not calls; VE3ABC"))
        assertEquals(listOf("W1AW", "KD8PGK"), Calls.find("W1AW calling kilo delta eight papa golf kilo, W1AW"))
    }

    @Test
    fun heardLog() {
        val utc = TimeZone.getTimeZone("UTC")
        val h = HeardCalls()
        assertEquals(listOf("W1AW"), h.add(68405000L, "W1AW here"))
        h.add(68410000L, "KD8PGK and W1AW")
        h.add(68420000L, "nothing")
        assertEquals("W1AW ×2  KD8PGK", h.summary())
        assertEquals(
            "Callsigns heard (2)\nCallsign   First     Last      Times\n" +
                "W1AW       19:00:05  19:00:10    2x\nKD8PGK     19:00:10  19:00:10    1x",
            h.report(utc),
        )
        h.clear()
        assertEquals("", h.report(utc))
    }
}
