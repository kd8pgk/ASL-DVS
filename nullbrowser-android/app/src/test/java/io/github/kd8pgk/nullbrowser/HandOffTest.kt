package io.github.kd8pgk.nullbrowser

import org.junit.Assert.assertEquals
import org.junit.Test

class HandOffTest {
    @Test
    fun onlyPlainWebLinksAreSent() {
        val got = HandOff.linksFor(
            listOf(
                "https://a.example/f.pdf#page=2",
                "http://b.example/x.mp3",
                "https://a.example/f.pdf",
                "javascript:alert(1)",
                "file:///sdcard/x",
                "about:blank",
                "https://u:p@c.example/y",
                null,
                "  ",
                "https://" + "a".repeat(5000) + ".example/",
            ),
        )
        assertEquals(listOf("https://a.example/f.pdf", "http://b.example/x.mp3"), got)
    }

    @Test
    fun aSignInMustBeOneModestLine() {
        assertEquals("sid=1; t=2", HandOff.cleanSignIn("  sid=1; t=2 "))
        assertEquals(null, HandOff.cleanSignIn(null))
        assertEquals(null, HandOff.cleanSignIn(""))
        assertEquals(null, HandOff.cleanSignIn("a=1\nb=2"))
        assertEquals(null, HandOff.cleanSignIn("a".repeat(HandOff.MAX_SIGNIN + 1)))
        assertEquals("a.example", HandOff.hostOf("https://a.example/x"))
    }

    @Test
    fun theKeyCheckWantsEverySignerToMatch() {
        val ours = Signer.NULL_DOWNLOADER_CERT
        assertEquals(true, Signer.allMatch(listOf(ours), ours))
        assertEquals(false, Signer.allMatch(emptyList(), ours))
        assertEquals(false, Signer.allMatch(listOf(ours, "00"), ours))
        assertEquals("e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855", Signer.digest(ByteArray(0)))
        assertEquals(64, Signer.NULL_BROWSER_CERT.length)
    }

    @Test
    fun atMostFiftyGo() {
        assertEquals(HandOff.MAX_LINKS, HandOff.linksFor((1..80).map { "https://a.example/$it" }).size)
    }
}
