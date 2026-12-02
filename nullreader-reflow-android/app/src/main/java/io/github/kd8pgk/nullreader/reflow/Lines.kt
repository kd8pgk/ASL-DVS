package io.github.kd8pgk.nullreader.reflow

object Lines {
    const val MAX_LINE = 64 * 1024
    const val MAX_LINES = 500000
    const val MAX_BYTES = 128L * 1024 * 1024

    fun accept(line: String?): Boolean {
        if (line == null || line.length < 2 || line.length > MAX_LINE) return false
        if (line[0] != '{' || line[line.length - 1] != '}') return false
        for (c in line) if (c == '\n' || c == '\r' || c == ' ' || c == ' ') return false
        return true
    }

    fun code(value: String?): String = when (value) {
        "password", "empty", "unreadable", "toolong" -> value
        else -> "unreadable"
    }
}
