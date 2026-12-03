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
        queue.onChange {
            for (id in looks.keys.toList()) if (queue.get(id)?.state != DownloadQueue.READY) looks.remove(id)
            for (id in answers.keys.toList()) if (queue.get(id) == null) answers.remove(id)
        }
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
        val head = when {
            item.reason.startsWith("GitHub ") || item.reason.startsWith("Internet Archive ") -> item.reason.substringBefore(" — ")
            else -> "a web page: ${page.total} file link${if (page.total == 1) "" else "s"} found"
        }
        item.reason = "$head — ${item.picked} queued"
        notice = (listOf("${added.size} added to the queue from ${item.host}.") + problems.distinct().take(2)).joinToString("\n")
        queue.changed()
        return notice
    }

    val looks = java.util.concurrent.ConcurrentHashMap<Int, Look>()
    val answers = java.util.concurrent.ConcurrentHashMap<Int, Map<String, AiAnswer>>()

    private fun readHeld(item: Item): ByteArray {
        val f = downloader.heldOf(item)
        if (f.length() > Quarantine.FULL_CHECK_BYTES) throw IllegalStateException("the file is too big to look inside")
        val b = f.readBytes()
        if (item.sha.isNotEmpty() && DlChecks.sha256(b) != item.sha) throw IllegalStateException("the held file changed since it was checked")
        return b
    }

    fun lookInside(id: Int): Look? {
        val item = queue.get(id) ?: return null
        if (item.state != DownloadQueue.READY || item.verdict == Quarantine.CLEAN) return null
        return try {
            val look = Suspect.inspect(readHeld(item))
            looks[id] = look
            say(if (look.regions.isNotEmpty()) "Found ${look.regions.size} suspicious part${if (look.regions.size == 1) "" else "s"} in ${item.name}. Nothing has been sent anywhere." else "Nothing could be pointed to inside ${item.name}; it stays held.")
            look
        } catch (e: Exception) {
            say("${item.name} could not be read (${e.message}).")
            null
        }
    }

    fun cleanCopy(id: Int) {
        val item = queue.get(id) ?: return
        if (item.state != DownloadQueue.READY || item.verdict == Quarantine.CLEAN) return
        val b = try {
            readHeld(item)
        } catch (e: Exception) {
            say("${item.name} could not be read (${e.message}).")
            return
        }
        val r = Suspect.cleanCopy(item.name, b)
        val out = r.bytes
        if (out == null || r.kind == null) {
            say("No clean copy of ${item.name}: ${r.error}. The original stays held.")
            return
        }
        val added = queue.addReady(id, item.url, item.host, r.name, Quarantine.CLEAN, r.kind.label, DlChecks.sha256(out), out.size.toLong(), "a cleaned copy of ${item.name}: ${r.removed} bytes left out, checked again")
        if (added == null) {
            say("The queue is full.")
            return
        }
        val held = downloader.heldOf(added)
        val tmp = java.io.File(held.parentFile, held.name + ".tmp")
        try {
            java.io.FileOutputStream(tmp).use {
                it.write(out)
                it.fd.sync()
            }
            if (!tmp.renameTo(held)) throw IllegalStateException("not moved")
        } catch (e: Exception) {
            tmp.delete()
            queue.cancel(added.id)
            say("The clean copy could not be written.")
            return
        }
        say("Made ${r.name}: the picture alone, with ${r.removed} bytes of extra data left out, checked again and ready to release. The original stays held.")
    }

    fun analyze(id: Int, provider: String) {
        val item = queue.get(id) ?: return
        if (provider !in Analyze.PROVIDERS || !Analyze.hasKey(provider)) return
        val look = looks[id] ?: lookInside(id) ?: return
        answers[id] = (answers[id] ?: emptyMap()) + (provider to AiAnswer(false, "", busy = true))
        queue.changed()
        val info = AiInfo(item.name, item.label, look.size, item.reason, look.regions, look.excerpt, look.cut)
        val a = Analyze.ask(provider, info)
        if (queue.get(id) == null) return
        answers[id] = (answers[id] ?: emptyMap()) + (provider to a)
        val who = if (provider == Analyze.CLAUDE) "Claude" else "Gemini"
        say(if (a.ok) "$who answered about ${item.name}. Tap Answers to read it." else a.text)
    }

    @Volatile private var gutenbergQueued = 0

    fun pickBook(id: Int, key: String, wantCredit: Boolean) {
        val item = queue.get(id) ?: return say("That book is gone.")
        val book = item.book ?: return say("That book is gone.")
        val f = book.formats.firstOrNull { it.key == key } ?: return say("That format is gone.")
        val credit = when {
            !wantCredit -> ""
            book.site == "gutenberg" -> Gutenberg.credit(book, book.source.ifEmpty { item.url })
            book.site == "commons" -> Commons.credit(book, book.source.ifEmpty { item.url })
            else -> LibriVox.credit(book)
        }
        val entries = if (book.site == "librivox" && f.key == "chapters") {
            book.chapters.map { c -> Triple(c.url, Links.normalize(c.url).first?.host ?: "", LibriVox.chapterName(book, c)) }
        } else {
            val name = when (book.site) {
                "gutenberg" -> Gutenberg.bookName(book, f.ext)
                "commons" -> Commons.fileName(book)
                else -> LibriVox.zipName(book)
            }
            listOf(Triple(f.url, Links.normalize(f.url).first?.host ?: "", name))
        }
        val room = maxOf(0, DownloadQueue.MAX_ITEMS - queue.items().size)
        val added = queue.addAfter(id, entries.take(room), fixed = true)
        if (added.isEmpty()) return say("The queue is full (${DownloadQueue.MAX_ITEMS}).")
        added.first().credit = credit
        item.reason = "queued: ${f.label}${if (credit.isNotEmpty()) ", with a credit file" else ""}"
        var note = ""
        if (book.site == "gutenberg") {
            gutenbergQueued += 1
            if (gutenbergQueued == Gutenberg.BATCH_NOTE + 1) note = " Project Gutenberg asks that many books not be fetched from its website in a row: for larger collections, use one of its mirrors or its offline catalogue."
        }
        val label = if (added.size == 1) added[0].name else "${added.size} files of ${book.title}"
        val left = if (entries.size > added.size) " ${entries.size - added.size} did not fit (the queue holds ${DownloadQueue.MAX_ITEMS})." else ""
        say("$label added to the queue.$left$note")
    }

    private fun creditFile(item: Item, savedName: String): String {
        if (item.credit.isEmpty()) return ""
        val base = Regex("\\.[A-Za-z0-9]{1,6}$").replace(savedName, "")
        val name = Names.safe("$base - credit.txt")
        val tmp = File(downloader.quarantine, "credit-${item.id}.txt")
        return try {
            tmp.writeBytes(item.credit.toByteArray(Charsets.UTF_8))
            val saved = Saver.save(app, tmp, name, "text/plain", Quarantine.sha256(tmp))
            tmp.delete()
            if (saved != null) " Credit saved as ${saved.second}." else " The credit file could not be written."
        } catch (e: Exception) {
            tmp.delete()
            " The credit file could not be written."
        }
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
        return "Saved to Downloads as ${saved.second}.${creditFile(item, saved.second)}"
    }
}
