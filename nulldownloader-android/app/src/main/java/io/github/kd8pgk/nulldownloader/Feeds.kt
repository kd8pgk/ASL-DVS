package io.github.kd8pgk.nulldownloader

import java.io.File

class FollowedFeed(val url: String, val host: String, val title: String, val seen: List<String>, val checked: Long, val note: String)

class AfterCheck(val feed: FollowedFeed, val take: List<Episode>, val skipped: Int)

object Feeds {
    const val FORMAT = 1
    const val MAX_FEEDS = 100
    const val MAX_SEEN = 1000
    const val EVERY_MS = 6L * 60 * 60 * 1000
    const val MAX_NEW_PER_CHECK = 20
    private val CONTROL = Regex("[\\x00-\\x1f\\x7f]")

    private fun text(v: Any?, max: Int): String = (v as? String ?: "").replace(CONTROL, "").take(max)

    fun clean(url: String, title: String, seen: List<String>, checked: Long, note: String): FollowedFeed? {
        val link = Links.normalize(url).first ?: return null
        if (Links.notAllowed(link.url) != null) return null
        val keys = LinkedHashSet<String>()
        for (k in seen) if (k.length <= 500) {
            keys.remove(k)
            keys += k
        }
        val t = title.replace(CONTROL, "").take(200).ifEmpty { link.host }
        return FollowedFeed(link.url, link.host, t, keys.toList().takeLast(MAX_SEEN), if (checked in 0..4_102_444_800_000L) checked else 0L, note.replace(CONTROL, "").take(200))
    }

    fun encode(feeds: List<FollowedFeed>): String {
        val b = StringBuilder("{\"format\":").append(FORMAT).append(",\"feeds\":[")
        for ((i, f) in feeds.withIndex()) {
            if (i > 0) b.append(',')
            b.append("{\"url\":").append(QueueStore.quote(f.url))
                .append(",\"title\":").append(QueueStore.quote(f.title))
                .append(",\"checked\":").append(f.checked)
                .append(",\"note\":").append(QueueStore.quote(f.note))
                .append(",\"seen\":[")
            f.seen.forEachIndexed { j, k ->
                if (j > 0) b.append(',')
                b.append(QueueStore.quote(k))
            }
            b.append("]}")
        }
        return b.append("]}\n").toString()
    }

    fun decode(text: String?): List<FollowedFeed>? {
        val root = MiniJson.map(MiniJson.parse(text)) ?: return null
        if (MiniJson.number(root["format"]).toInt() != FORMAT) return null
        val list = MiniJson.list(root["feeds"]) ?: return null
        val out = mutableListOf<FollowedFeed>()
        for (raw in list) {
            val m = MiniJson.map(raw) ?: continue
            val seen = (MiniJson.list(m["seen"]) ?: emptyList()).mapNotNull { it as? String }
            val checked = MiniJson.number(m["checked"]).let { if (it.isNaN()) 0L else it.toLong() }
            val f = clean(text(m["url"], Links.MAX_URL + 1), text(m["title"], 400), seen, checked, text(m["note"], 400)) ?: continue
            if (out.none { it.url == f.url }) out += f
            if (out.size >= MAX_FEEDS) break
        }
        return out
    }

    fun due(f: FollowedFeed, now: Long, startedAt: Long): Boolean =
        f.checked <= 0L || f.checked < startedAt || now - f.checked >= EVERY_MS

    fun afterCheck(f: FollowedFeed, title: String, episodes: List<Episode>, fresh: List<Episode>, now: Long, note: String): AfterCheck {
        val take = fresh.takeLast(MAX_NEW_PER_CHECK)
        val updated = clean(f.url, title.ifEmpty { f.title }, episodes.map { it.key }.distinct(), now, note) ?: f
        return AfterCheck(updated, take, fresh.size - take.size)
    }

    fun read(file: File): Pair<List<FollowedFeed>, String> {
        if (!file.exists()) return emptyList<FollowedFeed>() to ""
        val text = try {
            if (file.length() > 8L * 1024 * 1024) null else file.readText(Charsets.UTF_8)
        } catch (e: Exception) {
            null
        }
        val list = decode(text)
        if (list != null) return list to ""
        val aside = File(file.parentFile, file.name + ".damaged")
        aside.delete()
        if (!file.renameTo(aside)) file.delete()
        return emptyList<FollowedFeed>() to "The followed feeds could not be read, so they were set aside."
    }
}
