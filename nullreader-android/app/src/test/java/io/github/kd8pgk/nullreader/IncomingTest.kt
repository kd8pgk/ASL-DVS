package io.github.kd8pgk.nullreader

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class IncomingTest {
    @Test
    fun onlyAViewOfAContentAddressIsOpened() {
        assertTrue(Incoming.accepts("android.intent.action.VIEW", "content"))
        assertFalse(Incoming.accepts("android.intent.action.VIEW", "file"))
        assertFalse(Incoming.accepts("android.intent.action.VIEW", "http"))
        assertFalse(Incoming.accepts("android.intent.action.VIEW", null))
        assertFalse(Incoming.accepts("android.intent.action.SEND", "content"))
        assertFalse(Incoming.accepts(null, "content"))
    }
}
