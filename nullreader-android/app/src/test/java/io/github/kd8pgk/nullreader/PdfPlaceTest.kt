package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class PdfPlaceTest {
    @Test
    fun aPlaceIsAPageAndAPositionOnIt() {
        assertEquals(0, PdfPlace.at(0, 0.0))
        assertEquals(30000 + 2500, PdfPlace.at(3, 0.25))
        assertEquals(9999, PdfPlace.at(0, 1.0))
        assertEquals(3, PdfPlace.page(32500))
        assertEquals(0.25, PdfPlace.into(32500), 0.0001)
        assertEquals(0, PdfPlace.page(-5))
        assertEquals(0.0, PdfPlace.into(-5), 0.0)
        assertEquals(120000, PdfPlace.length(12))
    }

    @Test
    fun placesRoundTrip() {
        for (page in listOf(0, 1, 17, 999)) {
            for (into in listOf(0.0, 0.1, 0.5, 0.9)) {
                val at = PdfPlace.at(page, into)
                assertEquals(page, PdfPlace.page(at))
                assertEquals(into, PdfPlace.into(at), 0.0001)
            }
        }
    }

    @Test
    fun pageHeightFollowsTheShapeOfThePage() {
        assertEquals(1528, PdfPlace.pageHeight(1080, 595, 842))
        assertEquals(1080, PdfPlace.pageHeight(1080, 0, 0))
        assertEquals(1, PdfPlace.pageHeight(1, 1000, 1))
    }

    @Test
    fun zoomStaysInRange() {
        assertEquals(125, PdfPlace.zoomStep(100, 1))
        assertEquals(100, PdfPlace.zoomStep(100, -1))
        assertEquals(200, PdfPlace.zoomStep(200, 1))
        assertEquals(175, PdfPlace.zoomStep(200, -1))
    }

    @Test
    fun aPdfIsRecognisedByItsHead() {
        assertTrue(PdfPlace.isPdf("%PDF-1.7\n".toByteArray()))
        assertTrue(PdfPlace.isPdf(("junk".repeat(50) + "%PDF-1.4").toByteArray()))
        assertFalse(PdfPlace.isPdf("hello".toByteArray()))
        assertFalse(PdfPlace.isPdf(("x".repeat(1100) + "%PDF-").toByteArray()))
    }
}
