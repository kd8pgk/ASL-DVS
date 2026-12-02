package io.github.kd8pgk.nulldownloader

import android.content.Context
import android.os.StatFs
import java.io.File

class Incoming(val url: String, val host: String, val name: String)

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
        downloader = Downloader(base, meter, { Slow.isActive(mode, meter.slow) }, { room(it) }, { queue.changed() }, { queue.setChecking(it) })
        queue = DownloadQueue(downloader) { downloader.discard(it) }
        store = StoreFile(app.noBackupFilesDir)
        saver = SaveLater(SAVE_MS) { save() }
        val (restored, why) = store.read()
        notice = why
        val items = restored?.items ?: emptyList()
        downloader.reconcile(items)
        if (items.isNotEmpty()) queue.restore(items, restored?.stopped == true)
        queue.onChange { saver.mark() }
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

    fun offer(links: List<String>) {
        val problems = mutableListOf<String>()
        synchronized(incoming) {
            for (raw in links) {
                val (inc, why) = check(raw)
                if (inc == null) problems += why
                else if (incoming.size < MAX_INCOMING && incoming.none { it.url == inc.url }) incoming += inc
            }
        }
        if (links.isEmpty()) problems += "No web link was found in what was shared."
        notice = problems.distinct().take(3).joinToString("\n")
        queue.changed()
    }

    fun incoming(): List<Incoming> = synchronized(incoming) { incoming.toList() }

    fun answerIncoming(add: Boolean) {
        val list = synchronized(incoming) { incoming.toList().also { incoming.clear() } }
        if (add && list.isNotEmpty()) queue.add(list.map { Triple(it.url, it.host, it.name) })
        else queue.changed()
    }

    fun addTyped(text: String): Int {
        val good = mutableListOf<Triple<String, String, String>>()
        val problems = mutableListOf<String>()
        for (raw in Links.split(text).map { Links.fromArg(it).ifEmpty { it } }) {
            val (inc, why) = check(raw)
            if (inc == null) problems += why else if (good.none { it.first == inc.url }) good += Triple(inc.url, inc.host, inc.name)
        }
        notice = problems.distinct().take(3).joinToString("\n")
        if (good.isNotEmpty()) queue.add(good) else queue.changed()
        return good.size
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
