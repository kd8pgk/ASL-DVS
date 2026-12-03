package io.github.kd8pgk.nulldownloader

import java.io.File
import java.io.IOException
import java.io.RandomAccessFile
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.util.concurrent.atomic.AtomicBoolean
import java.util.concurrent.atomic.AtomicReference

class FetchJob(val url: String) {
    @Volatile var got = 0L
    @Volatile var total = 0L
    @Volatile var validator = ""
    @Volatile var type = ""
    @Volatile var serverName = ""
    @Volatile var finalUrl = ""
    @Volatile var rate = 0L
    @Volatile var retryReason = ""
    @Volatile var retryAt = 0L
}

class FetchResult(val ok: Boolean, val reason: String = "", val login: Boolean = false, val room: Boolean = false, val stopped: Boolean = false)

class FetchDeps(
    val meter: Meter = Meter(),
    val slow: () -> Boolean = { false },
    val room: (Long) -> Boolean = { true },
    val onProgress: () -> Unit = {},
    val now: () -> Long = { System.currentTimeMillis() },
    val stallMs: Int = 60000,
    val connectMs: Int = 30000,
    val pieceBytes: Long = 256L * 1024,
    val backoffMs: (Int) -> Long = { Slow.backoffMs(it) },
    val slowRetryMs: Long = 5L * 60 * 1000,
    val userAgent: String = "NullDownloaderMobile",
)

class Fetcher(private val deps: FetchDeps = FetchDeps()) {
    companion object {
        const val RETRIES = 5
        const val MAX_HOPS = 5
        const val WINDOW_MS = 2000L
        const val ROOM_EVERY = 16L * 1024 * 1024

        fun redirectProblem(from: String, to: String): String {
            val next = try {
                URI(from).resolve(to.replace(" ", "%20"))
            } catch (e: Exception) {
                return "the site sent a bad redirect"
            }
            val scheme = (next.scheme ?: "").lowercase()
            if (scheme != "http" && scheme != "https") return "the redirect leaves the web"
            if (URI(from).scheme.equals("https", true) && scheme == "http") return "the redirect drops https"
            if (next.rawUserInfo != null) return "the redirect carries a password"
            return ""
        }

        fun rangeFor(got: Long, slow: Boolean, ranged: Boolean, piece: Long): String = when {
            slow && ranged -> "bytes=$got-${got + piece - 1}"
            got > 0 -> "bytes=$got-"
            else -> ""
        }

        fun originOf(url: String): String = try {
            val u = URI(url)
            "${u.scheme?.lowercase()}://${u.host?.lowercase()}:${if (u.port >= 0) u.port else if (u.scheme.equals("https", true)) 443 else 80}"
        } catch (e: Exception) {
            ""
        }
    }

    private val stopped = AtomicBoolean(false)
    private val current = AtomicReference<HttpURLConnection?>(null)
    private val lock = Object()

    fun stop() {
        stopped.set(true)
        current.get()?.disconnect()
        synchronized(lock) { lock.notifyAll() }
    }

    private fun sleep(ms: Long) {
        val until = deps.now() + ms
        synchronized(lock) {
            while (!stopped.get()) {
                val left = until - deps.now()
                if (left <= 0) break
                lock.wait(left)
            }
        }
    }

    private class Retry(val reason: String, val progressed: Boolean) : Exception(reason)
    private class Done(val result: FetchResult) : Exception(result.reason)

    fun fetch(job: FetchJob, file: File, secret: Pair<String, String>? = null): FetchResult {
        file.parentFile?.mkdirs()
        val raf = try {
            RandomAccessFile(file, "rw")
        } catch (e: IOException) {
            return FetchResult(false, "the download folder could not be written (${e.message})")
        }
        try {
            val size = raf.length()
            if (job.got < 0 || job.got > size) job.got = size
            if (size > job.got) raf.setLength(job.got)
            if (job.got == 0L) job.validator = ""
            var tries = 0
            var ranged = true
            while (true) {
                if (stopped.get()) return FetchResult(false, "stopped", stopped = true)
                try {
                    val more = attempt(job, raf, secret, ranged) { ranged = false }
                    if (!more) return FetchResult(true)
                    tries = 0
                } catch (d: Done) {
                    return d.result
                } catch (r: Retry) {
                    if (stopped.get()) return FetchResult(false, "stopped", stopped = true)
                    tries = if (r.progressed) 1 else tries + 1
                    val wait = if (tries > RETRIES) deps.slowRetryMs else deps.backoffMs(tries)
                    job.retryReason = r.reason
                    job.retryAt = deps.now() + wait
                    job.rate = 0
                    deps.onProgress()
                    sleep(wait)
                    job.retryReason = ""
                    job.retryAt = 0
                }
            }
        } finally {
            try {
                raf.close()
            } catch (e: IOException) {
            }
            current.set(null)
            job.rate = 0
        }
    }

    private fun restart(job: FetchJob, raf: RandomAccessFile) {
        job.got = 0
        job.validator = ""
        raf.setLength(0)
    }

    private fun attempt(job: FetchJob, raf: RandomAccessFile, secret: Pair<String, String>?, rangedNow: Boolean, noRanges: () -> Unit): Boolean {
        val t0 = deps.now()
        val asked = rangeFor(job.got, deps.slow(), rangedNow, deps.pieceBytes)
        val home = originOf(job.url)
        var url = job.url
        var hops = 0
        var withSecret = secret != null
        var conn: HttpURLConnection
        while (true) {
            conn = try {
                URL(url).openConnection() as HttpURLConnection
            } catch (e: Exception) {
                throw Done(FetchResult(false, "the address could not be opened"))
            }
            conn.instanceFollowRedirects = false
            conn.useCaches = false
            conn.connectTimeout = deps.connectMs
            conn.readTimeout = deps.stallMs
            conn.setRequestProperty("Accept", "*/*")
            conn.setRequestProperty("Accept-Encoding", "identity")
            conn.setRequestProperty("User-Agent", Commons.userAgentFor(url, deps.userAgent))
            if (asked.isNotEmpty()) {
                conn.setRequestProperty("Range", asked)
                if (job.validator.isNotEmpty()) conn.setRequestProperty("If-Range", job.validator)
            }
            if (withSecret && secret != null) conn.setRequestProperty(secret.first, secret.second)
            current.set(conn)
            val code = try {
                conn.responseCode
            } catch (e: IOException) {
                conn.disconnect()
                if (stopped.get()) throw Done(FetchResult(false, "stopped", stopped = true))
                throw Retry("the line dropped (${e.javaClass.simpleName})", false)
            }
            if (code in 300..399 && code != 304) {
                val loc = conn.getHeaderField("Location") ?: ""
                conn.disconnect()
                hops += 1
                val problem = if (loc.isEmpty()) "the site sent a redirect with no address" else redirectProblem(url, loc)
                if (problem.isNotEmpty() || hops > MAX_HOPS) throw Done(FetchResult(false, problem.ifEmpty { "too many redirects" }))
                url = URI(url).resolve(loc.replace(" ", "%20")).toString()
                job.finalUrl = url
                if (withSecret && originOf(url) != home) withSecret = false
                continue
            }
            deps.meter.firstByte(deps.now() - t0)
            if (code == 401 || code == 403) {
                conn.disconnect()
                throw Done(FetchResult(false, if (secret != null) "The site refused the sign-in." else "This site asks for a sign-in.", login = true))
            }
            if (code == 416) {
                conn.disconnect()
                if (job.total > 0 && job.got >= job.total) return false
                restart(job, raf)
                throw Retry("the site refused the resume point", false)
            }
            if (code == 408 || code == 429 || code >= 500) {
                conn.disconnect()
                throw Retry("the site answered $code", false)
            }
            if (code < 200 || code >= 300) {
                conn.disconnect()
                throw Done(FetchResult(false, "the site answered $code"))
            }
            break
        }
        val code = conn.responseCode
        val pieceAsk = code == 206 && asked.isNotEmpty() && !asked.endsWith("-")
        if (code == 206) {
            val cr = Slow.parseContentRange(conn.getHeaderField("Content-Range"))
            if (cr == null || cr.start != job.got) {
                conn.disconnect()
                restart(job, raf)
                throw Retry("the site sent the wrong part", false)
            }
            if (cr.total > 0) job.total = cr.total
        } else {
            if (asked.isNotEmpty() && !asked.endsWith("-")) noRanges()
            if (job.got > 0) restart(job, raf)
            val len = conn.getHeaderField("Content-Length")?.trim()?.toLongOrNull() ?: -1
            job.total = if (len > 0) len else 0
        }
        Names.fromDisposition(conn.getHeaderField("Content-Disposition")).let { if (it.isNotEmpty()) job.serverName = it }
        conn.getHeaderField("Content-Type")?.let { job.type = it }
        val v = conn.getHeaderField("ETag") ?: conn.getHeaderField("Last-Modified")
        if (!v.isNullOrEmpty()) job.validator = v
        if (job.total > 0 && !deps.room(job.total - job.got)) {
            conn.disconnect()
            throw Done(FetchResult(false, "not enough free space on the phone for this file", room = true))
        }
        deps.onProgress()
        var gotHere = 0L
        var winStart = deps.now()
        var winBytes = 0L
        var sinceRoom = 0L
        try {
            conn.inputStream.use { input ->
                val buf = ByteArray(32 * 1024)
                raf.seek(job.got)
                while (true) {
                    if (stopped.get()) throw Done(FetchResult(false, "stopped", stopped = true))
                    val n = try {
                        input.read(buf)
                    } catch (e: IOException) {
                        if (stopped.get()) throw Done(FetchResult(false, "stopped", stopped = true))
                        throw Retry(if (e is java.net.SocketTimeoutException) "the line stalled" else "the line dropped", gotHere > 0)
                    }
                    if (n < 0) break
                    try {
                        raf.write(buf, 0, n)
                    } catch (e: IOException) {
                        throw Done(FetchResult(false, "the phone's storage could not be written (${e.message})"))
                    }
                    job.got += n
                    gotHere += n
                    winBytes += n
                    sinceRoom += n
                    val t = deps.now()
                    if (t - winStart >= WINDOW_MS) {
                        deps.meter.transfer(winBytes, t - winStart)
                        job.rate = winBytes * 1000 / (t - winStart)
                        winStart = t
                        winBytes = 0
                        deps.onProgress()
                    }
                    if (sinceRoom >= ROOM_EVERY) {
                        sinceRoom = 0
                        if (!deps.room(ROOM_EVERY)) throw Done(FetchResult(false, "the phone is running out of space", room = true))
                    }
                    if (job.total > 0 && job.got > job.total) {
                        restart(job, raf)
                        throw Retry("the file came out longer than the site said", false)
                    }
                }
            }
        } finally {
            conn.disconnect()
            current.set(null)
        }
        val t = deps.now()
        if (winBytes > 0 && t > winStart) {
            deps.meter.transfer(winBytes, t - winStart)
            job.rate = winBytes * 1000 / maxOf(1, t - winStart)
        }
        val more = if (job.total > 0) job.got < job.total else pieceAsk && gotHere >= deps.pieceBytes
        if (more && pieceAsk && gotHere > 0) return true
        if (job.total > 0 && job.got < job.total) throw Retry("the line dropped", gotHere > 0)
        return false
    }
}
