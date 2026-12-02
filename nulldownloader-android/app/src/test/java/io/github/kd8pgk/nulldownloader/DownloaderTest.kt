package io.github.kd8pgk.nulldownloader

import com.sun.net.httpserver.HttpServer
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.ByteArrayInputStream
import java.io.ByteArrayOutputStream
import java.net.InetSocketAddress
import java.nio.file.Files

class DownloaderTest {
    private fun pdf() = "%PDF-1.4\n1 0 obj << /Type /Catalog /Pages 2 0 R >> endobj\n2 0 obj << /Type /Pages /Kids [3 0 R] /Count 1 >> endobj\n3 0 obj << /Type /Page /Parent 2 0 R >> endobj\ntrailer << /Root 1 0 R >>\n%%EOF\n".toByteArray(Charsets.ISO_8859_1)

    @Test
    fun aFileIsFetchedMovedToQuarantineAndChecked() {
        val elf = byteArrayOf(0x7f, 0x45, 0x4c, 0x46, 2, 1, 1, 0) + ByteArray(400)
        val server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            val data = if (ex.requestURI.path == "/invoice.pdf") elf else pdf()
            ex.responseHeaders.add("Content-Type", "application/pdf")
            ex.sendResponseHeaders(200, data.size.toLong())
            ex.responseBody.write(data)
            ex.close()
        }
        server.start()
        val dir = Files.createTempDirectory("ndm-dl").toFile()
        try {
            val checking = mutableListOf<Int>()
            val d = Downloader(dir, Meter(), { false }, { true }, {}, { checking += it }, { it })
            val base = "http://127.0.0.1:${server.address.port}"
            val good = Item(1, "$base/report.pdf", "127.0.0.1", "report.pdf")
            val r = d.run(good)!!
            assertEquals(DownloadQueue.READY, r.state)
            assertEquals("clean", r.verdict)
            assertEquals("PDF", r.label)
            assertEquals("report.pdf", r.name)
            assertEquals(Quarantine.sha256(d.heldOf(good)), r.sha)
            assertFalse(d.partOf(good).exists())
            assertEquals(listOf(1), checking)
            val bad = Item(2, "$base/invoice.pdf", "127.0.0.1", "invoice.pdf")
            val rb = d.run(bad)!!
            assertEquals("held", rb.verdict)
            d.discard(bad)
            assertFalse(d.heldOf(bad).exists())
        } finally {
            server.stop(0)
            dir.deleteRecursively()
        }
    }

    @Test
    fun copyingHashesWhatItWrites() {
        val data = ByteArray(200_000) { (it % 251).toByte() }
        val out = ByteArrayOutputStream()
        val sha = Downloader.copyHashed(ByteArrayInputStream(data), out)
        assertTrue(out.toByteArray().contentEquals(data))
        assertEquals(sha, Downloader.hashOf(ByteArrayInputStream(data)))
    }
}
