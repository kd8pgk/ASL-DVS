package io.github.kd8pgk.nulldownloader

import java.net.URI
import java.net.URLDecoder

data class WebLink(val url: String, val host: String, val secure: Boolean)

class NotAllowed(val name: String, val message: String)

object Links {
    const val MAX_URL = 4096
    const val MAX_SHARED = 50
    val SCHEMES = listOf("nulldl", "dsdl")

    private val NOT_ALLOWED = listOf(
        Triple(listOf("youtube.com", "youtu.be", "youtube-nocookie.com"), "YouTube", "If it is your own video, use the Download button in YouTube Studio, or Google Takeout."),
        Triple(listOf("netflix.com"), "Netflix", ""),
        Triple(listOf("spotify.com", "scdn.co"), "Spotify", ""),
        Triple(listOf("disneyplus.com"), "Disney+", ""),
        Triple(listOf("primevideo.com"), "Prime Video", ""),
        Triple(listOf("hulu.com"), "Hulu", ""),
        Triple(listOf("max.com", "hbomax.com"), "Max", ""),
        Triple(listOf("tiktok.com"), "TikTok", ""),
        Triple(listOf("twitch.tv"), "Twitch", ""),
    )

    fun normalize(text: String?): Pair<WebLink?, String> {
        var t = (text ?: "").trim().removePrefix("<").removeSuffix(">")
        if (t.isEmpty()) return null to "empty"
        if (t.length > MAX_URL) return null to "the link is too long"
        if (!Regex("^[a-zA-Z][a-zA-Z0-9+.-]*:").containsMatchIn(t)) t = "https://$t"
        val hash = t.indexOf('#')
        if (hash >= 0) t = t.substring(0, hash)
        t = t.replace(" ", "%20")
        val u = try {
            URI(t)
        } catch (e: Exception) {
            return null to "not a web link"
        }
        val scheme = (u.scheme ?: "").lowercase()
        if (scheme != "http" && scheme != "https") return null to "$scheme links are not downloaded"
        if (u.rawUserInfo != null) return null to "links with a user name or password are not used"
        val host = u.host?.lowercase()
        if (host.isNullOrEmpty()) return null to "not a web link"
        val out = if (u.rawPath.isNullOrEmpty()) "$scheme://${u.rawAuthority}/${if (u.rawQuery != null) "?${u.rawQuery}" else ""}" else "$scheme:${t.substring(t.indexOf(':') + 1)}"
        val shown = if (u.port >= 0) "$host:${u.port}" else host
        return WebLink(out, shown, scheme == "https") to ""
    }

    fun split(text: String?): List<String> = (text ?: "").split(Regex("\\s+")).map { it.trim() }.filter { it.isNotEmpty() }

    fun shared(text: String?): List<String> {
        val out = mutableListOf<String>()
        for (m in Regex("""(?i)\b(?:nulldl:|dsdl:)?(?://)?https?://[^\s<>"']+""").findAll(text ?: "")) {
            val l = fromArg(m.value.trimEnd('.', ',', ')', ']', '!', '?', ';', ':'))
            if (l.isNotEmpty() && l !in out) out += l
            if (out.size >= MAX_SHARED) break
        }
        return out
    }

    fun fromArg(arg: String?): String {
        var t = (arg ?: "").trim()
        if (t.isEmpty() || t.startsWith("-") || t.length > MAX_URL + 100) return ""
        val scheme = SCHEMES.firstOrNull { t.lowercase().startsWith("$it:") }
        if (scheme != null) {
            t = t.substring(scheme.length + 1)
            if (Regex("^//https?(:|%3a)", RegexOption.IGNORE_CASE).containsMatchIn(t)) t = t.substring(2)
            if (Regex("^https?%3a", RegexOption.IGNORE_CASE).containsMatchIn(t)) {
                t = try {
                    URLDecoder.decode(t, "UTF-8")
                } catch (e: Exception) {
                    return ""
                }
            }
        }
        return if (Regex("^https?://", RegexOption.IGNORE_CASE).containsMatchIn(t)) t else ""
    }

    fun notAllowed(url: String): NotAllowed? {
        val h = try {
            URI(url).host?.lowercase() ?: return null
        } catch (e: Exception) {
            return null
        }
        for ((hosts, name, hint) in NOT_ALLOWED) {
            if (hosts.any { h == it || h.endsWith(".$it") }) {
                return NotAllowed(name, "$name does not allow downloads outside its own apps, so Null Downloader leaves it alone.${if (hint.isNotEmpty()) " $hint" else ""}")
            }
        }
        return null
    }
}

object Names {
    private val HIDDEN = Regex("[\\u00ad\\u061c\\u180e\\u200b-\\u200f\\u202a-\\u202e\\u2060-\\u2069\\ufeff]")

    fun safe(name: String?): String {
        var base = (name ?: "").replace('\\', '/').substringAfterLast('/')
        base = base.replace(HIDDEN, "").replace(Regex("[\\\\/:*?\"<>|\\x00-\\x1f\\x7f]"), "_").replace(Regex("^[.\\s]+"), "").trim()
        if (base.isEmpty()) base = "download"
        if (base.length > 140) {
            val dot = base.lastIndexOf('.')
            val ext = if (dot > 0 && base.length - dot <= 16) base.substring(dot) else ""
            base = base.substring(0, 140 - ext.length) + ext
        }
        return base
    }

    fun fromUrl(url: String): String {
        return try {
            val u = URI(url)
            val last = (u.rawPath ?: "").split('/').lastOrNull { it.isNotEmpty() } ?: ""
            val decoded = try {
                URLDecoder.decode(last.replace("+", "%2B"), "UTF-8")
            } catch (e: Exception) {
                last
            }
            decoded.ifEmpty { u.host ?: "" }
        } catch (e: Exception) {
            ""
        }
    }

    fun fromDisposition(value: String?): String {
        val v = value ?: return ""
        Regex("filename\\*\\s*=\\s*([^']*)'[^']*'([^;]+)", RegexOption.IGNORE_CASE).find(v)?.let {
            try {
                return URLDecoder.decode(it.groupValues[2].trim().trim('"').replace("+", "%2B"), "UTF-8")
            } catch (e: Exception) {
            }
        }
        Regex("filename\\s*=\\s*(?:\"((?:[^\"\\\\]|\\\\.)*)\"|([^;]+))", RegexOption.IGNORE_CASE).find(v)?.let {
            val q = it.groups[1]?.value
            return (q?.replace(Regex("\\\\(.)"), "$1") ?: it.groupValues[2]).trim()
        }
        return ""
    }

    fun unique(name: String, exists: (String) -> Boolean): String? {
        if (!exists(name)) return name
        val dot = name.lastIndexOf('.')
        val stem = if (dot > 0) name.substring(0, dot) else name
        val ext = if (dot > 0) name.substring(dot) else ""
        for (i in 2 until 1000) {
            val next = "$stem-$i$ext"
            if (!exists(next)) return next
        }
        return null
    }
}
