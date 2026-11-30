package io.github.kd8pgk.nullbrowser

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class SiteTest {
    private class Clock {
        var t = 0L
    }

    private fun dog(clock: Clock, flags: MutableList<Pair<String, String>>) = Watchdog({ clock.t }) { site, why -> flags.add(Pair(site, why)) }

    @Test
    fun twoDisguisedFilesInTwoMinutesFlagTheSiteButTwoFarApartDoNot() {
        val c = Clock()
        val flags = ArrayList<Pair<String, String>>()
        val w = dog(c, flags)
        w.noteFakeFile("a.test")
        c.t = 60_000
        w.noteFakeFile("a.test")
        assertEquals(listOf(Pair("a.test", "sent disguised files repeatedly")), flags)
        c.t = 400_000
        w.noteFakeFile("b.test")
        c.t = 600_000
        w.noteFakeFile("b.test")
        assertEquals(1, flags.size)
        w.noteFakeFile("")
        assertEquals(1, flags.size)
    }

    @Test
    fun threePopupCapHitsInHalfAMinuteFlagTheSite() {
        val c = Clock()
        val flags = ArrayList<Pair<String, String>>()
        val w = dog(c, flags)
        w.notePopupCapped("a.test")
        c.t = 10_000
        w.notePopupCapped("a.test")
        assertTrue(flags.isEmpty())
        c.t = 20_000
        w.notePopupCapped("a.test")
        assertEquals("kept opening pop-ups after being capped", flags[0].second)
        c.t = 100_000
        w.notePopupCapped("a.test")
        assertEquals(1, flags.size)
    }

    @Test
    fun fifteenDifferentHostsInTenSecondsFlagTheCurrentSiteOnly() {
        val c = Clock()
        val flags = ArrayList<Pair<String, String>>()
        val w = dog(c, flags)
        for (i in 0 until 14) w.noteSubresource("a.test", "h$i.test")
        w.noteSubresource("a.test", "h0.test")
        assertTrue(flags.isEmpty())
        w.noteSubresource("a.test", "h14.test")
        assertEquals("contacted many different hosts at once", flags[0].second)
        c.t = 20_000
        for (i in 0 until 14) w.noteSubresource("a.test", "g$i.test")
        assertEquals(1, flags.size)
        for (i in 0 until 14) w.noteSubresource("b.test", "k$i.test")
        assertEquals(1, flags.size)
    }

    private val export = """
        <!DOCTYPE NETSCAPE-Bookmark-file-1><DL><p>
        <DT><A HREF="https://example.com/a?x=1&amp;y=2" ADD_DATE="1">Example &amp; <b>One</b></A>
        <DT><a href='http://plain.test/'>Plain</a>
        <DT><A HREF="javascript:alert(1)">Bad</A>
        <DT><A HREF="file:///etc/passwd">File</A>
        <DT><A HREF="https://example.com/a?x=1&amp;y=2">Dup</A>
        <DT><A HREF=https://bare.test/p>   </A>
        </DL>
    """.trimIndent()

    @Test
    fun aBookmarksExportKeepsOnlyWebAddressesOnceEach() {
        val found = Bookmarks.parse(export)
        assertEquals(listOf("https://example.com/a?x=1&y=2", "http://plain.test/", "https://bare.test/p"), found.map { it.first })
        assertEquals("Example & One", found[0].second)
        assertEquals("https://bare.test/p", found[2].second)
        assertTrue(Bookmarks.parse(null).isEmpty())
    }

    @Test
    fun theBookmarkListMergesCapsAndRemoves() {
        val list = BookmarkList()
        val (added, full) = list.import(Bookmarks.parse(export))
        assertEquals(3, added)
        assertFalse(full)
        assertEquals(0, list.import(Bookmarks.parse(export)).first)
        assertTrue(list.remove(list.all()[0].id))
        assertEquals(2, list.size())
        val many = (0 until 600).map { Pair("https://x.test/$it", "t$it") }
        val r = BookmarkList().also { it.import(many) }
        assertEquals(Bookmarks.MAX_BOOKMARKS, r.size())
        assertTrue(BookmarkList().import(many).second)
    }
}
