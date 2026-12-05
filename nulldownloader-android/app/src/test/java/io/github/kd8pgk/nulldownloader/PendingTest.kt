package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

class PendingTest {
    @Test
    fun linksRoundTripOnePerLine() {
        val urls = listOf("https://a.example/x.mp3", "https://b.example/y.mp4")
        assertEquals(urls, Pending.decode(Pending.encode(urls)))
    }

    @Test
    fun junkLongOrControlLinesAndDuplicatesAreDropped() {
        val text = "https://a.example/x\n\nhttps://a.example/x\nbad\u0000line\n" + "h".repeat(Pending.MAX_LINE + 1) + "\n  https://c.example/z  \n"
        assertEquals(listOf("https://a.example/x", "https://c.example/z"), Pending.decode(text))
    }

    @Test
    fun atMostFiftyAndNothingFromAHugeFile() {
        val many = (1..80).map { "https://e.example/$it" }
        assertEquals(Pending.MAX, Pending.decode(many.joinToString("\n")).size)
        assertTrue(Pending.decode(null).isEmpty())
        assertTrue(Pending.decode("x".repeat(Pending.MAX * (Pending.MAX_LINE + 1) + 1)).isEmpty())
    }

    @Test
    fun safeFileWritesAtomicallyAndSetsDamagedAside() {
        val dir = Files.createTempDirectory("ndm-safe").toFile()
        val f = SafeFile(dir, Pending.FILE)
        assertTrue(f.write("one"))
        assertTrue(f.write("two"))
        assertEquals("two", f.file.readText())
        assertFalse(java.io.File(dir, Pending.FILE + ".tmp").exists())
        f.setAside()
        assertFalse(f.file.exists())
        assertEquals("two", f.damaged.readText())
        dir.deleteRecursively()
    }
}
