package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LoaderTest {
    @Test
    fun aTextFileOpens() {
        val r = Loader.fromBytes("Hello there.\n".toByteArray(), "/some/folder/hello.txt")
        assertNotNull(r.book)
        assertEquals("hello.txt", r.book!!.name)
        assertEquals("prose", r.book!!.kind)
        assertEquals(64, r.book!!.hash.length)
    }

    @Test
    fun markdownAndLogKindsFollowTheName() {
        assertEquals("markdown", Loader.fromBytes("# Hi\n".toByteArray(), "a.md").book!!.kind)
        assertEquals("mono", Loader.fromBytes("line\n".toByteArray(), "a.log").book!!.kind)
        assertEquals("prose", Loader.fromBytes("line\n".toByteArray(), "a.weird").book!!.kind)
    }

    @Test
    fun pdfsAndBooksAreNotOpenedYet() {
        assertTrue(Loader.fromBytes("%PDF-1.4\n".toByteArray(), "a.pdf").error.contains("PDF"))
        assertTrue(Loader.fromBytes(byteArrayOf(0x50, 0x4b, 3, 4, 0, 0), "a.epub").error.contains("e-books"))
        assertTrue(Loader.fromBytes("{\\rtf1 hello}".toByteArray(), "a.rtf").error.contains("e-books"))
    }

    @Test
    fun binaryFilesAreRefused() {
        val r = Loader.fromBytes(byteArrayOf(0x7f, 0x45, 0x4c, 0x46, 0, 0, 0, 0), "prog")
        assertNull(r.book)
        assertTrue(r.error.contains("not a text file"))
    }

    @Test
    fun layoutFollowsTheKindAndTheMode() {
        val md = Loader.fromBytes("# Head\n\ntext\n".toByteArray(), "a.md").book!!
        assertEquals("h", Loader.layout(md, false).blocks[0].t)
        assertEquals("l", Loader.layout(md, true).blocks[0].t)
    }

    @Test
    fun placesAreFoundByOffset() {
        val blocks = listOf(Block("p", 0), Block("p", 10), Block("p", 30))
        assertEquals(0, Loader.indexAt(blocks, 0))
        assertEquals(1, Loader.indexAt(blocks, 29))
        assertEquals(2, Loader.indexAt(blocks, 500))
    }
}
