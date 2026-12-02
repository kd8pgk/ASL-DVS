package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

class BookmarksTest {
    private val hash = "a".repeat(64)

    @Test
    fun anEntryKeepsOnlyABaseNameAndCleanText() {
        val r = Bookmarks.add(emptyList(), hash, "/storage/emulated/0/Books/My Book.txt", 100, 40, 41.6, "  Chapter\n\n2  ")
        val e = r.entry!!
        assertEquals("My Book.txt", e.name)
        assertEquals("Chapter 2", e.label)
        assertEquals(42, e.pct)
        assertFalse(Bookmarks.encode(r.list).contains("storage"))
    }

    @Test
    fun badEntriesAreRefused() {
        assertNull(Bookmarks.clean("zz", hash, "x", 1, 1, 1.0, ""))
        assertNull(Bookmarks.clean("0123456789ab", "short", "x", 1, 1, 1.0, ""))
        assertNull(Bookmarks.clean("0123456789ab", hash, "x", -1, 1, 1.0, ""))
        assertNotNull(Bookmarks.clean("0123456789ab", hash, "x", 1, 1, Double.NaN, ""))
    }

    @Test
    fun duplicatesAndLimitsAreRefused() {
        val first = Bookmarks.add(emptyList(), hash, "a.txt", 1, 5, 1.0, "x")
        assertTrue(Bookmarks.add(first.list, hash, "a.txt", 1, 5, 1.0, "y").error.isNotEmpty())
        var list = first.list
        for (i in 6 until 6 + Bookmarks.MAX_PER_BOOK) list = Bookmarks.add(list, hash, "a.txt", 1, i.toLong(), 1.0, "").list
        assertEquals(Bookmarks.MAX_PER_BOOK, list.size)
        assertTrue(Bookmarks.add(list, hash, "a.txt", 1, 99999, 1.0, "").error.contains("already has"))
    }

    @Test
    fun saveAndReadBack() {
        val dir = Files.createTempDirectory("nr").toFile()
        val f = BookmarkFile(dir)
        val list = Bookmarks.add(emptyList(), hash, "a \"quoted\".txt", 10, 3, 30.0, "line two").list
        assertTrue(f.write(list))
        val back = f.read()
        assertEquals("", back.second)
        assertEquals(1, back.first.size)
        assertEquals("a \"quoted\".txt", back.first[0].name)
        assertEquals(3L, back.first[0].at)
        assertFalse(java.io.File(dir, "bookmarks.json.tmp").exists())
    }

    @Test
    fun aDamagedFileIsSetAside() {
        val dir = Files.createTempDirectory("nr").toFile()
        java.io.File(dir, "bookmarks.json").writeText("{not json")
        val back = BookmarkFile(dir).read()
        assertTrue(back.first.isEmpty())
        assertTrue(back.second.contains("damaged"))
        assertTrue(java.io.File(dir, "bookmarks.json.damaged").exists())
        assertFalse(java.io.File(dir, "bookmarks.json").exists())
    }

    @Test
    fun renameAndRemove() {
        val r = Bookmarks.add(emptyList(), hash, "a.txt", 1, 5, 1.0, "x")
        val renamed = Bookmarks.rename(r.list, r.entry!!.id, "New\nname")
        assertEquals("New name", renamed[0].label)
        assertTrue(Bookmarks.remove(renamed, r.entry!!.id).isEmpty())
    }

    @Test
    fun theSameBytesGiveTheSameHash() {
        assertEquals(Bookmarks.hashOf("abc".toByteArray()), Bookmarks.hashOf("abc".toByteArray()))
        assertEquals("ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad", Bookmarks.hashOf("abc".toByteArray()))
    }
}
