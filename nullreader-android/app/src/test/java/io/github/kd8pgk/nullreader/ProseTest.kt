package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ProseTest {
    @Test
    fun namesChooseTheKind() {
        assertEquals("markdown", Prose.kindOfName("notes.MD"))
        assertEquals("mono", Prose.kindOfName("server.log"))
        assertEquals("prose", Prose.kindOfName("book.txt"))
        assertEquals("prose", Prose.kindOfName("README"))
        assertEquals("unknown", Prose.kindOfName("photo.xyz"))
    }

    @Test
    fun binaryIsRecognised() {
        assertTrue(Prose.looksBinary(byteArrayOf(0x7f, 0x45, 0x4c, 0x46, 0, 1, 2, 3)))
        assertFalse(Prose.looksBinary("plain words\nand more\n".toByteArray()))
        assertFalse(Prose.looksBinary(byteArrayOf(0xff.toByte(), 0xfe.toByte(), 0x41, 0x00)))
    }

    @Test
    fun decodingKnowsTheCommonEncodings() {
        assertEquals("UTF-8", Prose.decode("café".toByteArray(Charsets.UTF_8)).encoding)
        assertEquals("café", Prose.decode(byteArrayOf(0xef.toByte(), 0xbb.toByte(), 0xbf.toByte()) + "café".toByteArray(Charsets.UTF_8)).text)
        val w = Prose.decode(byteArrayOf(0x63, 0x61, 0x66, 0xe9.toByte()))
        assertEquals("Windows-1252", w.encoding)
        assertEquals("café", w.text)
        val u = Prose.decode(byteArrayOf(0xff.toByte(), 0xfe.toByte(), 0x68, 0x00, 0x69, 0x00))
        assertEquals("UTF-16", u.encoding)
        assertEquals("hi", u.text)
    }

    @Test
    fun normalizingFixesLineEndsTabsAndControls() {
        assertEquals("a\nb\nc    d", Prose.normalize("a\r\nb\rc\td\u0000"))
    }

    @Test
    fun wrappedLinesAreJoinedIntoParagraphs() {
        val text = "It was a dark and stormy night; the rain fell in\ntorrents, except at occasional intervals, when it was\nchecked by a violent gust of wind which swept up\nthe streets.\n\nSecond paragraph that is also long enough to wrap\nacross more than one line of this narrow text, see.\n"
        val f = Prose.formatProse(text)
        assertEquals(2, f.blocks.size)
        assertEquals("p", f.blocks[0].t)
        assertTrue(f.blocks[0].text.startsWith("It was a dark and stormy night; the rain fell in torrents"))
        assertEquals(text.indexOf("Second"), f.blocks[1].at)
    }

    @Test
    fun headingsAndRulesAreRecognised() {
        val f = Prose.formatProse("CHAPTER I\n\nThe first words of the story go here and they are long enough to count.\n\n* * *\n\nMore words follow the break in the story and they too are long enough.\n")
        assertEquals(listOf("h", "p", "hr", "p"), f.blocks.map { it.t })
        assertTrue(Prose.isHeading("Chapter 12"))
        assertTrue(Prose.isHeading("PROLOGUE"))
        assertFalse(Prose.isHeading("this is just an ordinary sentence."))
    }

    @Test
    fun shortLinesStayAsVerse() {
        val f = Prose.formatProse("Roses are red\nViolets are blue\nSugar is sweet\nAnd so are you\n")
        assertEquals(1, f.blocks.size)
        assertEquals("v", f.blocks[0].t)
        assertEquals(4, f.blocks[0].lines.size)
    }

    @Test
    fun asWrittenKeepsEveryLine() {
        val f = Prose.formatPlain("one\ntwo\n\nfour\n\n\n")
        assertEquals(listOf("one", "two", "", "four"), f.blocks.map { it.text })
        assertEquals(listOf(0, 4, 8, 9), f.blocks.map { it.at })
    }

    @Test
    fun hyphenatedWordsAreJoined() {
        val lines = listOf(Line("a word-", 0), Line("ending here", 7))
        assertEquals("a word-ending here", Prose.joinLines(lines))
        assertEquals("a word- Ending", Prose.joinLines(listOf(Line("a word-", 0), Line("Ending", 7))))
    }
}
