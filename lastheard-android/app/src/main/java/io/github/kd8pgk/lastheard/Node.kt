package io.github.kd8pgk.lastheard

import android.content.Context
import android.net.Uri
import android.net.http.SslCertificate
import android.os.Build
import org.json.JSONArray
import org.json.JSONObject
import java.security.MessageDigest
import java.util.UUID

data class Node(
    val id: String,
    val name: String,
    val host: String,
    val port: Int,
    val https: Boolean,
    val pin: String = "",
) {
    val origin: String
        get() = (if (https) "https" else "http") + "://" + (if (host.contains(':')) "[$host]" else host) + ":" + port

    val title: String
        get() = name.ifBlank { host }

    fun sameOrigin(uri: Uri?): Boolean {
        if (uri == null) return false
        val scheme = uri.scheme?.lowercase() ?: return false
        val p = if (uri.port != -1) uri.port else if (scheme == "https") 443 else 80
        return scheme == (if (https) "https" else "http") &&
            uri.host.orEmpty().trim('[', ']').equals(host, ignoreCase = true) && p == port
    }

    fun httpsUpgrade(uri: Uri?): Boolean {
        if (https || uri == null || uri.scheme?.lowercase() != "https") return false
        val p = if (uri.port != -1) uri.port else 443
        return uri.host.orEmpty().trim('[', ']').equals(host, ignoreCase = true) && p == port
    }

    fun toJson(): JSONObject = JSONObject()
        .put("id", id).put("name", name).put("host", host)
        .put("port", port).put("https", https).put("pin", pin)

    companion object {
        const val DEFAULT_PORT = 8992
        private val HOST_RE = Regex("^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$|^[0-9A-Fa-f:.]{2,45}$")

        fun fromJson(o: JSONObject) = Node(
            o.optString("id").ifEmpty { UUID.randomUUID().toString() },
            o.optString("name"),
            o.optString("host"),
            o.optInt("port", DEFAULT_PORT),
            o.optBoolean("https", true),
            o.optString("pin"),
        )

        fun validHost(h: String) = HOST_RE.matches(h)

        fun isWeb(scheme: String?): Boolean {
            val s = scheme?.lowercase()
            return s == "http" || s == "https"
        }

        fun parseAddress(text: String): Triple<String, Int?, Boolean?> {
            var t = text.trim()
            var https: Boolean? = null
            val sep = t.indexOf("://")
            if (sep >= 0) {
                https = when (t.substring(0, sep).lowercase()) {
                    "https" -> true
                    "http" -> false
                    else -> return Triple(text.trim(), null, null)
                }
                t = t.substring(sep + 3)
            }
            val cut = t.indexOfFirst { it == '/' || it == '?' || it == '#' }
            if (cut >= 0) t = t.substring(0, cut)
            val at = t.lastIndexOf('@')
            if (at >= 0) t = t.substring(at + 1)
            var host = t
            var port: Int? = null
            if (t.startsWith("[")) {
                val end = t.indexOf(']')
                if (end > 0) {
                    host = t.substring(1, end)
                    val rest = t.substring(end + 1)
                    if (rest.startsWith(":")) port = rest.substring(1).toIntOrNull()
                }
            } else if (t.count { it == ':' } == 1) {
                val p = t.substringAfter(':').toIntOrNull()
                if (p != null) {
                    host = t.substringBefore(':')
                    port = p
                }
            }
            return Triple(host.trim('[', ']'), port, https)
        }
    }
}

object NodeStore {
    private const val PREFS = "lastheard"
    private const val KEY_NODES = "nodes"
    private const val KEY_KEEP_ON = "keep_screen_on"

    private fun prefs(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun all(c: Context): List<Node> {
        val arr = try {
            JSONArray(prefs(c).getString(KEY_NODES, "[]"))
        } catch (e: org.json.JSONException) {
            JSONArray()
        }
        return (0 until arr.length()).mapNotNull { arr.optJSONObject(it)?.let(Node::fromJson) }
            .filter { Node.validHost(it.host) && it.port in 1..65535 }
    }

    private fun write(c: Context, nodes: List<Node>) {
        val arr = JSONArray()
        nodes.forEach { arr.put(it.toJson()) }
        prefs(c).edit().putString(KEY_NODES, arr.toString()).apply()
    }

    fun get(c: Context, id: String?) = all(c).firstOrNull { it.id == id }

    fun put(c: Context, node: Node) {
        val list = all(c).toMutableList()
        val i = list.indexOfFirst { it.id == node.id }
        if (i >= 0) list[i] = node else list.add(node)
        write(c, list)
    }

    fun delete(c: Context, id: String) = write(c, all(c).filter { it.id != id })

    fun keepScreenOn(c: Context) = prefs(c).getBoolean(KEY_KEEP_ON, false)

    fun setKeepScreenOn(c: Context, on: Boolean) = prefs(c).edit().putBoolean(KEY_KEEP_ON, on).apply()
}

object Certs {
    fun fingerprint(der: ByteArray): String =
        MessageDigest.getInstance("SHA-256").digest(der).joinToString(":") { "%02X".format(it) }

    fun der(cert: SslCertificate?): ByteArray? {
        if (cert == null) return null
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            cert.x509Certificate?.encoded
        } else {
            SslCertificate.saveState(cert).getByteArray("x509-certificate")
        }
    }

    fun pretty(fp: String): String = fp.split(":").chunked(8).joinToString("\n") { it.joinToString(":") }
}
