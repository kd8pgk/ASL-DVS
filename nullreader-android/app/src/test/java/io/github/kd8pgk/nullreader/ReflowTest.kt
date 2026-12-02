package io.github.kd8pgk.nullreader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.BufferedReader
import java.io.StringReader

class ReflowTest {
    @Test
    fun aLineBecomesAHeadingOrAParagraph() {
        val h = Reflow.parse("{\"t\":\"h\",\"level\":1,\"text\":\"Chapter One\",\"at\":0}")!!
        assertEquals("h", h.t)
        assertEquals(1, h.level)
        assertEquals("Chapter One", h.text)
        assertEquals(0, h.at)
        val p = Reflow.parse("{\"t\":\"p\",\"level\":0,\"text\":\"  Some words.  \",\"at\":10000}")!!
        assertEquals("p", p.t)
        assertEquals("Some words.", p.text)
        assertEquals(10000, p.at)
        assertEquals(2, Reflow.parse("{\"t\":\"h\",\"level\":0,\"text\":\"A\",\"at\":1}")!!.level)
        assertEquals(4, Reflow.parse("{\"t\":\"h\",\"level\":9,\"text\":\"A\",\"at\":1}")!!.level)
    }

    @Test
    fun badLinesAreDropped() {
        assertNull(Reflow.parse("not json"))
        assertNull(Reflow.parse("{\"t\":\"script\",\"text\":\"x\",\"at\":1}"))
        assertNull(Reflow.parse("{\"t\":\"p\",\"text\":\"   \",\"at\":1}"))
        assertNull(Reflow.parse("{\"t\":\"p\",\"text\":\"x\",\"at\":-5}"))
        assertNull(Reflow.parse("{\"t\":\"p\",\"text\":\"x\",\"at\":1.5}"))
        assertNull(Reflow.parse("{\"t\":\"p\",\"text\":\"x\",\"at\":99999999999}"))
        assertNull(Reflow.parse("{\"t\":\"p\",\"text\":\"x\"}"))
    }

    @Test
    fun aLongParagraphIsCut() {
        val b = Reflow.parse("{\"t\":\"p\",\"text\":\"${"a".repeat(30000)}\",\"at\":1}")
        assertNotNull(b)
        assertEquals(Reflow.MAX_TEXT, b!!.text.length)
    }

    @Test
    fun aWholeAnswerIsReadInOrder() {
        val text = listOf(
            "{\"t\":\"h\",\"level\":1,\"text\":\"One\",\"at\":0}",
            "garbage",
            "{\"t\":\"p\",\"level\":0,\"text\":\"first\",\"at\":500}",
            "{\"t\":\"p\",\"level\":0,\"text\":\"goes backwards\",\"at\":100}",
            "{\"t\":\"p\",\"level\":0,\"text\":\"second\",\"at\":10000}",
        ).joinToString("\n")
        val list = Reflow.parseAll(BufferedReader(StringReader(text)))
        assertEquals(listOf("One", "first", "second"), list.map { it.text })
    }

    @Test
    fun onlyTheExpectedResultAddressIsTaken() {
        assertEquals("content://io.github.kd8pgk.nullreader.reflow.result/out", Reflow.RESULT)
        assertEquals("io.github.kd8pgk.nullreader.reflow", Reflow.PACKAGE)
        assertEquals("io.github.kd8pgk.nullreader.reflow.ReflowActivity", Reflow.ACTIVITY)
    }

    @Test
    fun errorCodesBecomeMessages() {
        assertNull(Reflow.message(null))
        assertNull(Reflow.message(""))
        assertTrue(Reflow.message("empty")!!.contains("no text"))
        assertTrue(Reflow.message("password")!!.contains("password"))
        assertTrue(Reflow.message("webview")!!.contains("WebView"))
        assertTrue(Reflow.message("toolong")!!.contains("pages"))
        assertEquals("Reflow could not read this PDF", Reflow.message("<b>x</b>"))
    }

    @Test
    fun thePeerKeyIsWhatTheOtherAppIsSignedWith() {
        assertEquals(64, Signer.REFLOW_CERT.length)
        assertTrue(Signer.allMatch(listOf(Signer.REFLOW_CERT), Signer.REFLOW_CERT))
        assertFalse(Signer.allMatch(emptyList(), Signer.REFLOW_CERT))
        assertFalse(Signer.allMatch(listOf(Signer.REFLOW_CERT, "00"), Signer.REFLOW_CERT))
    }
}
