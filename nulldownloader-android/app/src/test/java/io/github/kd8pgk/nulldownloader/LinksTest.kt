package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class LinksTest {
    @Test
    fun webLinksOnlyNoPasswordsBareNamesGetHttps() {
        assertEquals("https://example.com/a.iso", Links.normalize("example.com/a.iso").first!!.url)
        assertEquals("https://example.com/", Links.normalize("https://example.com").first!!.url)
        assertEquals("http://example.com/a?b=1", Links.normalize("http://example.com/a?b=1#frag").first!!.url)
        assertEquals("https://example.com/x", Links.normalize("<https://example.com/x>").first!!.url)
        assertEquals("example.com:8080", Links.normalize("https://Example.com:8080/x").first!!.host)
        assertTrue(Links.normalize("file:///etc/passwd").second.contains("file links"))
        assertTrue(Links.normalize("javascript:alert(1)").second.contains("javascript links"))
        assertTrue(Links.normalize("https://u:p@example.com/").second.contains("password"))
        assertTrue(Links.normalize("https://e.com/" + "a".repeat(5000)).second.contains("too long"))
        assertEquals(listOf("a", "b", "c"), Links.split(" a\nb  c\t"))
    }

    @Test
    fun sharedTextGivesItsLinks() {
        val text = "Have a look: https://ex.com/a.iso, and also (https://ex.com/b.zip). nulldl:https://ex.com/c.pdf dsdl://https://ex.com/d plain text ftp://x"
        assertEquals(listOf("https://ex.com/a.iso", "https://ex.com/b.zip", "https://ex.com/c.pdf", "https://ex.com/d"), Links.shared(text))
        assertEquals(Links.MAX_SHARED, Links.shared((1..80).joinToString(" ") { "https://ex.com/$it" }).size)
    }

    @Test
    fun nulldlAndOldDsdlLinks() {
        assertEquals("https://ex.com/a", Links.fromArg("nulldl:https://ex.com/a"))
        assertEquals("https://ex.com/b", Links.fromArg("nulldl://https://ex.com/b"))
        assertEquals("https://ex.com/c", Links.fromArg("dsdl:https%3A%2F%2Fex.com%2Fc"))
        assertEquals("", Links.fromArg("nulldl:javascript:alert(1)"))
        assertEquals("", Links.fromArg("file:///etc/passwd"))
        assertEquals("", Links.fromArg("--inspect"))
    }

    @Test
    fun servicesThatForbidDownloadingAreDeclined() {
        assertTrue(Links.notAllowed("https://www.youtube.com/watch?v=x")!!.message.contains("YouTube Studio"))
        assertEquals("YouTube", Links.notAllowed("https://youtu.be/x")!!.name)
        assertNotNull(Links.notAllowed("https://open.spotify.com/x"))
        assertNull(Links.notAllowed("https://rr3---sn.googlevideo.com/videoplayback"))
        assertNull(Links.notAllowed("https://notyoutube.com/x"))
    }

    @Test
    fun namesCannotClimbOutOrHide() {
        assertEquals("passwd", Names.safe("../../etc/passwd"))
        assertEquals("win.ini", Names.safe("..\\..\\win.ini"))
        assertEquals("bashrc", Names.safe(".bashrc"))
        assertEquals("evilgnp.exe", Names.safe("evil‮gnp.exe"))
        assertEquals("a_b_c_.txt", Names.safe("a:b*c?.txt"))
        assertEquals("download", Names.safe(""))
        val long = Names.safe("x".repeat(300) + ".tar.gz")
        assertEquals(140, long.length)
        assertTrue(long.endsWith(".gz"))
        assertEquals("My File.iso", Names.fromUrl("https://ex.com/dir/My%20File.iso?x=1"))
        assertEquals("ex.com", Names.fromUrl("https://ex.com/"))
        assertEquals("a b.pdf", Names.fromDisposition("attachment; filename=\"a b.pdf\""))
        assertEquals("€ rates.pdf", Names.fromDisposition("attachment; filename*=UTF-8''%E2%82%AC%20rates.pdf"))
        assertEquals("plain.zip", Names.fromDisposition("attachment; filename=plain.zip; size=3"))
        assertEquals("a-2.txt", Names.unique("a.txt") { it == "a.txt" })
    }
}
