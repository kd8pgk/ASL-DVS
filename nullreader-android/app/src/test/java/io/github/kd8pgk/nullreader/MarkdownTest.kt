package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Test

class MarkdownTest {
    private fun plain(b: Block) = Blocks.plain(b)

    @Test
    fun inlineStylesBecomeRuns() {
        val runs = Markdown.inline("a **bold** and *slanted* and `code` and [site](https://example.org)")
        assertEquals("a bold and slanted and code and site", runs.joinToString("") { it.text })
        assertTrue(runs.any { it.text == "bold" && it.b })
        assertTrue(runs.any { it.text == "slanted" && it.i })
        assertTrue(runs.any { it.text == "code" && it.code })
        assertTrue(runs.any { it.text == "site" && it.link == "https://example.org" })
    }

    @Test
    fun snakeCaseWordsAreNotItalic() {
        val runs = Markdown.inline("use snake_case_names here")
        assertEquals(1, runs.size)
        assertEquals("use snake_case_names here", runs[0].text)
    }

    @Test
    fun escapesAndPicturesAndTags() {
        assertEquals("*not bold*", Markdown.inline("\\*not bold\\*").joinToString("") { it.text })
        assertEquals("[picture: a cat]", Markdown.inline("![a cat](cat.png)").joinToString("") { it.text })
        assertEquals("hi", Markdown.inline("<span>hi</span>").joinToString("") { it.text })
    }

    @Test
    fun blocksAreRecognised() {
        val f = Markdown.formatMarkdown("# Title\n\nSome text\nmore text\n\n- one\n- two\n\n1. first\n\n> quoted\n\n```\ncode here\n```\n\n---\n\n| a | b |\n|---|---|\n| 1 | 2 |\n")
        assertEquals(listOf("h", "p", "li", "li", "li", "q", "pre", "hr", "row", "row"), f.blocks.map { it.t })
        assertEquals("Some text more text", plain(f.blocks[1]))
        assertEquals("•", f.blocks[2].mark)
        assertEquals("1.", f.blocks[4].mark)
        assertEquals("code here", f.blocks[6].text)
        assertEquals("1 | 2", plain(f.blocks[9]))
    }

    @Test
    fun setextHeadingsAndTasks() {
        val f = Markdown.formatMarkdown("Big\n===\n\nSmall\n---\n\n- [ ] todo\n- [x] done\n")
        assertEquals(listOf("h", "h", "li", "li"), f.blocks.map { it.t })
        assertEquals(1, f.blocks[0].level)
        assertEquals(2, f.blocks[1].level)
        assertEquals("☐", f.blocks[2].mark)
        assertEquals("☑", f.blocks[3].mark)
    }

    @Test
    fun blocksCarryTheirOffsetInTheText() {
        val text = "# Title\n\nbody text\n"
        val f = Markdown.formatMarkdown(text)
        assertEquals(0, f.blocks[0].at)
        assertEquals(text.indexOf("body"), f.blocks[1].at)
    }
}
