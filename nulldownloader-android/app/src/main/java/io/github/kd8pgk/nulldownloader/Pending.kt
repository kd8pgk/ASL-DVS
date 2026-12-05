package io.github.kd8pgk.nulldownloader

object Pending {
    const val FILE = "pending.txt"
    const val MAX = 50
    const val MAX_LINE = 4096

    fun encode(urls: List<String>): String = urls.take(MAX).joinToString("\n")

    fun decode(text: String?): List<String> {
        if (text == null || text.length > MAX * (MAX_LINE + 1)) return emptyList()
        return text.lineSequence().map { it.trim() }.filter { it.isNotEmpty() && it.length <= MAX_LINE && it.none { c -> c < ' ' } }.distinct().take(MAX).toList()
    }
}
