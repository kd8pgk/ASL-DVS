package io.github.kd8pgk.nulldownloader

import com.sun.net.httpserver.HttpExchange
import com.sun.net.httpserver.HttpServer
import org.junit.After
import org.junit.Assert.assertArrayEquals
import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test
import java.io.File
import java.net.InetSocketAddress
import java.nio.file.Files
import java.util.Collections
import java.util.concurrent.atomic.AtomicInteger
import kotlin.random.Random

class FetcherTest {
    private val body = Random(7).nextBytes(300 * 1024)
    private lateinit var server: HttpServer
    private lateinit var base: String
    private lateinit var dir: File
    private val seen = Collections.synchronizedList(mutableListOf<Map<String, String>>())
    private val handlers = HashMap<String, (HttpExchange) -> Unit>()

    @Before
    fun up() {
        dir = Files.createTempDirectory("ndm-fetch").toFile()
        server = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        server.createContext("/") { ex ->
            seen += mapOf("path" to ex.requestURI.toString(), "range" to (ex.requestHeaders.getFirst("Range") ?: ""), "ifrange" to (ex.requestHeaders.getFirst("If-Range") ?: ""), "cookie" to (ex.requestHeaders.getFirst("Cookie") ?: ""))
            try {
                (handlers[ex.requestURI.path] ?: { e -> serveRange(e, body) })(ex)
            } catch (e: Exception) {
            } finally {
                ex.close()
            }
        }
        server.start()
        base = "http://127.0.0.1:${server.address.port}"
    }

    @After
    fun down() {
        server.stop(0)
        dir.deleteRecursively()
    }

    private fun serveRange(ex: HttpExchange, data: ByteArray, etag: String = "\"v1\"") {
        val m = Regex("^bytes=(\\d+)-(\\d*)$").find(ex.requestHeaders.getFirst("Range") ?: "")
        val ifRange = ex.requestHeaders.getFirst("If-Range")
        ex.responseHeaders.add("ETag", etag)
        if (m != null && (ifRange == null || ifRange == etag)) {
            val start = m.groupValues[1].toInt()
            val end = if (m.groupValues[2].isNotEmpty()) minOf(m.groupValues[2].toInt(), data.size - 1) else data.size - 1
            if (start >= data.size) {
                ex.responseHeaders.add("Content-Range", "bytes */${data.size}")
                ex.sendResponseHeaders(416, -1)
                return
            }
            ex.responseHeaders.add("Content-Range", "bytes $start-$end/${data.size}")
            ex.sendResponseHeaders(206, (end - start + 1).toLong())
            ex.responseBody.write(data, start, end - start + 1)
            return
        }
        ex.responseHeaders.add("Content-Disposition", "attachment; filename=\"../../evil name.bin\"")
        ex.sendResponseHeaders(200, data.size.toLong())
        ex.responseBody.write(data)
    }

    private fun deps(slow: Boolean = false, piece: Long = 256L * 1024, stallMs: Int = 60000, room: (Long) -> Boolean = { true }) =
        FetchDeps(slow = { slow }, pieceBytes = piece, stallMs = stallMs, backoffMs = { 20L }, slowRetryMs = 50L, room = room)

    private var n = 0
    private fun file(): File {
        n += 1
        return File(dir, "$n.part")
    }

    @Test
    fun aPlainFileArrivesWholeWithItsName() {
        val job = FetchJob("$base/f.bin")
        val f = file()
        assertTrue(Fetcher(deps()).fetch(job, f).ok)
        assertArrayEquals(body, f.readBytes())
        assertEquals(body.size.toLong(), job.total)
        assertEquals("\"v1\"", job.validator)
        assertEquals("../../evil name.bin", job.serverName)
    }

    @Test
    fun aDroppedLineResumesWithRangeAndIfRange() {
        val first = AtomicInteger(0)
        handlers["/drop.bin"] = { ex ->
            if (first.getAndIncrement() == 0) {
                ex.responseHeaders.add("ETag", "\"v1\"")
                ex.sendResponseHeaders(200, body.size.toLong())
                ex.responseBody.write(body, 0, 100 * 1024)
                ex.responseBody.flush()
                Thread.sleep(50)
                throw RuntimeException("drop")
            } else serveRange(ex, body)
        }
        val job = FetchJob("$base/drop.bin")
        val f = file()
        assertTrue(Fetcher(deps()).fetch(job, f).ok)
        assertArrayEquals(body, f.readBytes())
        val drops = seen.filter { it["path"] == "/drop.bin" }
        assertTrue(drops.size >= 2)
        assertEquals("", drops[0]["range"])
        assertTrue(Regex("^bytes=\\d+-$").matches(drops.last()["range"]!!))
        assertEquals("\"v1\"", drops.last()["ifrange"])
    }

    @Test
    fun aChangedFileStartsOver() {
        val newer = Random(9).nextBytes(200 * 1024)
        handlers["/f.bin"] = { ex -> serveRange(ex, newer, "\"v2\"") }
        val f = file()
        f.writeBytes(body.copyOfRange(0, 50000))
        val job = FetchJob("$base/f.bin").also { it.got = 50000; it.validator = "\"v1\"" }
        assertTrue(Fetcher(deps()).fetch(job, f).ok)
        assertArrayEquals(newer, f.readBytes())
    }

    @Test
    fun aWrongPartIsNotTrusted() {
        val wrong = AtomicInteger(0)
        handlers["/f.bin"] = { ex ->
            if (ex.requestHeaders.getFirst("Range") != null && wrong.getAndIncrement() == 0) {
                ex.responseHeaders.add("Content-Range", "bytes 0-9/${body.size}")
                ex.sendResponseHeaders(206, 10)
                ex.responseBody.write(body, 0, 10)
            } else serveRange(ex, body)
        }
        val f = file()
        f.writeBytes(body.copyOfRange(0, 1000))
        val job = FetchJob("$base/f.bin").also { it.got = 1000; it.validator = "\"v1\"" }
        assertTrue(Fetcher(deps()).fetch(job, f).ok)
        assertArrayEquals(body, f.readBytes())
    }

    @Test
    fun aSlowLineFetchesInPieces() {
        val job = FetchJob("$base/f.bin")
        val f = file()
        assertTrue(Fetcher(deps(slow = true, piece = 100L * 1024)).fetch(job, f).ok)
        assertArrayEquals(body, f.readBytes())
        assertEquals(listOf("bytes=0-102399", "bytes=102400-204799", "bytes=204800-307199"), seen.map { it["range"] })
    }

    @Test
    fun aServerWithoutRangesStillWorksOnASlowLine() {
        handlers["/f.bin"] = { ex ->
            ex.sendResponseHeaders(200, body.size.toLong())
            ex.responseBody.write(body)
        }
        val f = file()
        assertTrue(Fetcher(deps(slow = true, piece = 100L * 1024)).fetch(FetchJob("$base/f.bin"), f).ok)
        assertArrayEquals(body, f.readBytes())
    }

    @Test
    fun busyAnswersAreRetriedRefusalsAndSignInsAreNot() {
        val calls = AtomicInteger(0)
        handlers["/busy"] = { ex -> if (calls.incrementAndGet() < 3) ex.sendResponseHeaders(503, -1) else serveRange(ex, body) }
        handlers["/gone"] = { ex -> ex.sendResponseHeaders(404, -1) }
        handlers["/login"] = { ex -> ex.sendResponseHeaders(401, -1) }
        assertTrue(Fetcher(deps()).fetch(FetchJob("$base/busy"), file()).ok)
        assertEquals(3, calls.get())
        val gone = Fetcher(deps()).fetch(FetchJob("$base/gone"), file())
        assertFalse(gone.ok)
        assertTrue(gone.reason.contains("404"))
        assertTrue(Fetcher(deps()).fetch(FetchJob("$base/login"), file()).login)
    }

    @Test
    fun aStalledLineIsPickedUpAgain() {
        val first = AtomicInteger(0)
        handlers["/stall.bin"] = { ex ->
            if (first.getAndIncrement() == 0) {
                ex.responseHeaders.add("ETag", "\"v1\"")
                ex.sendResponseHeaders(200, body.size.toLong())
                ex.responseBody.write(body, 0, 64 * 1024)
                ex.responseBody.flush()
                Thread.sleep(1500)
            } else serveRange(ex, body)
        }
        val f = file()
        assertTrue(Fetcher(deps(stallMs = 300)).fetch(FetchJob("$base/stall.bin"), f).ok)
        assertArrayEquals(body, f.readBytes())
    }

    @Test
    fun redirectsAreFollowedSafelyAndASignInNeverLeavesItsSite() {
        assertEquals("the redirect drops https", Fetcher.redirectProblem("https://a.example/x", "http://b.example/y"))
        assertEquals("the redirect leaves the web", Fetcher.redirectProblem("https://a.example/x", "file:///etc/passwd"))
        assertEquals("the redirect carries a password", Fetcher.redirectProblem("https://a.example/x", "https://u:p@b.example/"))
        assertEquals("", Fetcher.redirectProblem("https://a.example/x", "/y"))
        val other = HttpServer.create(InetSocketAddress("127.0.0.1", 0), 0)
        val otherCookies = Collections.synchronizedList(mutableListOf<String>())
        other.createContext("/") { ex ->
            otherCookies += ex.requestHeaders.getFirst("Cookie") ?: ""
            serveRange(ex, body)
            ex.close()
        }
        other.start()
        try {
            handlers["/hop"] = { ex ->
                ex.responseHeaders.add("Location", "/f.bin")
                ex.sendResponseHeaders(302, -1)
            }
            handlers["/away"] = { ex ->
                ex.responseHeaders.add("Location", "http://localhost:${other.address.port}/f.bin")
                ex.sendResponseHeaders(302, -1)
            }
            handlers["/loop"] = { ex ->
                ex.responseHeaders.add("Location", "/loop")
                ex.sendResponseHeaders(302, -1)
            }
            val secret = "Cookie" to "sid=ok"
            val hop = FetchJob("$base/hop")
            assertTrue(Fetcher(deps()).fetch(hop, file(), secret).ok)
            assertEquals("$base/f.bin", hop.finalUrl)
            assertEquals("sid=ok", seen.last { it["path"] == "/f.bin" }["cookie"])
            assertTrue(Fetcher(deps()).fetch(FetchJob("$base/away"), file(), secret).ok)
            assertEquals("", otherCookies.last())
            val loop = Fetcher(deps()).fetch(FetchJob("$base/loop"), file())
            assertFalse(loop.ok)
            assertTrue(loop.reason.contains("too many redirects"))
        } finally {
            other.stop(0)
        }
    }

    @Test
    fun noRoomIsRefusedBeforeTheFirstByte() {
        val f = file()
        val r = Fetcher(deps(room = { false })).fetch(FetchJob("$base/f.bin"), f)
        assertFalse(r.ok)
        assertTrue(r.room)
        assertEquals(0L, f.length())
    }

    @Test
    fun stoppingKeepsWhatArrivedForALaterResume() {
        handlers["/slow.bin"] = { ex ->
            if (ex.requestHeaders.getFirst("Range") == null) {
                ex.responseHeaders.add("ETag", "\"v1\"")
                ex.sendResponseHeaders(200, body.size.toLong())
                ex.responseBody.write(body, 0, 80 * 1024)
                ex.responseBody.flush()
                Thread.sleep(3000)
            } else serveRange(ex, body)
        }
        val job = FetchJob("$base/slow.bin")
        val f = file()
        val fetcher = Fetcher(deps())
        var r: FetchResult? = null
        val t = Thread { r = fetcher.fetch(job, f) }
        t.start()
        val until = System.currentTimeMillis() + 3000
        while (job.got < 80 * 1024 && System.currentTimeMillis() < until) Thread.sleep(10)
        fetcher.stop()
        t.join(5000)
        assertTrue(r!!.stopped)
        assertEquals(80L * 1024, job.got)
        assertTrue(Fetcher(deps()).fetch(job, f).ok)
        assertArrayEquals(body, f.readBytes())
    }
}
