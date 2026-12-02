package io.github.kd8pgk.nulldownloader

import android.app.job.JobInfo
import android.app.job.JobParameters
import android.app.job.JobScheduler
import android.app.job.JobService
import android.content.ComponentName
import android.content.Context
import java.io.File
import java.util.concurrent.locks.ReentrantLock

object FeedWatch {
    const val JOB_ID = 4402
    const val CHECK_MS = 60_000L
    const val TICK_MS = 30_000L
    private val lock = ReentrantLock()
    private val forced = LinkedHashSet<String>()
    @Volatile var list: List<FollowedFeed> = emptyList()
    @Volatile var checking = ""
    private val startedAt = System.currentTimeMillis()
    private lateinit var file: File
    private lateinit var work: File
    private var started = false

    @Synchronized
    fun start(c: Context, dir: File, workDir: File) {
        if (started) return
        started = true
        file = File(dir, "feeds.json")
        work = File(workDir, "feeds").also { it.mkdirs() }
        work.listFiles()?.forEach { it.delete() }
        val (feeds, why) = Feeds.read(file)
        list = feeds
        if (why.isNotEmpty()) Engine.say(why)
        schedule(c)
        Thread({
            while (true) {
                try {
                    Thread.sleep(TICK_MS)
                    tick(c, false)
                } catch (e: InterruptedException) {
                    return@Thread
                } catch (e: Exception) {
                }
            }
        }, "null-downloader-feeds").apply {
            isDaemon = true
            start()
        }
    }

    private fun save() {
        StoreFile(file.parentFile!!, file.name).write(Feeds.encode(list))
    }

    fun follow(c: Context, feed: FeedInfo): String {
        synchronized(this) {
            if (list.any { it.url == feed.url }) return "Already following ${feed.title}."
            if (list.size >= Feeds.MAX_FEEDS) return "At most ${Feeds.MAX_FEEDS} feeds can be followed."
            val f = Feeds.clean(feed.url, feed.title, feed.episodes.map { it.key }, System.currentTimeMillis(), "") ?: return "That feed cannot be followed."
            list = list + f
        }
        save()
        schedule(c)
        return "Following ${feed.title}. New episodes are queued when it is checked: when the app starts, every 6 hours, and with Check now (at most ${Feeds.MAX_NEW_PER_CHECK} a check)."
    }

    fun unfollow(c: Context, url: String): String {
        val before = list.size
        synchronized(this) { list = list.filter { it.url != url } }
        if (list.size == before) return ""
        save()
        schedule(c)
        return "No longer following that feed. Episodes already downloaded stay where they are."
    }

    fun following(url: String): Boolean = list.any { it.url == url }

    fun checkNow(c: Context, url: String?) {
        synchronized(forced) { for (f in list) if (url == null || f.url == url) forced += f.url }
        Thread { tick(c, true) }.start()
    }

    private fun nextFeed(ignoreBusy: Boolean): FollowedFeed? {
        val now = System.currentTimeMillis()
        val f = synchronized(forced) { forced.firstOrNull() }
        if (f != null) return list.firstOrNull { it.url == f } ?: run { synchronized(forced) { forced.remove(f) }; null }
        if (!ignoreBusy && Engine.queue.busy()) return null
        return list.firstOrNull { Feeds.due(it, now, startedAt) }
    }

    fun tick(c: Context, ignoreBusy: Boolean): Int {
        if (!lock.tryLock()) return 0
        var queued = 0
        try {
            while (true) {
                val f = nextFeed(ignoreBusy) ?: break
                synchronized(forced) { forced.remove(f.url) }
                queued += check(c, f)
            }
        } finally {
            checking = ""
            lock.unlock()
            Engine.queue.changed()
        }
        return queued
    }

    private fun check(c: Context, f: FollowedFeed): Int {
        checking = f.url
        Engine.queue.changed()
        val part = File(work, "feed-${System.nanoTime()}.part")
        val job = FetchJob(f.url)
        val fetcher = Fetcher(FetchDeps(meter = Engine.meter, slow = { Slow.isActive(Engine.mode, Engine.meter.slow) }, room = { it <= Feed.MAX_FEED_BYTES && Engine.room(it) }))
        val timer = Thread {
            try {
                Thread.sleep(CHECK_MS)
                fetcher.stop()
            } catch (e: InterruptedException) {
            }
        }.apply {
            isDaemon = true
            start()
        }
        val now = System.currentTimeMillis()
        var note = ""
        var queued = 0
        var skipped = 0
        var title = f.title
        var updated: FollowedFeed? = null
        try {
            val r = fetcher.fetch(job, part)
            timer.interrupt()
            if (!r.ok) {
                note = when {
                    r.stopped -> "the check took too long"
                    r.login -> "the feed asks for a sign-in; only public feeds can be followed"
                    r.room -> "the feed is too big"
                    else -> r.reason
                }
            } else if (job.got > Feed.MAX_FEED_BYTES) {
                note = "the feed is too big"
            } else {
                val parsed = Feed.parse(part.readText(Charsets.UTF_8), job.finalUrl.ifEmpty { f.url })
                title = parsed.title.ifEmpty { f.title }
                if (parsed.episodes.isEmpty()) note = "no episodes with a file were found"
                val fresh = Feed.newEpisodes(parsed.episodes, f.seen)
                val after = Feeds.afterCheck(f, title, parsed.episodes, fresh, now, note)
                updated = after.feed
                val room = maxOf(0, DownloadQueue.MAX_ITEMS - Engine.queue.size())
                val take = after.take.takeLast(room).filter { Links.notAllowed(it.url) == null }
                if (take.isNotEmpty()) {
                    val entries = take.map { e -> Triple(e.url, Links.normalize(e.url).first?.host ?: "", Feed.episodeName(updated.title, e)) }
                    queued = Engine.queue.addAfter(-1, entries, fixed = true).size
                }
                skipped = after.skipped + (after.take.size - take.size)
            }
        } catch (e: Exception) {
            note = "the feed could not be read (${e.javaClass.simpleName})"
        } finally {
            timer.interrupt()
            part.delete()
        }
        val next = updated ?: Feeds.clean(f.url, title, f.seen, now, note) ?: f
        synchronized(this) { list = list.map { if (it.url == f.url) next else it } }
        save()
        when {
            queued > 0 -> {
                val more = if (skipped > 0) " $skipped older new one${if (skipped == 1) " was" else "s were"} left out (at most ${Feeds.MAX_NEW_PER_CHECK} a check)." else ""
                Engine.say("$queued new episode${if (queued == 1) "" else "s"} of ${next.title} added to the queue.$more")
                if (!KeepAlive.visible) Notes.newEpisodes(c, queued, next.title)
            }
            note.isNotEmpty() -> Engine.say("${next.title}: $note.")
        }
        return queued
    }

    fun schedule(c: Context) {
        val js = c.getSystemService(JobScheduler::class.java) ?: return
        if (list.isEmpty()) {
            js.cancel(JOB_ID)
            return
        }
        if (js.getPendingJob(JOB_ID) != null) return
        val info = JobInfo.Builder(JOB_ID, ComponentName(c, FeedJobService::class.java))
            .setPeriodic(Feeds.EVERY_MS)
            .setRequiredNetworkType(JobInfo.NETWORK_TYPE_UNMETERED)
            .setPersisted(true)
            .build()
        try {
            js.schedule(info)
        } catch (e: Exception) {
        }
    }
}

class FeedJobService : JobService() {
    override fun onStartJob(params: JobParameters): Boolean {
        Engine.init(applicationContext)
        Thread {
            try {
                FeedWatch.tick(applicationContext, true)
            } finally {
                Engine.flush()
                jobFinished(params, false)
            }
        }.start()
        return true
    }

    override fun onStopJob(params: JobParameters): Boolean = false
}
