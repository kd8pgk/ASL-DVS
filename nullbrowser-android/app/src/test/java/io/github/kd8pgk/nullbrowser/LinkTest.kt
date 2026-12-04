package io.github.kd8pgk.nullbrowser

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class LinkTest {
    @Test
    fun aJumpWithinThePageIsFree() {
        assertTrue(Sites.sameDocument("https://a.example/page?x=1", "https://a.example/page?x=1#top"))
        assertTrue(Sites.sameDocument("https://a.example/page#one", "https://a.example/page#two"))
    }

    @Test
    fun anotherPageIsALink() {
        assertFalse(Sites.sameDocument("https://a.example/page", "https://a.example/other#top"))
        assertFalse(Sites.sameDocument("https://a.example/page", "https://a.example/page"))
        assertFalse(Sites.sameDocument(null, "https://a.example/#x"))
        assertFalse(Sites.sameDocument("", "https://a.example/#x"))
    }
}
