package io.github.kd8pgk.nullreader.reflow

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File
import java.security.MessageDigest

class ReflowTest {
    @Test
    fun onlyKnownAssetsAreServed() {
        assertEquals("engine/engine.html", Routes.assetFor("/engine.html"))
        assertEquals("engine/reflow.js", Routes.assetFor("/reflow.js"))
        assertEquals("pdfjs/pdf.min.mjs", Routes.assetFor("/pdfjs/pdf.min.mjs"))
        assertEquals("pdfjs/cmaps/78-H.bcmap", Routes.assetFor("/cmaps/78-H.bcmap"))
        assertEquals("pdfjs/standard_fonts/FoxitFixed.pfb", Routes.assetFor("/standard_fonts/FoxitFixed.pfb"))
        assertEquals("pdfjs/wasm/qcms_bg.wasm", Routes.assetFor("/wasm/qcms_bg.wasm"))
        assertNull(Routes.assetFor("/../AndroidManifest.xml"))
        assertNull(Routes.assetFor("/pdfjs/../../x"))
        assertNull(Routes.assetFor("/pdfjs//x"))
        assertNull(Routes.assetFor("/etc/passwd"))
        assertNull(Routes.assetFor("/pdfjs/a b"))
        assertNull(Routes.assetFor("/"))
        assertNull(Routes.assetFor(null))
        assertNull(Routes.assetFor("/engine.html?x=1"))
    }

    @Test
    fun typesAreRight() {
        assertEquals("text/html", Routes.mimeFor("engine/engine.html"))
        assertEquals("text/javascript", Routes.mimeFor("pdfjs/pdf.min.mjs"))
        assertEquals("text/javascript", Routes.mimeFor("engine/engine.js"))
        assertEquals("application/wasm", Routes.mimeFor("pdfjs/wasm/a.wasm"))
        assertEquals("application/octet-stream", Routes.mimeFor("pdfjs/cmaps/a.bcmap"))
    }

    @Test
    fun theContentPolicyIsClosed() {
        assertTrue(Routes.CSP.startsWith("default-src 'none'"))
        assertFalse(Routes.CSP.contains("unsafe-inline"))
        assertFalse(Routes.CSP.contains("http"))
        assertFalse(Routes.CSP.contains("*"))
    }

    @Test
    fun onlyOneJsonLineAtATimeIsAccepted() {
        assertTrue(Lines.accept("{\"t\":\"p\",\"text\":\"hi\",\"at\":0}"))
        assertFalse(Lines.accept(null))
        assertFalse(Lines.accept(""))
        assertFalse(Lines.accept("[1]"))
        assertFalse(Lines.accept("{\"a\":1}\n{\"b\":2}"))
        assertFalse(Lines.accept("{\"a\":\"x\r\"}"))
        assertFalse(Lines.accept("{" + "x".repeat(Lines.MAX_LINE) + "}"))
    }

    @Test
    fun errorCodesAreKnown() {
        assertEquals("password", Lines.code("password"))
        assertEquals("empty", Lines.code("empty"))
        assertEquals("unreadable", Lines.code("<script>"))
        assertEquals("unreadable", Lines.code(null))
    }

    @Test
    fun onlyNullReaderMayAsk() {
        assertTrue(Caller.packageOk("io.github.kd8pgk.nullreader"))
        assertFalse(Caller.packageOk("io.github.kd8pgk.nullreader.evil"))
        assertFalse(Caller.packageOk(null))
        assertTrue(Caller.dataOk("content", "io.github.kd8pgk.nullreader.pdf", "/book"))
        assertFalse(Caller.dataOk("file", "io.github.kd8pgk.nullreader.pdf", "/book"))
        assertFalse(Caller.dataOk("content", "com.other.provider", "/book"))
        assertFalse(Caller.dataOk("content", "io.github.kd8pgk.nullreader.pdf", "/other"))
        assertFalse(Signer.allMatch(emptyList(), Signer.NULL_READER_CERT))
        assertTrue(Signer.allMatch(listOf(Signer.NULL_READER_CERT), Signer.NULL_READER_CERT))
        assertFalse(Signer.allMatch(listOf(Signer.NULL_READER_CERT, "00"), Signer.NULL_READER_CERT))
    }

    @Test
    fun webViewVersionsAreCompared() {
        assertTrue(WebViewVersion.ok("126.0.6478.122"))
        assertTrue(WebViewVersion.ok("120.0.0.0"))
        assertFalse(WebViewVersion.ok("90.0.4430.91"))
        assertFalse(WebViewVersion.ok(null))
        assertFalse(WebViewVersion.ok("abc"))
    }

    @Test
    fun theBundledPdfJsIsTheOneThatWasChecked() {
        val root = File("src/main/assets/pdfjs")
        val manifest = File(root, "MANIFEST.json").readText()
        val listed = Regex("\"([^\"]+)\": \"([0-9a-f]{64})\"").findAll(manifest.substringAfter("\"files\"")).associate { it.groupValues[1] to it.groupValues[2] }
        assertTrue(listed.size > 100)
        val actual = root.walkTopDown().filter { it.isFile && it.name != "MANIFEST.json" }.map { it.relativeTo(root).path.replace(File.separatorChar, '/') }.toSet()
        assertEquals(listed.keys, actual)
        for ((name, sha) in listed) {
            val digest = MessageDigest.getInstance("SHA-256").digest(File(root, name).readBytes())
            assertEquals(name, sha, digest.joinToString("") { String.format("%02x", it.toInt() and 0xff) })
        }
    }
}
