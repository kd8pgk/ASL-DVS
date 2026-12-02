package io.github.kd8pgk.nulldownloader

import android.content.Context
import android.os.StatFs
import java.io.File

class Incoming(val url: String, val host: String, val name: String, val cookie: String? = null)

object Engine {
    const val SPARE_BYTES = 64L * 1024 * 1024
    const val MAX_INCOMING = 50
    const val SAVE_MS = 2000L

    lateinit var app: Context
    val meter = Meter()
    @Volatile var mode = SlowMode.AUTO
    @Volatile var wifiOnly = true
    @Volatile var notice = ""
    private val incoming = mutableListOf<Incoming>()
    @Volatile var incomingFrom = ""
    val SENDERS = mapOf("io.github.kd8pgk.nullbrowser" to "Null Browser")

    fun senderName(pkg: String?): String = SENDERS[pkg ?: ""] ?: "another app"
    lateinit var base: File
    lateinit var downloader: Downloader
    lateinit var queue: DownloadQueue
    lateinit var store: StoreFile
    private lateinit var saver: SaveLater
    private var ready = false

    @Synchronized
    fun init(c: Context) {
        if (ready) return
        app = c.applicationContext
        base = File(app.noBackupFilesDir, "work")
        downloader = Downloader(
            base, meter, { Slow.isActive(mode, meter.slow) }, { room(it) }, { queue.changed() }, { queue.setChecking(it) },
            secretOf = { Signins.get(it.id) }, refused = { Signins.drop(it.id) },
        )
        queue = DownloadQueue(downloader) { downloader.discard(it) }
        store = StoreFile(app.noBackupFilesDir)
        saver = SaveLater(SAVE_MS) { save() }
        val (restored, why) = store.read()
        notice = why
        val items = restored?.items ?: emptyList()
        downloader.reconcile(items)
        if (items.isNotEmpty()) queue.restore(items, restored?.stopped == true)
        queue.onChange { saver.mark() }
        queue.onChange { Signins.prune { id -> queue.get(id)?.state } }
        FeedWatch.start(app, app.noBackupFilesDir, base)
        ready = true
        Notes.channel(app)
        NetWatch.start(app)
        queue.onChange { KeepAlive.poke(app) }
    }

    private fun save() {
        store.write(QueueStore.encode(queue.items(), queue.isStopped()))
    }

    fun flush() {
        if (!ready) return
        try {
            saver.now()
        } catch (e: Exception) {
        }
    }

    fun room(need: Long): Boolean = try {
        StatFs(base.path).availableBytes - SPARE_BYTES >= need
    } catch (e: Exception) {
        true
    }

    fun say(text: String) {
        notice = text
        queue.changed()
    }

    private fun check(raw: String): Pair<Incoming?, String> {
        val (link, why) = Links.normalize(raw)
        if (link == null) return null to "$raw: $why"
        Links.notAllowed(link.url)?.let { return null to it.message }
        return Incoming(link.url, link.host, Names.safe(Names.fromUrl(link.url))) to ""
    }

    fun offer(links: List<String>, from: String = "another app", cookie: String? = null) {
        val problems = mutableListOf<String>()
        synchronized(incoming) {
            for (raw in links) {
                val (inc, why) = check(raw)
                if (inc == null) problems += why
                else {
                    val withCookie = if (cookie != null) Incoming(inc.url, inc.host, inc.name, cookie) else inc
                    incoming.removeAll { it.url == inc.url && cookie != null }
                    if (incoming.size < MAX_INCOMING && incoming.none { it.url == inc.url }) incoming += withCookie
                }
            }
        }
        if (links.isEmpty()) problems += "No web link was found in what was shared."
        incomingFrom = from
        notice = problems.distinct().take(3).joinToString("\n")
        queue.changed()
    }

    fun incoming(): List<Incoming> = synchronized(incoming) { incoming.toList() }

    fun answerIncoming(add: Boolean) {
        val list = synchronized(incoming) { incoming.toList().also { incoming.clear() } }
        if (add && list.isNotEmpty()) {
            val added = queue.add(list.map { Triple(it.url, it.host, it.name) })
            var signed = 0
            for ((i, it) in added.withIndex()) {
                val c = list.getOrNull(i)?.cookie ?: continue
                Signins.put(it.id, "Cookie" to c)
                signed += 1
            }
            notice = "${added.size} added to the queue" + if (signed > 0) ", $signed with the sign-in from Null Browser (kept in memory only, sent only to its own site)." else "."
            queue.changed()
        } else queue.changed()
    }

    fun addTyped(text: String): Int {
        val good = mutableListOf<Triple<String, String, String>>()
        val problems = mutableListOf<String>()
        for (raw in Links.split(text).map { GitHub.shorthand(it).ifEmpty { Links.fromArg(it).ifEmpty { it } } }) {
            val (inc, why) = check(raw)
            if (inc == null) problems += why else if (good.none { it.first == inc.url }) good += Triple(inc.url, inc.host, inc.name)
        }
        notice = problems.distinct().take(3).joinToString("\n")
        if (good.isNotEmpty()) queue.add(good) else queue.changed()
        return good.size
    }

    fun pick(id: Int, chosen: List<Int>): String {
        val item = queue.get(id) ?: return "That page is gone."
        val page = item.page ?: return "That page is gone."
        val good = mutableListOf<Triple<String, String, String>>()
        val problems = mutableListOf<String>()
        for (i in chosen.distinct()) {
            val f = page.files.getOrNull(i) ?: continue
            val (inc, why) = check(f.href)
            if (inc == null) problems += why else good += Triple(inc.url, inc.host, f.name)
        }
        val added = if (good.isEmpty()) emptyList() else queue.add(good)
        item.picked += added.size
        val head = if (item.reason.startsWith("GitHub ")) item.reason.substringBefore(" — ") else "a web page: ${page.total} file link${if (page.total == 1) "" else "s"} found"
        item.reason = "$head — ${item.picked} queued"
        notice = (listOf("${added.size} added to the queue from ${item.host}.") + problems.distinct().take(2)).joinToString("\n")
        queue.changed()
        return notice
    }

    fun pickEpisodes(id: Int, keys: List<String>): String {
        val item = queue.get(id) ?: return "That feed is gone."
        val feed = item.feed ?: return "That feed is gone."
        val wanted = keys.toHashSet()
        val picked = feed.episodes.filter { it.key in wanted && Links.notAllowed(it.url) == null }.sortedBy { it.date }
        val added = queue.addAfter(id, picked.map { e -> Triple(e.url, Links.normalize(e.url).first?.host ?: "", Feed.episodeName(feed.title, e)) }, fixed = true)
        item.picked += added.size
        item.reason = "a podcast feed: ${feed.episodes.size} episode${if (feed.episodes.size == 1) "" else "s"} with a file, ${item.picked} queued"
        say(if (added.isEmpty()) "Nothing was ticked." else "${added.size} episode${if (added.size == 1) "" else "s"} of ${feed.title} added to the queue.")
        return notice
    }

    fun follow(id: Int): String {
        val feed = queue.get(id)?.feed ?: return "That feed is gone."
        val msg = FeedWatch.follow(app, feed)
        say(msg)
        return msg
    }

    fun signIn(id: Int, name: String, value: String): String {
        val item = queue.get(id) ?: return "That download is gone."
        if (item.state != DownloadQueue.LOGIN) return "This file is not waiting for a sign-in."
        val (s, why) = Signins.clean(name, value)
        if (s == null) return why
        Signins.put(id, s)
        queue.resume(id)
        say("Retrying ${item.name} with the sign-in you pasted. It is kept in memory only, sent only to ${item.host}, and forgotten when the file is done or the app closes.")
        return ""
    }

    fun forgetSignIn(id: Int) {
        if (Signins.drop(id)) say("The sign-in for that file was forgotten.")
    }

    fun canRelease(item: Item, confirmed: Boolean): Boolean =
        item.state == DownloadQueue.READY && (item.verdict == Quarantine.CLEAN || confirmed)

    fun release(id: Int, confirmed: Boolean): String {
        val item = queue.get(id) ?: return "That download is gone."
        if (!canRelease(item, confirmed)) return "Not released."
        val held = downloader.heldOf(item)
        val saved = try {
            Saver.save(app, held, item.name, Saver.mimeFor(item), item.sha)
        } catch (e: Exception) {
            null
        } ?: return "${item.name} could not be saved to Downloads. It stays in quarantine."
        queue.markReleased(id, saved.first, saved.second)
        held.delete()
        return "Saved to Downloads as ${saved.second}."
    }
}
