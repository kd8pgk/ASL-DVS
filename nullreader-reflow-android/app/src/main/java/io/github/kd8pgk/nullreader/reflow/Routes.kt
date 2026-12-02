package io.github.kd8pgk.nullreader.reflow

object Routes {
    const val HOST = "reflow.invalid"
    const val DOC = "/doc.pdf"
    const val PAGE = "https://$HOST/engine.html"
    const val CSP = "default-src 'none'; script-src 'self' 'wasm-unsafe-eval'; worker-src 'self'; connect-src 'self'; img-src 'self' data: blob:"

    private val SAFE = Regex("^/[A-Za-z0-9._/-]{1,120}$")
    private val FIXED = mapOf(
        "/engine.html" to "engine/engine.html",
        "/engine.js" to "engine/engine.js",
        "/reflow.js" to "engine/reflow.js",
    )

    fun assetFor(path: String?): String? {
        if (path == null || !SAFE.matches(path) || path.contains("..") || path.contains("//")) return null
        FIXED[path]?.let { return it }
        return when {
            path.startsWith("/pdfjs/") -> "pdfjs/" + path.substring(7)
            path.startsWith("/cmaps/") -> "pdfjs/cmaps/" + path.substring(7)
            path.startsWith("/standard_fonts/") -> "pdfjs/standard_fonts/" + path.substring(16)
            path.startsWith("/wasm/") -> "pdfjs/wasm/" + path.substring(6)
            else -> null
        }
    }

    fun mimeFor(name: String): String = when (name.substringAfterLast('.', "").lowercase()) {
        "html" -> "text/html"
        "js", "mjs" -> "text/javascript"
        "wasm" -> "application/wasm"
        else -> "application/octet-stream"
    }
}
