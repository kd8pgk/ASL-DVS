package io.github.kd8pgk.nulldownloader

import java.io.File
import java.util.concurrent.Executors
import java.util.concurrent.TimeUnit
import java.util.concurrent.atomic.AtomicBoolean

class Restored(val items: List<Item>, val stopped: Boolean, val dropped: Int)

object QueueStore {
    const val FORMAT = 1
    const val MAX_TEXT = 300
    const val MAX_NUMBER = 1e15
    private val STATES = setOf(
        DownloadQueue.WAITING, DownloadQueue.FETCHING, DownloadQueue.PAUSED, DownloadQueue.CHECKING, DownloadQueue.READY,
        DownloadQueue.RELEASED, DownloadQueue.FAILED, DownloadQueue.LOGIN, DownloadQueue.PAGE, DownloadQueue.FEED, DownloadQueue.BOOK,
    )
    private val VERDICTS = setOf("", Quarantine.CLEAN, Quarantine.PROGRAM, Quarantine.HELD)
    private val SHA = Regex("^[0-9a-f]{64}$")

    fun quote(s: String): String {
        val b = StringBuilder("\"")
        for (c in s) {
            when {
                c == '"' -> b.append("\\\"")
                c == '\\' -> b.append("\\\\")
                c == '\n' -> b.append("\\n")
                c == '\r' -> b.append("\\r")
                c == '\t' -> b.append("\\t")
                c < ' ' || c == '\u2028' || c == '\u2029' -> b.append(String.format(java.util.Locale.US, "\\u%04x", c.code))
                else -> b.append(c)
            }
        }
        return b.append('"').toString()
    }

    fun encode(items: List<Item>, stopped: Boolean): String {
        val b = StringBuilder()
        b.append("{\"format\":").append(FORMAT).append(",\"stopped\":").append(stopped).append(",\"items\":[")
        var first = true
        for (it in items) {
            if (it.state == DownloadQueue.CANCELLED) continue
            if (!first) b.append(',')
            first = false
            val j = it.job
            val fields = listOf(
                "url" to it.url, "host" to it.host, "name" to it.name, "state" to it.state, "reason" to it.reason,
                "verdict" to it.verdict, "label" to it.label, "sha" to it.sha, "saved" to it.saved, "savedName" to it.savedName,
                "fixedName" to it.fixedName, "expect" to it.expect, "credit" to it.credit, "validator" to j.validator, "type" to j.type, "serverName" to j.serverName, "finalUrl" to j.finalUrl,
            )
            b.append("{\"id\":").append(it.id)
            for ((k, v) in fields) b.append(',').append(quote(k)).append(':').append(quote(v))
            b.append(",\"asFile\":").append(it.asFile)
            if (it.hls) b.append(",\"hls\":true,\"hlsSeg\":").append(it.hlsSeg).append(",\"hlsBytes\":").append(it.hlsBytes).append(",\"hlsCount\":").append(it.hlsCount)
            b.append(",\"size\":").append(it.size).append(",\"got\":").append(j.got).append(",\"total\":").append(j.total).append('}')
        }
        return b.append("]}\n").toString()
    }

    private fun count(v: Any?): Long {
        val n = MiniJson.number(v)
        return if (n.isNaN() || n < 0 || n > MAX_NUMBER) 0L else n.toLong()
    }

    private fun one(m: Map<String, Any?>): Item? {
        val (link, _) = Links.normalize(MiniJson.text(m["url"], Links.MAX_URL + 1))
        if (link == null || Links.notAllowed(link.url) != null) return null
        val state = MiniJson.text(m["state"], 20)
        if (state !in STATES) return null
        val id = count(m["id"]).toInt()
        val it = Item(if (id in 1..1_000_000) id else 0, link.url, link.host, Names.safe(MiniJson.text(m["name"], MAX_TEXT).ifEmpty { Names.fromUrl(link.url) }))
        val reread = state == DownloadQueue.PAGE || state == DownloadQueue.FEED || state == DownloadQueue.BOOK
        it.state = if (reread) DownloadQueue.WAITING else state
        it.reason = if (reread) "" else MiniJson.text(m["reason"], MAX_TEXT)
        val fixed = MiniJson.text(m["fixedName"], MAX_TEXT)
        it.fixedName = if (fixed.isEmpty()) "" else Names.safe(fixed)
        it.asFile = m["asFile"] == true
        it.hls = m["hls"] == true
        if (it.hls) {
            it.hlsSeg = count(m["hlsSeg"]).toInt().coerceAtMost(Hls.MAX_SEGMENTS + 1)
            it.hlsBytes = count(m["hlsBytes"])
            it.hlsCount = count(m["hlsCount"]).toInt().coerceAtMost(Hls.MAX_SEGMENTS + 1)
        }
        it.credit = Books.cleanCredit(MiniJson.text(m["credit"], Books.MAX_CREDIT + 200))
        it.expect = MiniJson.text(m["expect"], 64).takeIf { s -> SHA.matches(s) } ?: ""
        it.verdict = MiniJson.text(m["verdict"], 20).takeIf { v -> v in VERDICTS } ?: ""
        it.label = MiniJson.text(m["label"], 60)
        it.sha = MiniJson.text(m["sha"], 64).takeIf { s -> SHA.matches(s) } ?: ""
        it.saved = MiniJson.text(m["saved"], 1000).takeIf { s -> s.startsWith("content://") } ?: ""
        val savedName = MiniJson.text(m["savedName"], MAX_TEXT)
        it.savedName = if (savedName.isEmpty()) "" else Names.safe(savedName)
        it.size = count(m["size"])
        val j = it.job
        j.got = count(m["got"])
        j.total = count(m["total"])
        j.validator = MiniJson.text(m["validator"], 200)
        j.type = MiniJson.text(m["type"], 200)
        j.serverName = MiniJson.text(m["serverName"], MAX_TEXT)
        j.finalUrl = Links.normalize(MiniJson.text(m["finalUrl"], Links.MAX_URL + 1)).first?.url ?: ""
        if (state == DownloadQueue.READY && (it.sha.isEmpty() || it.verdict.isEmpty())) {
            it.state = DownloadQueue.WAITING
            it.verdict = ""
            j.got = 0
            j.validator = ""
        }
        if (state == DownloadQueue.RELEASED && it.savedName.isEmpty()) return null
        return it
    }

    fun decode(text: String?): Restored? {
        val root = MiniJson.map(MiniJson.parse(text)) ?: return null
        if (MiniJson.number(root["format"]).toInt() != FORMAT) return null
        val list = MiniJson.list(root["items"]) ?: return null
        val out = mutableListOf<Item>()
        var dropped = 0
        val ids = HashSet<Int>()
        for (raw in list) {
            if (out.size >= DownloadQueue.MAX_ITEMS) {
                dropped += 1
                continue
            }
            val m = MiniJson.map(raw)
            val it = if (m == null) null else one(m)
            if (it == null) {
                dropped += 1
                continue
            }
            out += if (it.id == 0 || !ids.add(it.id)) renumber(it, ids) else it
        }
        return Restored(out, root["stopped"] == true, dropped)
    }

    private fun renumber(it: Item, ids: HashSet<Int>): Item {
        var n = (ids.maxOrNull() ?: 0) + 1
        while (!ids.add(n)) n += 1
        val copy = Item(n, it.url, it.host, it.name)
        copy.state = it.state
        copy.reason = it.reason
        copy.verdict = it.verdict
        copy.label = it.label
        copy.sha = it.sha
        copy.saved = it.saved
        copy.savedName = it.savedName
        copy.size = it.size
        copy.job.total = it.job.total
        copy.job.type = it.job.type
        copy.job.serverName = it.job.serverName
        copy.job.finalUrl = it.job.finalUrl
        copy.asFile = it.asFile
        copy.fixedName = it.fixedName
        copy.expect = it.expect
        copy.credit = it.credit
        copy.hls = it.hls
        if (copy.state == DownloadQueue.READY) {
            copy.state = DownloadQueue.WAITING
            copy.verdict = ""
        }
        return copy
    }
}

class StoreFile(dir: File, name: String = "queue.json") {
    private val safe = SafeFile(dir, name)
    val file get() = safe.file
    val damaged get() = safe.damaged

    fun read(): Pair<Restored?, String> {
        val f = file
        if (!f.exists()) return null to ""
        val text = try {
            if (f.length() > 4L * 1024 * 1024) null else f.readText(Charsets.UTF_8)
        } catch (e: Exception) {
            null
        }
        val r = QueueStore.decode(text)
        if (r == null) {
            safe.setAside()
            return null to "The saved queue could not be read, so it was set aside and the queue starts empty."
        }
        return r to if (r.dropped > 0) "${r.dropped} saved download${if (r.dropped == 1) " was" else "s were"} not brought back (a link that is no longer accepted)." else ""
    }

    fun write(text: String): Boolean = safe.write(text)
}

class SaveLater(private val delayMs: Long, private val save: () -> Unit) {
    private val pool = Executors.newSingleThreadScheduledExecutor { r -> Thread(r, "null-downloader-save").apply { isDaemon = true } }
    private val waiting = AtomicBoolean(false)

    fun mark() {
        if (!waiting.compareAndSet(false, true)) return
        pool.schedule({ run() }, delayMs, TimeUnit.MILLISECONDS)
    }

    private fun run() {
        waiting.set(false)
        try {
            save()
        } catch (e: Exception) {
        }
    }

    fun now() {
        pool.submit { run() }.get(5, TimeUnit.SECONDS)
    }
}
