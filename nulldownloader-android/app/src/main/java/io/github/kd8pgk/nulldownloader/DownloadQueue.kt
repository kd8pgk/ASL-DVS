package io.github.kd8pgk.nulldownloader

class Item(val id: Int, val url: String, val host: String, var name: String) {
    @Volatile var state = DownloadQueue.WAITING
    @Volatile var reason = ""
    @Volatile var verdict = ""
    @Volatile var label = ""
    @Volatile var sha = ""
    @Volatile var expect = ""
    @Volatile var saved = ""
    @Volatile var savedName = ""
    @Volatile var size = 0L
    @Volatile var asFile = false
    @Volatile var noSite = false
    @Volatile var page: PageFiles? = null
    @Volatile var picked = 0
    @Volatile var fixedName = ""
    @Volatile var feed: FeedInfo? = null
    @Volatile var book: BookInfo? = null
    @Volatile var credit = ""
    @Volatile var hls = false
    @Volatile var hlsSeg = 0
    @Volatile var hlsBytes = 0L
    @Volatile var hlsCount = 0
    val job = FetchJob(url)
}

class ItemResult(
    val state: String,
    val reason: String = "",
    val name: String? = null,
    val verdict: String = "",
    val label: String = "",
    val sha: String = "",
    val size: Long = 0,
    val page: PageFiles? = null,
    val feed: FeedInfo? = null,
    val book: BookInfo? = null,
    val noSite: Boolean = false,
)

interface Runner {
    fun run(item: Item): ItemResult?
    fun abort(item: Item)
}

class ItemView(
    val id: Int, val url: String, val host: String, val name: String, val state: String, val reason: String,
    val got: Long, val total: Long, val rate: Long, val retryReason: String, val retryAt: Long,
    val verdict: String, val label: String, val sha: String, val savedName: String,
)

class DownloadQueue(private val runner: Runner, private val discard: (Item) -> Unit = {}) {
    companion object {
        const val MAX_ITEMS = 500
        const val WAITING = "waiting"
        const val FETCHING = "fetching"
        const val PAUSED = "paused"
        const val CHECKING = "checking"
        const val READY = "ready"
        const val RELEASED = "released"
        const val FAILED = "failed"
        const val LOGIN = "login"
        const val CANCELLED = "cancelled"
        const val PAGE = "page"
        const val FEED = "feed"
        const val BOOK = "book"
        val FINAL = setOf(RELEASED, FAILED, LOGIN, CANCELLED, PAGE, FEED, BOOK)
        val STOPPABLE = setOf(WAITING, FETCHING, PAUSED, READY, FAILED, LOGIN)

        fun releasable(views: List<ItemView>): List<Int> = views.filter { it.state == READY && it.verdict == Quarantine.CLEAN }.map { it.id }
    }

    private val items = ArrayList<Item>()
    private val listeners = mutableListOf<() -> Unit>()
    private val lock = Object()
    private var seq = 0
    private var current: Item? = null
    private var stopped = false
    private var hold = ""
    private var worker: Thread? = null

    fun onChange(fn: () -> Unit) {
        synchronized(listeners) { listeners += fn }
    }

    fun offChange(fn: () -> Unit) {
        synchronized(listeners) { listeners.remove(fn) }
    }

    fun changed() {
        val copy = synchronized(listeners) { listeners.toList() }
        for (fn in copy) fn()
    }

    private fun ensureWorker() {
        if (worker != null) return
        worker = Thread({ loop() }, "null-downloader-queue").apply {
            isDaemon = true
            start()
        }
    }

    private fun next(): Item? = items.firstOrNull { it.state == WAITING }

    private fun loop() {
        while (true) {
            val item: Item = synchronized(lock) {
                while (current != null || stopped || hold.isNotEmpty() || next() == null) lock.wait()
                val it = next()!!
                it.state = FETCHING
                it.reason = ""
                current = it
                it
            }
            changed()
            val r = try {
                runner.run(item)
            } catch (e: Exception) {
                ItemResult(FAILED, "the download failed (${e.javaClass.simpleName})")
            }
            synchronized(lock) {
                current = null
                if (r != null && (item.state == FETCHING || item.state == CHECKING)) {
                    item.state = r.state
                    item.reason = r.reason
                    r.name?.let { item.name = it }
                    item.verdict = r.verdict
                    item.label = r.label
                    item.sha = r.sha
                    if (r.size > 0) item.size = r.size
                    item.page = r.page
                    item.feed = r.feed
                    item.book = r.book
                    if (r.noSite) item.noSite = true
                    if (Offenders.disguised(r.verdict, r.reason)) Offenders.note(item.host)
                } else if (r == null && (item.state == FETCHING || item.state == CHECKING)) {
                    item.state = PAUSED
                    item.reason = "the download stopped; tap Resume to carry on"
                }
                item.job.rate = 0
                lock.notifyAll()
            }
            changed()
        }
    }

    private fun kick() {
        synchronized(lock) { lock.notifyAll() }
        changed()
    }

    private fun stopCurrent(id: Int, next: String): Boolean {
        val c = current ?: return false
        if (c.id != id) return false
        c.state = next
        c.job.rate = 0
        runner.abort(c)
        return true
    }

    fun add(entries: List<Triple<String, String, String>>): List<Item> {
        val added = mutableListOf<Item>()
        synchronized(lock) {
            for ((url, host, name) in entries) {
                if (items.size >= MAX_ITEMS) break
                seq += 1
                val it = Item(seq, url, host, name)
                items += it
                added += it
            }
            ensureWorker()
        }
        kick()
        return added
    }

    fun restore(saved: List<Item>, stop: Boolean) {
        synchronized(lock) {
            if (items.isNotEmpty() || current != null) return
            items += saved.take(MAX_ITEMS)
            seq = maxOf(seq, items.maxOfOrNull { it.id } ?: 0)
            stopped = stop
            ensureWorker()
        }
        kick()
    }

    fun addAfter(id: Int, entries: List<Triple<String, String, String>>, fixed: Boolean = false): List<Item> {
        val added = mutableListOf<Item>()
        synchronized(lock) {
            val at = items.indexOfFirst { it.id == id }
            var pos = if (at >= 0) at + 1 else items.size
            for ((url, host, name) in entries) {
                if (items.size >= MAX_ITEMS) break
                seq += 1
                val it = Item(seq, url, host, name)
                if (fixed) it.fixedName = name
                items.add(pos, it)
                pos += 1
                added += it
            }
            ensureWorker()
        }
        kick()
        return added
    }

    fun addBook(id: Int, entries: List<BookEntry>): List<Item> {
        val added = mutableListOf<Item>()
        synchronized(lock) {
            val at = items.indexOfFirst { it.id == id }
            var pos = if (at >= 0) at + 1 else items.size
            for (e in entries) {
                if (items.size >= MAX_ITEMS) break
                seq += 1
                val it = Item(seq, e.url, e.host, e.name)
                it.fixedName = e.name
                it.credit = e.credit
                it.hls = e.hls
                items.add(pos, it)
                pos += 1
                added += it
            }
            ensureWorker()
        }
        kick()
        return added
    }

    fun addReady(afterId: Int, url: String, host: String, name: String, verdict: String, label: String, sha: String, size: Long, reason: String): Item? {
        val it: Item
        synchronized(lock) {
            if (items.size >= MAX_ITEMS) return null
            seq += 1
            it = Item(seq, url, host, name)
            it.fixedName = name
            it.state = READY
            it.verdict = verdict
            it.label = label
            it.sha = sha
            it.size = size
            it.reason = reason
            it.job.got = size
            it.job.total = size
            val at = items.indexOfFirst { x -> x.id == afterId }
            if (at >= 0) items.add(at + 1, it) else items += it
        }
        changed()
        return it
    }

    fun items(): List<Item> = synchronized(lock) { items.toList() }

    fun asFile(id: Int): Boolean {
        synchronized(lock) {
            val it = items.firstOrNull { x -> x.id == id } ?: return false
            if (it.state != PAGE && it.state != FEED && it.state != BOOK) return false
            it.asFile = true
            it.page = null
            it.feed = null
            it.book = null
            it.state = WAITING
            it.reason = ""
            it.job.got = 0
            it.job.total = 0
            it.job.validator = ""
        }
        kick()
        return true
    }

    fun pause(id: Int): Boolean {
        synchronized(lock) {
            val it = items.firstOrNull { x -> x.id == id } ?: return false
            when (it.state) {
                WAITING -> it.state = PAUSED
                FETCHING -> stopCurrent(id, PAUSED)
                else -> return false
            }
        }
        kick()
        return true
    }

    fun resume(id: Int): Boolean {
        synchronized(lock) {
            val it = items.firstOrNull { x -> x.id == id } ?: return false
            if (it.state != PAUSED && it.state != FAILED && it.state != LOGIN) return false
            it.state = WAITING
            it.reason = ""
        }
        kick()
        return true
    }

    fun cancel(id: Int): Boolean {
        val it: Item
        synchronized(lock) {
            it = items.firstOrNull { x -> x.id == id } ?: return false
            if (it.state !in STOPPABLE) return false
            if (!stopCurrent(id, CANCELLED)) it.state = CANCELLED
            it.job.got = 0
        }
        discard(it)
        kick()
        return true
    }

    fun remove(id: Int): Boolean {
        val it: Item
        synchronized(lock) {
            val i = items.indexOfFirst { x -> x.id == id }
            if (i < 0 || items[i].state !in FINAL) return false
            it = items.removeAt(i)
        }
        if (it.state == FAILED || it.state == LOGIN) discard(it)
        kick()
        return true
    }

    fun removeAll(): Int {
        val ids = synchronized(lock) { items.map { it.id } }
        var n = 0
        for (id in ids) {
            cancel(id)
            if (remove(id)) n += 1
        }
        return n
    }

    fun clearFinished() {
        synchronized(lock) { items.removeAll { it.state == RELEASED || it.state == CANCELLED } }
        kick()
    }

    fun move(id: Int, delta: Int): Boolean {
        synchronized(lock) {
            val i = items.indexOfFirst { it.id == id }
            val j = i + delta
            if (i < 0 || j < 0 || j >= items.size) return false
            val it = items.removeAt(i)
            items.add(j, it)
        }
        kick()
        return true
    }

    fun pauseAll() {
        synchronized(lock) {
            stopped = true
            current?.let { if (it.state == FETCHING) stopCurrent(it.id, WAITING) }
        }
        kick()
    }

    fun resumeAll() {
        synchronized(lock) { stopped = false }
        kick()
    }

    fun setHold(reason: String) {
        synchronized(lock) {
            if (hold == reason) return
            hold = reason
            if (reason.isNotEmpty()) current?.let { if (it.state == FETCHING) stopCurrent(it.id, WAITING) }
        }
        kick()
    }

    fun setChecking(id: Int) {
        synchronized(lock) { items.firstOrNull { it.id == id }?.let { if (it.state == FETCHING) it.state = CHECKING } }
        changed()
    }

    fun markReleased(id: Int, saved: String, savedName: String): Boolean {
        synchronized(lock) {
            val it = items.firstOrNull { x -> x.id == id } ?: return false
            if (it.state != READY) return false
            it.state = RELEASED
            it.saved = saved
            it.savedName = savedName
        }
        changed()
        return true
    }

    fun get(id: Int): Item? = synchronized(lock) { items.firstOrNull { it.id == id } }

    fun isStopped(): Boolean = synchronized(lock) { stopped }

    fun holdReason(): String = synchronized(lock) { hold }

    fun busy(): Boolean = synchronized(lock) { current != null }

    fun hasWork(): Boolean = synchronized(lock) { current != null || (!stopped && hold.isEmpty() && next() != null) }

    fun pending(): Boolean = synchronized(lock) { current != null || (!stopped && items.any { it.state == WAITING }) }

    fun current(): Item? = synchronized(lock) { current }

    fun size(): Int = synchronized(lock) { items.size }

    fun snapshot(): List<ItemView> = synchronized(lock) {
        items.map {
            ItemView(it.id, it.url, it.host, it.name, it.state, it.reason, it.job.got, it.job.total, it.job.rate, it.job.retryReason, it.job.retryAt, it.verdict, it.label, it.sha, it.savedName)
        }
    }
}
