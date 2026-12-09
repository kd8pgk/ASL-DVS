package io.github.kd8pgk.nulldownloader

import java.io.File
import java.io.InputStream
import java.io.OutputStream
import java.security.MessageDigest
import java.util.concurrent.ConcurrentHashMap

class Downloader(
    private val base: File,
    private val meter: Meter,
    private val slow: () -> Boolean,
    private val room: (Long) -> Boolean,
    private val onProgress: () -> Unit,
    private val onChecking: (Int) -> Unit,
    private val depsFor: (FetchDeps) -> FetchDeps = { it },
    private val secretOf: (Item) -> Pair<String, String>? = { null },
    private val refused: (Item) -> Unit = {},
    private val gitHubApi: String = GitHub.API,
    private val gitHubGet: (String) -> GitHubAnswer = { GitHub.get(it, "NullDownloaderMobile") },
    private val installedOf: (String) -> String? = { null },
    private val bookGet: (String, Int, List<String>) -> GitHubAnswer = { url, max, hosts -> Books.get(url, max, hosts, "NullDownloaderMobile") },
) : Runner {
    val dlq = File(base, "dlq")
    val quarantine = File(base, "quarantine")
    private val fetchers = ConcurrentHashMap<Int, Fetcher>()

    init {
        dlq.mkdirs()
        quarantine.mkdirs()
    }

    fun partOf(item: Item) = File(dlq, "${item.id}.part")

    fun heldOf(item: Item) = File(quarantine, "${item.id}.bin")

    override fun run(item: Item): ItemResult? {
        if (!item.asFile) GitHub.updatePlatform(item.url)?.let { return GitHub.lookupUpdate(it, gitHubApi, installedOf, gitHubGet) }
        if (!item.asFile) GitHub.match(item.url)?.let { return GitHub.lookup(it, gitHubApi, gitHubGet) }
        if (!item.asFile && !item.noSite) Books.match(item.url)?.let { m -> return Books.lookup(m) { url, max -> bookGet(url, max, Books.hostsFor(m)) } }
        val f = Fetcher(depsFor(FetchDeps(meter = meter, slow = slow, room = room, onProgress = onProgress)))
        fetchers[item.id] = f
        val secret = secretOf(item)
        val r = try {
            f.fetch(item.job, partOf(item), secret)
        } finally {
            fetchers.remove(item.id)
        }
        if (!r.ok) {
            if (r.stopped) return null
            if (r.login) {
                if (secret == null) return ItemResult(DownloadQueue.LOGIN, r.reason)
                refused(item)
                return ItemResult(DownloadQueue.LOGIN, "${r.reason}; the sign-in you gave was not accepted, so it was forgotten")
            }
            return ItemResult(DownloadQueue.FAILED, r.reason)
        }
        if (!item.asFile && item.job.got in 1..Feed.MAX_FEED_BYTES) {
            val head = try {
                partOf(item).inputStream().use { s -> val b = ByteArray(2048); val n = s.read(b); if (n > 0) String(b, 0, n, Charsets.UTF_8) else "" }
            } catch (e: Exception) {
                ""
            }
            if (Feed.looksLikeFeed(item.job.type, head)) {
                return try {
                    val feed = Feed.parse(partOf(item).readText(Charsets.UTF_8), item.job.finalUrl.ifEmpty { item.url })
                    partOf(item).delete()
                    item.job.got = 0
                    item.job.total = 0
                    item.job.validator = ""
                    ItemResult(DownloadQueue.FEED, "a podcast feed: ${feed.episodes.size} episode${if (feed.episodes.size == 1) "" else "s"} with a file", name = Names.safe(feed.title), feed = feed)
                } catch (e: Exception) {
                    ItemResult(DownloadQueue.FAILED, "the feed could not be read (${e.javaClass.simpleName})")
                }
            }
        }
        if (!item.asFile && Page.isPage(item.job.type, item.job.got)) {
            return try {
                val html = partOf(item).readText(Charsets.UTF_8)
                val page = Page.filesOn(html, item.job.finalUrl.ifEmpty { item.url })
                partOf(item).delete()
                item.job.got = 0
                item.job.total = 0
                item.job.validator = ""
                val more = if (page.total > page.files.size) " (the first ${page.files.size} are listed)" else ""
                ItemResult(DownloadQueue.PAGE, "a web page: ${page.total} file link${if (page.total == 1) "" else "s"} found$more", page = page)
            } catch (e: Exception) {
                ItemResult(DownloadQueue.FAILED, "the page could not be read (${e.javaClass.simpleName})")
            }
        }
        onChecking(item.id)
        val fromServer = Names.safe(item.job.serverName.ifEmpty { Names.fromUrl(item.job.finalUrl.ifEmpty { item.url }) })
        val name = if (item.fixedName.isEmpty()) fromServer else {
            val ext = fromServer.substringAfterLast('.', "")
            if (Regex("\\.[A-Za-z0-9]{2,5}$").containsMatchIn(item.fixedName) || !Regex("^[A-Za-z0-9]{2,5}$").matches(ext)) item.fixedName else Names.safe("${item.fixedName}.$ext")
        }
        val held = heldOf(item)
        return try {
            held.delete()
            if (!partOf(item).renameTo(held)) return ItemResult(DownloadQueue.FAILED, "the file could not be moved into quarantine")
            val sha = Quarantine.sha256(held)
            val (v, size) = Quarantine.checkFile(held, name, item.job.type)
            val j = Expect.judge(v, sha, item.expect)
            ItemResult(DownloadQueue.READY, j.reason, name, j.verdict, j.label, sha, size)
        } catch (e: Exception) {
            ItemResult(DownloadQueue.FAILED, "the quarantine check failed (${e.message})")
        }
    }

    override fun abort(item: Item) {
        fetchers[item.id]?.stop()
    }

    fun discard(item: Item) {
        partOf(item).delete()
        heldOf(item).delete()
    }

    fun reconcile(items: List<Item>) {
        val keep = HashSet<String>()
        for (it in items) {
            val part = partOf(it)
            val held = heldOf(it)
            when (it.state) {
                DownloadQueue.CHECKING -> {
                    if (held.exists() && !part.exists()) held.renameTo(part)
                    it.state = DownloadQueue.WAITING
                }
                DownloadQueue.FETCHING -> it.state = DownloadQueue.WAITING
                DownloadQueue.READY -> if (!held.exists()) {
                    it.state = DownloadQueue.WAITING
                    it.verdict = ""
                    it.sha = ""
                    it.reason = "the checked file was missing, so it downloads again"
                    it.job.got = 0
                    it.job.validator = ""
                }
            }
            when (it.state) {
                DownloadQueue.READY -> keep += held.name
                DownloadQueue.RELEASED -> {}
                else -> if (part.exists()) {
                    keep += part.name
                    it.job.got = part.length()
                } else {
                    it.job.got = 0
                    it.job.validator = ""
                }
            }
        }
        dlq.listFiles()?.forEach { if (it.name !in keep) it.delete() }
        quarantine.listFiles()?.forEach { if (it.name !in keep) it.delete() }
    }

    companion object {
        fun copyHashed(input: InputStream, output: OutputStream): String {
            val md = MessageDigest.getInstance("SHA-256")
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                md.update(buf, 0, n)
                output.write(buf, 0, n)
            }
            output.flush()
            return hexOf(md.digest())
        }

        fun hashOf(input: InputStream): String {
            val md = MessageDigest.getInstance("SHA-256")
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                md.update(buf, 0, n)
            }
            return hexOf(md.digest())
        }
    }
}
