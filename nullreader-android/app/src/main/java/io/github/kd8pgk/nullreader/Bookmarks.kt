package io.github.kd8pgk.nullreader

import java.io.File
import java.io.FileOutputStream
import java.security.MessageDigest
import java.security.SecureRandom

data class Bookmark(val id: String, val hash: String, val name: String, val size: Long, val at: Long, val pct: Int, val label: String)

object Bookmarks {
    const val FILE = "bookmarks.json"
    const val MAX_BOOKMARKS = 2000
    const val MAX_PER_BOOK = 200
    const val MAX_FILE_BYTES = 2L * 1024 * 1024
    const val MAX_LABEL = 120
    const val MAX_NAME = 200

    private val ID = Regex("^[0-9a-f]{12}$")
    private val SHA = Regex("^[0-9a-f]{64}$")
    private val SPACES = Regex("\\s+")
    private val random = SecureRandom()

    fun cleanText(value: String?, max: Int): String {
        val b = StringBuilder()
        for (c in value ?: "") b.append(if (c.code < 32 || c.code == 127 || c == ' ' || c == ' ') ' ' else c)
        return b.toString().replace(SPACES, " ").trim().take(max)
    }

    fun baseName(value: String?): String {
        val s = (value ?: "").replace('\\', '/')
        return cleanText(s.substring(s.lastIndexOf('/') + 1), MAX_NAME)
    }

    fun clean(id: String, hash: String, name: String?, size: Long, at: Long, pct: Double, label: String?): Bookmark? {
        if (!ID.matches(id) || !SHA.matches(hash) || size < 0 || at < 0) return null
        val p = if (pct.isNaN() || pct.isInfinite()) 0 else Math.round(pct).toInt().coerceIn(0, 100)
        return Bookmark(id, hash, baseName(name).ifEmpty { "untitled" }, size, at, p, cleanText(label, MAX_LABEL))
    }

    fun cleanList(list: List<Bookmark>): List<Bookmark> {
        val out = ArrayList<Bookmark>()
        val ids = HashSet<String>()
        for (e in list) {
            val c = clean(e.id, e.hash, e.name, e.size, e.at, e.pct.toDouble(), e.label) ?: continue
            if (!ids.add(c.id)) continue
            out.add(c)
            if (out.size >= MAX_BOOKMARKS) break
        }
        return out
    }

    fun newId(): String {
        val b = ByteArray(6)
        random.nextBytes(b)
        return b.joinToString("") { String.format("%02x", it.toInt() and 0xff) }
    }

    fun hashOf(data: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(data).joinToString("") { String.format("%02x", it.toInt() and 0xff) }

    class Added(val list: List<Bookmark>, val entry: Bookmark?, val error: String)

    fun add(list: List<Bookmark>, hash: String, name: String, size: Long, at: Long, pct: Double, label: String): Added {
        val c = clean(newId(), hash, name, size, at, pct, label) ?: return Added(list, null, "that bookmark could not be made")
        if (list.size >= MAX_BOOKMARKS) return Added(list, null, "there are already $MAX_BOOKMARKS bookmarks; remove some first")
        if (list.count { it.hash == c.hash } >= MAX_PER_BOOK) return Added(list, null, "this book already has $MAX_PER_BOOK bookmarks")
        if (list.any { it.hash == c.hash && it.at == c.at }) return Added(list, null, "there is already a bookmark here")
        return Added(list + c, c, "")
    }

    fun remove(list: List<Bookmark>, id: String): List<Bookmark> = list.filter { it.id != id }

    fun rename(list: List<Bookmark>, id: String, label: String): List<Bookmark> =
        list.map { if (it.id == id) it.copy(label = cleanText(label, MAX_LABEL)) else it }

    fun quote(s: String): String {
        val b = StringBuilder("\"")
        for (c in s) {
            when {
                c == '"' -> b.append("\\\"")
                c == '\\' -> b.append("\\\\")
                c.code < 32 || c == ' ' || c == ' ' -> b.append(String.format(java.util.Locale.US, "\\u%04x", c.code))
                else -> b.append(c)
            }
        }
        return b.append('"').toString()
    }

    fun encode(list: List<Bookmark>): String {
        val b = StringBuilder("{\"version\":1,\"bookmarks\":[")
        var first = true
        for (e in cleanList(list)) {
            if (!first) b.append(',')
            first = false
            b.append("{\"id\":").append(quote(e.id))
            b.append(",\"hash\":").append(quote(e.hash))
            b.append(",\"name\":").append(quote(e.name))
            b.append(",\"size\":").append(e.size)
            b.append(",\"at\":").append(e.at)
            b.append(",\"pct\":").append(e.pct)
            b.append(",\"label\":").append(quote(e.label)).append('}')
        }
        return b.append("]}\n").toString()
    }

    fun decode(text: String?): List<Bookmark>? {
        val root = MiniJson.map(MiniJson.parse(text)) ?: return null
        if (MiniJson.number(root["version"]) != 1.0) return null
        val items = MiniJson.list(root["bookmarks"]) ?: return null
        val out = ArrayList<Bookmark>()
        for (v in items) {
            val m = MiniJson.map(v) ?: continue
            val size = MiniJson.number(m["size"])
            val at = MiniJson.number(m["at"])
            if (size != Math.floor(size) || at != Math.floor(at) || size > 9e15 || at > 9e15) continue
            val c = clean(
                MiniJson.text(m["id"], 40), MiniJson.text(m["hash"], 100), MiniJson.text(m["name"], 1000),
                size.toLong(), at.toLong(), MiniJson.number(m["pct"]), MiniJson.text(m["label"], 1000),
            ) ?: continue
            out.add(c)
        }
        return cleanList(out)
    }
}

class BookmarkFile(private val dir: File) {
    val file get() = File(dir, Bookmarks.FILE)
    val damaged get() = File(dir, Bookmarks.FILE + ".damaged")

    fun read(): Pair<List<Bookmark>, String> {
        val f = file
        if (!f.exists()) return emptyList<Bookmark>() to ""
        if (!f.isFile) return emptyList<Bookmark>() to "The bookmarks file is not a plain file, so it was not read."
        val text = try {
            if (f.length() > Bookmarks.MAX_FILE_BYTES) null else f.readText(Charsets.UTF_8)
        } catch (e: Exception) {
            return emptyList<Bookmark>() to "The bookmarks file could not be read."
        }
        val list = Bookmarks.decode(text)
        if (list == null) {
            damaged.delete()
            if (!f.renameTo(damaged)) f.delete()
            return emptyList<Bookmark>() to "The bookmarks file was damaged and was set aside as bookmarks.json.damaged."
        }
        return list to ""
    }

    @Synchronized
    fun write(list: List<Bookmark>): Boolean {
        dir.mkdirs()
        val tmp = File(dir, Bookmarks.FILE + ".tmp")
        return try {
            FileOutputStream(tmp).use {
                it.write(Bookmarks.encode(list).toByteArray(Charsets.UTF_8))
                it.fd.sync()
            }
            if (!tmp.renameTo(file)) throw IllegalStateException("not moved")
            true
        } catch (e: Exception) {
            tmp.delete()
            false
        }
    }
}
