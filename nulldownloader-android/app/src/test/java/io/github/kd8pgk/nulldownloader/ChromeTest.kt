package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class ChromeTest {
    @Test
    fun aDeliberateItemNeedsARealTouch() {
        assertFalse(Chrome.touchOk(deliberate = true, touched = false, exploring = false))
        assertTrue(Chrome.touchOk(deliberate = true, touched = true, exploring = false))
    }

    @Test
    fun touchExplorationStillWorks() {
        assertTrue(Chrome.touchOk(deliberate = true, touched = false, exploring = true))
    }

    @Test
    fun ordinaryItemsNeedNothing() {
        assertTrue(Chrome.touchOk(deliberate = false, touched = false, exploring = false))
    }
}
