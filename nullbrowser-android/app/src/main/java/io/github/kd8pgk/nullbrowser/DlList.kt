package io.github.kd8pgk.nullbrowser

import java.net.URI
import java.net.URLDecoder

data class DlLink(val href: String, val name: String = "", val type: String = "", val media: Boolean = false)

data class DlEntry(val href: String, val kind: DlKind, val name: String, val path: String, val host: String)

class DlScan(val list: List<DlEntry>, val total: Int, val candidates: List<String>, val skipped: Int)

object DlList {
    private val CONTROL = Regex("[\\u0000-\\u001f\\u007f]")
    private val EXT_TAIL = Regex("\\.([A-Za-z][A-Za-z0-9]{1,4})$")

    fun displayOf(url: String): DlEntryText {
        val u = try {
            URI(url)
        } catch (_: Exception) {
            return DlEntryText("", "", "")
        }
        var path = u.path ?: ""
        path = CONTROL.replace(path, "?")
        val name = path.trimEnd('/').substringAfterLast('/').ifEmpty { path }
        return DlEntryText(name.take(140), path.take(300), (u.host ?: "") + (if (u.port >= 0) ":" + u.port else ""))
    }

    class DlEntryText(val name: String, val path: String, val host: String)

    private fun kindOfQuery(query: String?): DlKind? {
        if (query.isNullOrEmpty()) return null
        for (pair in query.split('&')) {
            val value = pair.substringAfter('=', "")
            if (value.isEmpty()) continue
            val decoded = try {
                URLDecoder.decode(value, "UTF-8")
            } catch (_: Exception) {
                value
            }
            val k = DlChecks.kindOfPath(decoded.substringBefore('?').substringBefore('#'))
            if (k != null) return k
        }
        return null
    }

    private fun kindOfHint(link: DlLink, u: URI): DlKind? =
        DlChecks.kindOfPath(u.path) ?: DlChecks.kindOfPath(link.name) ?: DlChecks.kindOfMime(link.type) ?: kindOfQuery(u.rawQuery)

    fun skippedExt(pathname: String): Boolean {
        val m = EXT_TAIL.find(pathname) ?: return false
        return !DlChecks.DYNAMIC.contains(m.groupValues[1].lowercase())
    }

    private fun parse(href: String, base: URI): URI? {
        if (href.isEmpty() || href.length > 4096) return null
        return try {
            val u = base.resolve(URI(href.replace(" ", "%20")))
            if (u.scheme != "http" && u.scheme != "https") return null
            URI(u.scheme, u.rawAuthority, u.path, u.query, null)
        } catch (_: Exception) {
            null
        }
    }

    fun sortCap(entries: Collection<DlEntry>): Pair<List<DlEntry>, Int> {
        val all = entries.sortedWith(compareBy<DlEntry> { it.path }.thenBy { it.href })
        return Pair(all.take(DlChecks.MAX_LIST), all.size)
    }

    fun entryFor(href: String, kind: DlKind): DlEntry {
        val d = displayOf(href)
        return DlEntry(href, kind, d.name, d.path, d.host)
    }

    fun buildScan(links: List<DlLink>, pageUrl: String): DlScan {
        val base = try {
            URI(pageUrl)
        } catch (_: Exception) {
            return DlScan(emptyList(), 0, emptyList(), 0)
        }
        val here = base.toString().substringBefore('#')
        val known = LinkedHashMap<String, DlEntry>()
        val cands = LinkedHashMap<String, Int>()
        val order = HashMap<String, Int>()
        for (l in links) {
            val u = parse(l.href, base) ?: continue
            val key = u.toString()
            if (known.containsKey(key)) continue
            val kind = kindOfHint(l, u)
            if (kind != null) {
                val shown = displayOf(key)
                var name = shown.name
                if (DlChecks.kindOfPath(u.path) == null && DlChecks.kindOfPath(l.name) != null) name = l.name.substringAfterLast('/').take(140)
                known[key] = DlEntry(key, kind, name, shown.path, shown.host)
                cands.remove(key)
                continue
            }
            if (cands.containsKey(key) || key == here) continue
            if (!l.media && l.name.isEmpty() && l.type.isEmpty() && u.rawQuery.isNullOrEmpty() && skippedExt(u.path ?: "")) continue
            val tier = when {
                l.media -> 2
                Sites.siteOfHost(u.host) != Sites.siteOfHost(base.host) -> 3
                u.host != base.host -> 0
                else -> 1
            }
            order[key] = cands.size
            cands[key] = tier
        }
        val ranked = cands.entries.sortedWith(compareBy<Map.Entry<String, Int>> { it.value }.thenBy { order[it.key] ?: 0 })
        val (list, total) = sortCap(known.values)
        return DlScan(list, total, ranked.take(DlChecks.MAX_PROBES).map { it.key }, maxOf(0, ranked.size - DlChecks.MAX_PROBES))
    }

    fun parseLinks(json: String?): List<DlLink> {
        val root = MiniJson.map(MiniJson.parse(json)) ?: return emptyList()
        val items = MiniJson.list(root["items"]) ?: return emptyList()
        val out = ArrayList<DlLink>()
        for (raw in items.take(2000)) {
            val o = MiniJson.map(raw) ?: continue
            val href = MiniJson.text(o["href"], 4096)
            if (href.isEmpty()) continue
            out.add(DlLink(href, MiniJson.text(o["name"], 200), MiniJson.text(o["type"], 100), o["media"] == true))
        }
        return out
    }
}

class DlItem(val id: Int, val entry: DlEntry, val cookie: String) {
    @Volatile
    var state = "waiting"

    @Volatile
    var reason = ""

    @Volatile
    var saved = ""

    @Volatile
    var abort: (() -> Unit)? = null
}

class DlQueue {
    private val items = ArrayList<DlItem>()
    private var seq = 0
    private var batchBytes = 0L

    @Synchronized
    fun add(entries: List<DlEntry>, cookie: String = ""): List<DlItem> {
        val added = ArrayList<DlItem>()
        for (e in entries) {
            seq += 1
            val item = DlItem(seq, e, cookie)
            items.add(item)
            added.add(item)
        }
        return added
    }

    @Synchronized
    fun takeNext(): DlItem? {
        val next = items.firstOrNull { it.state == "waiting" }
        if (next == null) {
            batchBytes = 0
            return null
        }
        next.state = "downloading"
        return next
    }

    @Synchronized
    fun batchRoom(extra: Long): Boolean = batchBytes + extra <= DlChecks.MAX_BATCH_BYTES

    @Synchronized
    fun addBytes(n: Long) {
        batchBytes += n
    }

    @Synchronized
    fun finish(item: DlItem, ok: Boolean, saved: String, reason: String, login: Boolean) {
        if (item.state == "cancelled") return
        item.state = if (ok) "done" else if (login) "login" else "refused"
        item.saved = saved
        item.reason = reason
    }

    @Synchronized
    fun cancel(id: Int): Boolean {
        val item = items.firstOrNull { it.id == id } ?: return false
        when (item.state) {
            "waiting", "login", "refused" -> item.state = "cancelled"
            "downloading" -> {
                item.state = "cancelled"
                item.abort?.invoke()
            }
        }
        return true
    }

    @Synchronized
    fun cancelAll() {
        for (item in items) {
            if (item.state == "waiting") item.state = "cancelled"
            if (item.state == "downloading") {
                item.state = "cancelled"
                item.abort?.invoke()
            }
        }
    }

    @Synchronized
    fun remove(id: Int): Boolean {
        val i = items.indexOfFirst { it.id == id }
        if (i < 0 || items[i].state == "downloading") return false
        items.removeAt(i)
        return true
    }

    @Synchronized
    fun clear() {
        items.removeAll { it.state != "downloading" }
    }

    @Synchronized
    fun get(id: Int): DlItem? = items.firstOrNull { it.id == id }

    @Synchronized
    fun snapshot(): List<DlItem> = ArrayList(items)

    @Synchronized
    fun busy(): Boolean = items.any { it.state == "downloading" || it.state == "waiting" }
}
