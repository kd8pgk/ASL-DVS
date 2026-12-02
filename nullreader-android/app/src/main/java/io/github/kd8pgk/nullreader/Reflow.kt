package io.github.kd8pgk.nullreader

import android.content.Context
import android.net.Uri
import java.io.BufferedReader

object Reflow {
    const val PACKAGE = Signer.REFLOW
    const val ACTIVITY = "$PACKAGE.ReflowActivity"
    const val RESULT = "content://$PACKAGE.result/out"
    const val EXTRA_ERROR = "error"
    const val EXTRA_TITLE = "title"
    const val MAX_BLOCKS = 500000
    const val MAX_TEXT = 20000
    const val RELEASES = "https://github.com/kd8pgk/ASL-DVS/releases"

    fun installed(c: Context): Boolean = Signer.isOurs(c, PACKAGE, Signer.REFLOW_CERT)

    fun isResult(uri: Uri?): Boolean = uri != null && uri.toString() == RESULT

    fun parse(line: String): Block? {
        val m = MiniJson.map(MiniJson.parse(line)) ?: return null
        val t = MiniJson.text(m["t"], 4)
        if (t != "h" && t != "p") return null
        val text = MiniJson.text(m["text"], MAX_TEXT).trim()
        if (text.isEmpty()) return null
        if (m["at"] == null) return null
        val at = MiniJson.number(m["at"])
        if (at < 0 || at > 2.0e9 || at != Math.floor(at)) return null
        val level = MiniJson.number(m["level"]).toInt().coerceIn(0, 4)
        return Block(t, at.toInt(), text = text, level = if (t == "h") (if (level == 0) 2 else level) else 0)
    }

    fun parseAll(reader: BufferedReader): List<Block> {
        val out = ArrayList<Block>()
        var last = 0
        while (out.size < MAX_BLOCKS) {
            val line = reader.readLine() ?: break
            val b = parse(line) ?: continue
            if (b.at < last) continue
            last = b.at
            out.add(b)
        }
        return out
    }

    fun message(code: String?): String? = when (code) {
        null, "" -> null
        "empty" -> "this PDF has no text to reflow (it may be scanned pictures)"
        "password" -> "this PDF has a password, so it is not opened"
        "toolong" -> "this PDF has too many pages to reflow"
        "webview" -> "Reflow needs a newer Android System WebView; update it and try again"
        else -> "Reflow could not read this PDF"
    }
}
