package io.github.kd8pgk.nullbrowser

import android.app.Activity
import android.content.ActivityNotFoundException
import android.content.Context
import android.content.Intent
import android.content.pm.PackageManager
import java.net.URI

object HandOff {
    const val PACKAGE = "io.github.kd8pgk.nulldownloader"
    const val MAX_LINKS = 50
    const val MAX_URL = 4096
    const val MAX_SIGNIN = 8192
    const val HAND_OFF = "io.github.kd8pgk.nulldownloader.HandOffActivity"
    const val EXTRA_SIGNIN = "io.github.kd8pgk.nulldownloader.extra.SIGNIN"
    const val EXTRA_QUIET = "io.github.kd8pgk.nulldownloader.extra.QUIET"
    const val REQ_HAND_OFF = 7301
    const val SENT = "Sent to Null Downloader"

    @Suppress("DEPRECATION")
    fun installed(c: Context): Boolean = try {
        c.packageManager.getPackageInfo(PACKAGE, 0)
        true
    } catch (e: PackageManager.NameNotFoundException) {
        false
    }

    fun linksFor(urls: List<String?>): List<String> {
        val out = LinkedHashSet<String>()
        for (raw in urls) {
            val t = (raw ?: "").trim()
            if (t.isEmpty() || t.length > MAX_URL) continue
            val u = try {
                URI(t)
            } catch (e: Exception) {
                continue
            }
            val scheme = (u.scheme ?: "").lowercase()
            if (scheme != "http" && scheme != "https") continue
            if (u.rawUserInfo != null || u.host.isNullOrEmpty()) continue
            val hash = t.indexOf('#')
            out += if (hash >= 0) t.substring(0, hash) else t
            if (out.size >= MAX_LINKS) break
        }
        return out.toList()
    }

    fun cleanSignIn(cookie: String?): String? {
        val v = (cookie ?: "").trim()
        if (v.isEmpty() || v.length > MAX_SIGNIN) return null
        if (v.any { it < ' ' || it == '\u007f' }) return null
        return v
    }

    fun hostOf(url: String): String = try {
        URI(url).host ?: ""
    } catch (e: Exception) {
        ""
    }

    fun sendWithSignIn(a: Activity, url: String, cookie: String?): String {
        val link = linksFor(listOf(url)).firstOrNull() ?: return "There is no web link to send."
        val host = hostOf(link)
        val value = cleanSignIn(cookie) ?: return "There is no sign-in for $host in this run (or it is too long to send)."
        if (!installed(a)) return "Null Downloader Mobile is not installed."
        if (!Signer.isOurs(a, PACKAGE, Signer.NULL_DOWNLOADER_CERT)) return "The installed Null Downloader is not signed with the expected key, so no sign-in was sent."
        val i = Intent(Intent.ACTION_SEND)
            .setClassName(PACKAGE, HAND_OFF)
            .setType("text/plain")
            .putExtra(Intent.EXTRA_TEXT, link)
            .putExtra(EXTRA_SIGNIN, value)
        return try {
            a.startActivityForResult(i, REQ_HAND_OFF)
            "Sent the link with your $host sign-in to Null Downloader. It keeps the sign-in in memory only and sends it only to $host."
        } catch (e: ActivityNotFoundException) {
            "This Null Downloader is too old to take a sign-in (0.4.0 or later is needed)."
        }
    }

    fun send(a: Activity, urls: List<String?>): String {
        val links = linksFor(urls)
        if (links.isEmpty()) return "There is no web link to send."
        if (!installed(a)) return "Null Downloader Mobile is not installed."
        if (Signer.isOurs(a, PACKAGE, Signer.NULL_DOWNLOADER_CERT)) {
            val q = Intent(Intent.ACTION_SEND)
                .setClassName(PACKAGE, HAND_OFF)
                .setType("text/plain")
                .putExtra(Intent.EXTRA_TEXT, links.joinToString("\n"))
                .putExtra(EXTRA_QUIET, true)
            try {
                a.startActivityForResult(q, REQ_HAND_OFF)
                return SENT
            } catch (e: ActivityNotFoundException) {
            }
        }
        val i = Intent(Intent.ACTION_SEND)
            .setType("text/plain")
            .setPackage(PACKAGE)
            .putExtra(Intent.EXTRA_TEXT, links.joinToString("\n"))
        return try {
            a.startActivity(i)
            "Sent ${links.size} link${if (links.size == 1) "" else "s"} to Null Downloader, which opens and asks before it downloads anything. No sign-in or cookie goes with ${if (links.size == 1) "it" else "them"}."
        } catch (e: ActivityNotFoundException) {
            "Null Downloader Mobile did not take the link."
        }
    }
}
