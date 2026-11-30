package io.github.kd8pgk.nullbrowser

import android.os.Handler
import android.os.Looper
import android.webkit.CookieManager
import android.webkit.WebView
import java.net.HttpURLConnection
import java.net.URL
import java.util.concurrent.Executors

class DlGuard(
    private val web: WebView,
    private val say: (String) -> Unit,
    private val save: (ByteArray, String, String) -> String?,
    private val changed: () -> Unit,
) {
    class Probed(val kind: DlKind?, val cache: Boolean)

    var allowed = false
        private set
    var asking = true
        private set
    var note = ""
        private set
    var total = 0
        private set
    var skipped = 0
        private set
    var probing = 0
        private set
    var list: List<DlEntry> = emptyList()
        private set
    var userAgent = ""
    var onFakeFile: ((String) -> Unit)? = null
    val queue = DlQueue()

    private val ui = Handler(Looper.getMainLooper())
    private val worker = Executors.newSingleThreadExecutor()
    private val prober = Executors.newFixedThreadPool(4)
    private var known: List<DlEntry> = emptyList()
    private var cands: List<String> = emptyList()
    private val probed = HashMap<String, DlEntry?>()
    private val inflight = HashSet<String>()
    private var epoch = 0
    private var scanSeq = 0
    private var listFor = ""

    fun answer(yes: Boolean) {
        allowed = yes
        asking = false
        if (!yes) {
            queue.cancelAll()
            cancelProbes()
        }
        changed()
    }

    fun ask() {
        asking = true
    }

    fun resetPage() {
        epoch += 1
        known = emptyList()
        cands = emptyList()
        probed.clear()
        inflight.clear()
        list = emptyList()
        total = 0
        skipped = 0
        probing = 0
        note = ""
        listFor = ""
    }

    fun wipe() {
        queue.cancelAll()
        queue.clear()
        resetPage()
        allowed = false
        asking = true
        changed()
    }

    fun shutdown() {
        queue.cancelAll()
        worker.shutdownNow()
        prober.shutdownNow()
    }

    fun cancelProbes() {
        epoch += 1
        inflight.clear()
        probing = 0
    }

    private fun merge() {
        val entries = LinkedHashMap<String, DlEntry>()
        for (e in known) entries[e.href] = e
        for (h in cands) probed[h]?.let { if (!entries.containsKey(h)) entries[h] = it }
        val (shown, count) = DlList.sortCap(entries.values)
        list = shown
        total = count
    }

    fun scan(probe: Boolean) {
        val url = web.url
        if (url == null || !(url.startsWith("http://") || url.startsWith("https://"))) {
            resetPage()
            changed()
            return
        }
        scanSeq += 1
        val seq = scanSeq
        val ep = epoch
        web.evaluateJavascript(DlScripts.SCAN_JS) { json ->
            if (seq != scanSeq || ep != epoch || web.url != url) return@evaluateJavascript
            val links = DlList.parseLinks(json).filter { !it.href.contains(Gallery.PIC_HOST) }
            if (json == null || json == "null") {
                note = "Could not read this page."
            } else {
                note = ""
            }
            val built = DlList.buildScan(links, url)
            known = built.list
            cands = built.candidates
            skipped = built.skipped
            listFor = url
            merge()
            if (probe && allowed) startProbes(ep)
            changed()
        }
    }

    private fun startProbes(ep: Int) {
        for (href in cands) {
            if (probed.containsKey(href) || inflight.contains(href)) continue
            inflight.add(href)
            probing += 1
            prober.execute {
                val r = probeFile(href)
                ui.post {
                    if (ep != epoch) return@post
                    inflight.remove(href)
                    probing = maxOf(0, probing - 1)
                    if (r.cache) probed[href] = r.kind?.let { DlList.entryFor(href, it) }
                    merge()
                    changed()
                }
            }
        }
    }

    private fun nextUrl(url: URL, location: String?, hops: Int): URL? {
        if (location == null || hops > 5) return null
        val n = try {
            URL(url, location)
        } catch (_: Exception) {
            return null
        }
        if (n.protocol != "https" && n.protocol != "http") return null
        if (url.protocol == "https" && n.protocol == "http") return null
        return n
    }

    private fun probeFile(start: String): Probed {
        var url = try {
            URL(start)
        } catch (_: Exception) {
            return Probed(null, true)
        }
        var hops = 0
        while (true) {
            val c = try {
                url.openConnection() as HttpURLConnection
            } catch (_: Exception) {
                return Probed(null, false)
            }
            try {
                c.instanceFollowRedirects = false
                c.connectTimeout = 5000
                c.readTimeout = 5000
                c.setRequestProperty("Range", "bytes=0-511")
                c.setRequestProperty("Accept", "*/*")
                if (userAgent.isNotEmpty()) c.setRequestProperty("User-Agent", userAgent)
                val code = c.responseCode
                if (code in 300..399) {
                    url = nextUrl(url, c.getHeaderField("Location"), ++hops) ?: return Probed(null, true)
                    continue
                }
                if (code != 200 && code != 206) return Probed(null, true)
                val type = c.contentType ?: ""
                if (Regex("^(text|application/(json|xml|javascript|xhtml))", RegexOption.IGNORE_CASE).containsMatchIn(type.trim())) return Probed(null, true)
                val buf = ByteArray(512)
                var n = 0
                c.inputStream.use {
                    while (n < buf.size) {
                        val r = it.read(buf, n, buf.size - n)
                        if (r < 0) break
                        n += r
                    }
                }
                return Probed(DlChecks.kindOfProbe(buf.copyOf(n), type), true)
            } catch (_: Exception) {
                return Probed(null, false)
            } finally {
                c.disconnect()
            }
        }
    }

    private fun current(href: String): DlEntry? = if (listFor.isNotEmpty() && listFor.substringBefore('#') == (web.url ?: "").substringBefore('#')) list.firstOrNull { it.href == href } else null

    fun downloadOne(href: String): Boolean {
        if (!allowed) return false
        val e = current(href)
        if (e == null) {
            scan(true)
            return false
        }
        queue.add(listOf(e))
        kick()
        changed()
        return true
    }

    fun downloadAll(): Boolean {
        if (!allowed || list.isEmpty()) return false
        val url = web.url ?: return false
        if (listFor.substringBefore('#') != url.substringBefore('#')) {
            scan(true)
            return false
        }
        queue.add(list)
        kick()
        changed()
        return true
    }

    fun retryWithSignIn(id: Int) {
        val item = queue.get(id) ?: return
        if (item.state != "login") return
        val cookie = CookieManager.getInstance().getCookie(item.entry.href)
        if (cookie.isNullOrEmpty()) {
            say("This site has no sign-in cookie to send, so the file was not fetched.")
            return
        }
        queue.remove(id)
        queue.add(listOf(item.entry), cookie)
        kick()
        changed()
    }

    fun cancel(id: Int) {
        queue.cancel(id)
        changed()
    }

    fun remove(id: Int) {
        queue.remove(id)
        changed()
    }

    fun clearFinished() {
        queue.clear()
        changed()
    }

    fun cancelAll() {
        queue.cancelAll()
        changed()
    }

    private fun kick() {
        worker.execute {
            while (true) {
                val item = queue.takeNext() ?: break
                ui.post { changed() }
                run(item)
                ui.post { changed() }
            }
        }
    }

    private class Got(val bytes: ByteArray?, val name: String, val reason: String, val login: Boolean)

    private fun run(item: DlItem) {
        if (!allowed) {
            queue.finish(item, false, "", "Downloads are off.", false)
            return
        }
        val got = fetch(item)
        val bytes = got.bytes
        if (bytes == null) {
            queue.finish(item, false, "", got.reason, got.login)
            return
        }
        if (!queue.batchRoom(bytes.size.toLong())) {
            queue.finish(item, false, "", "the batch limit was reached", false)
            return
        }
        val kind = item.entry.kind
        val sha = DlChecks.sha256(bytes)
        val check = DlChecks.check(kind, bytes, sha)
        if (!check.ok) {
            if (check.reason.startsWith("not really") || check.reason.startsWith("it contains")) onFakeFile?.invoke(item.entry.href)
            queue.addBytes(bytes.size.toLong())
            queue.finish(item, false, "", check.reason, false)
            return
        }
        val name = DlChecks.safeName(got.name.ifEmpty { item.entry.name }, kind)
        val saved = try {
            save(bytes, name, kind.mimes[0])
        } catch (_: Exception) {
            null
        }
        queue.addBytes(bytes.size.toLong())
        if (saved == null) queue.finish(item, false, "", "it could not be saved", false) else queue.finish(item, true, saved, "", false)
    }

    private fun fetch(item: DlItem): Got {
        var url = try {
            URL(item.entry.href)
        } catch (_: Exception) {
            return Got(null, "", "the address could not be opened", false)
        }
        var hops = 0
        var tries = 0
        var serverName = ""
        while (true) {
            if (item.state == "cancelled") return Got(null, "", "cancelled", false)
            val c = try {
                url.openConnection() as HttpURLConnection
            } catch (_: Exception) {
                return Got(null, "", "the address could not be opened", false)
            }
            item.abort = { c.disconnect() }
            try {
                c.instanceFollowRedirects = false
                c.connectTimeout = 15000
                c.readTimeout = 30000
                c.setRequestProperty("Accept", "*/*")
                if (userAgent.isNotEmpty()) c.setRequestProperty("User-Agent", userAgent)
                if (hops == 0 && item.cookie.isNotEmpty()) c.setRequestProperty("Cookie", item.cookie)
                val code = c.responseCode
                if (code in 300..399) {
                    url = nextUrl(url, c.getHeaderField("Location"), ++hops) ?: return Got(null, "", "the redirect is not followed", false)
                    continue
                }
                if (code == 401 || code == 403) return if (item.cookie.isNotEmpty()) Got(null, "", "the sign-in was refused", false) else Got(null, "", "This site asks for a sign-in.", true)
                if (code >= 500 || code == 408 || code == 429) throw java.io.IOException("busy")
                if (code !in 200..299) return Got(null, "", "the site answered $code", false)
                if (c.contentLengthLong > DlChecks.MAX_FILE_BYTES) return Got(null, "", "the file is too big", false)
                Regex("filename\\*?=(?:UTF-8'')?\"?([^\";]+)\"?", RegexOption.IGNORE_CASE).find(c.getHeaderField("Content-Disposition") ?: "")?.let {
                    serverName = try {
                        java.net.URLDecoder.decode(it.groupValues[1], "UTF-8")
                    } catch (_: Exception) {
                        it.groupValues[1]
                    }
                }
                val out = java.io.ByteArrayOutputStream()
                val buf = ByteArray(64 * 1024)
                c.inputStream.use { input ->
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        if (out.size() + n > DlChecks.MAX_FILE_BYTES) return Got(null, "", "the file is too big", false)
                        out.write(buf, 0, n)
                    }
                }
                val expected = c.contentLengthLong
                if (expected > 0 && out.size() < expected) throw java.io.IOException("short body")
                return Got(out.toByteArray(), serverName, "", false)
            } catch (_: java.io.IOException) {
                if (item.state == "cancelled") return Got(null, "", "cancelled", false)
                tries += 1
                if (tries > 5) return Got(null, "", "the line dropped too many times", false)
                try {
                    Thread.sleep(Slow.backoffMs(tries))
                } catch (_: InterruptedException) {
                    return Got(null, "", "cancelled", false)
                }
            } catch (_: Exception) {
                return Got(null, "", "it could not be fetched", false)
            } finally {
                c.disconnect()
                item.abort = null
            }
        }
    }
}
