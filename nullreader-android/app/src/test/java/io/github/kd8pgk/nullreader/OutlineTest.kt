package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class OutlineTest {
    private fun p(at: Int, text: String) = Block("p", at = at, runs = listOf(Run(text)))
    private fun h(at: Int, level: Int, text: String) = Block("h", at = at, level = level, runs = listOf(Run(text)))

    @Test
    fun contentsListsHeadingsInOrder() {
        val c = Outline.contents(listOf(h(0, 1, "  Chapter   One "), p(10, "words"), h(50, 9, "Deep"), h(60, 2, "   ")))
        assertEquals(listOf("Chapter One", "Deep"), c.map { it.text })
        assertEquals(listOf(0, 50), c.map { it.at })
        assertEquals(listOf(1, 4), c.map { it.level })
    }

    @Test
    fun searchIgnoresCaseAndFindsEveryMatch() {
        val r = Outline.search(listOf(p(0, "The Cat sat."), p(20, "no match"), p(40, "cat and CAT")), "cat")
        assertEquals(listOf(0, 40, 40), r.hits.map { it.at })
        assertEquals("The Cat sat.", r.hits[0].text)
        assertTrue(!r.more)
    }

    @Test
    fun shortQueriesAndLongResultsAreLimited() {
        assertEquals(0, Outline.search(listOf(p(0, "aaa")), "a").hits.size)
        val many = Outline.search(listOf(p(0, "ab ".repeat(500))), "ab")
        assertEquals(Outline.MAX_HITS, many.hits.size)
        assertTrue(many.more)
    }

    @Test
    fun longTextIsCutAroundTheMatch() {
        val t = "x".repeat(200) + " needle " + "y".repeat(200)
        val s = Outline.search(listOf(p(0, t)), "needle").hits[0].text
        assertTrue(s.startsWith("…") && s.endsWith("…") && s.contains("needle") && s.length < 130)
    }
}
