package io.github.kd8pgk.nodetalker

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
    val awayHost: String = "",
    val awayPort: Int = 443,
    val awayHttps: Boolean = true,
    val awayAuto: Boolean = true,
    val viaAway: Boolean = false,
    val lanIp: String = "",
    val viaLan: Boolean = false,
    val lanPin: String = "",
    val lhPin: String = "",
) {
    val hasLan: Boolean
        get() = !viaAway && !viaLan && lanIp.isNotEmpty() && !lanIp.equals(host, true) &&
            lanIp.all { it.isDigit() || it == '.' } && validHost(lanIp) && (!https || pin.isNotEmpty() || lanPin.isNotEmpty())

    fun useLan(): Node = if (!hasLan) this else copy(host = lanIp, viaLan = true, pin = pin.ifEmpty { lanPin })

    val hasAway: Boolean
        get() = !viaAway && awayHost.isNotEmpty() && validHost(awayHost) && awayPort in 1..65535

    fun useAway(): Node =
        if (!hasAway) this else copy(host = awayHost, port = awayPort, https = awayHttps, pin = "", viaAway = true)

    val awayText: String
        get() {
            if (awayHost.isEmpty()) return ""
            val std = if (awayHttps) 443 else 80
            return (if (awayHttps) "https" else "http") + "://" + (if (awayHost.contains(':')) "[$awayHost]" else awayHost) +
                (if (awayPort == std) "" else ":$awayPort")
        }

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
        .put("away_host", awayHost).put("away_port", awayPort).put("away_https", awayHttps).put("away_auto", awayAuto).put("lan_ip", lanIp).put("lan_pin", lanPin).put("lh_pin", lhPin)

    companion object {
        const val DEFAULT_PORT = 8993
        private val HOST_RE = Regex("^[A-Za-z0-9]([A-Za-z0-9.-]{0,252})$|^[0-9A-Fa-f:.]{2,45}$")

        fun fromJson(o: JSONObject) = Node(
            o.optString("id").ifEmpty { UUID.randomUUID().toString() },
            o.optString("name"),
            o.optString("host"),
            o.optInt("port", DEFAULT_PORT),
            o.optBoolean("https"),
            o.optString("pin"),
            o.optString("away_host"),
            o.optInt("away_port", 443),
            o.optBoolean("away_https", true),
            o.optBoolean("away_auto", true),
            false,
            o.optString("lan_ip"),
            false,
            o.optString("lan_pin"),
            o.optString("lh_pin"),
        )

        fun validHost(h: String) = HOST_RE.matches(h)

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
            if (port == null && https != null) port = if (https) 443 else 80
            return Triple(host.trim('[', ']'), port, https)
        }
    }
}

data class AudioSettings(
    val mode: String,
    val bufferMs: Int,
    val earpiece: Boolean,
    val voiceMic: Boolean = true,
    val boostDb: Int = 0,
    val rxClean: Boolean = false,
    val txClean: Boolean = false,
) {
    val app: Boolean
        get() = mode == APP

    companion object {
        const val APP = "app"
        const val PAGE = "page"
        const val DEFAULT_BUFFER = 300
        const val MIN_BUFFER = 100
        const val MAX_BUFFER = 1000
        const val MAX_BOOST_DB = 12
    }
}

data class BluetoothSettings(val autoStart: Boolean = false, val autoStop: Boolean = false, val resume: Boolean = false, val headsetPtt: Boolean = false, val noPhoneMic: Boolean = false)

object NodeStore {
    private const val PREFS = "nodetalker"
    private const val KEY_NODES = "nodes"
    private const val KEY_KEEP_ON = "keep_screen_on"
    private const val KEY_MODE = "audio_mode"
    private const val KEY_BUFFER = "rx_buffer_ms"
    private const val KEY_EARPIECE = "earpiece"
    private const val KEY_VOICE_MIC = "voice_mic"
    private const val KEY_BOOST = "boost_db"
    private const val KEY_RX_CLEAN = "rx_clean"
    private const val KEY_TX_CLEAN = "tx_clean"
    private const val KEY_BT_START = "bt_auto_start"
    private const val KEY_BT_STOP = "bt_auto_stop"
    private const val KEY_BT_RESUME = "bt_resume"
    private const val KEY_BT_PTT = "bt_headset_ptt"
    private const val KEY_BT_NO_PHONE_MIC = "bt_no_phone_mic"
    private const val KEY_LAST_NODE = "last_node"
    private const val KEY_LIVE_TEXT = "live_text"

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
        if (node.viaAway) return
        val list = all(c).toMutableList()
        val i = list.indexOfFirst { it.id == node.id }
        if (i >= 0) list[i] = node else list.add(node)
        write(c, list)
    }

    fun delete(c: Context, id: String) = write(c, all(c).filter { it.id != id })

    fun keepScreenOn(c: Context) = prefs(c).getBoolean(KEY_KEEP_ON, false)

    fun audio(c: Context) = prefs(c).let {
        AudioSettings(
            it.getString(KEY_MODE, AudioSettings.APP) ?: AudioSettings.APP,
            it.getInt(KEY_BUFFER, AudioSettings.DEFAULT_BUFFER).coerceIn(AudioSettings.MIN_BUFFER, AudioSettings.MAX_BUFFER),
            it.getBoolean(KEY_EARPIECE, false),
            it.getBoolean(KEY_VOICE_MIC, true),
            it.getInt(KEY_BOOST, 0).coerceIn(0, AudioSettings.MAX_BOOST_DB),
            it.getBoolean(KEY_RX_CLEAN, false),
            it.getBoolean(KEY_TX_CLEAN, false),
        )
    }

    fun setAudio(c: Context, a: AudioSettings) = prefs(c).edit()
        .putString(KEY_MODE, a.mode).putInt(KEY_BUFFER, a.bufferMs).putBoolean(KEY_EARPIECE, a.earpiece)
        .putBoolean(KEY_VOICE_MIC, a.voiceMic).putInt(KEY_BOOST, a.boostDb)
        .putBoolean(KEY_RX_CLEAN, a.rxClean).putBoolean(KEY_TX_CLEAN, a.txClean).apply()

    fun bluetooth(c: Context) = prefs(c).let {
        BluetoothSettings(it.getBoolean(KEY_BT_START, false), it.getBoolean(KEY_BT_STOP, false), it.getBoolean(KEY_BT_RESUME, false), it.getBoolean(KEY_BT_PTT, false), it.getBoolean(KEY_BT_NO_PHONE_MIC, false))
    }

    fun setBluetooth(c: Context, b: BluetoothSettings) = prefs(c).edit()
        .putBoolean(KEY_BT_START, b.autoStart).putBoolean(KEY_BT_STOP, b.autoStop).putBoolean(KEY_BT_RESUME, b.resume).putBoolean(KEY_BT_PTT, b.headsetPtt).putBoolean(KEY_BT_NO_PHONE_MIC, b.noPhoneMic).apply()

    fun lastNode(c: Context): String? = prefs(c).getString(KEY_LAST_NODE, null)

    fun setLastNode(c: Context, id: String) = prefs(c).edit().putString(KEY_LAST_NODE, id).apply()

    fun setKeepScreenOn(c: Context, on: Boolean) = prefs(c).edit().putBoolean(KEY_KEEP_ON, on).apply()

    fun liveText(c: Context) = prefs(c).getBoolean(KEY_LIVE_TEXT, false)

    fun setLiveText(c: Context, on: Boolean) = prefs(c).edit().putBoolean(KEY_LIVE_TEXT, on).apply()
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
