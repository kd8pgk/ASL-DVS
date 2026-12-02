package io.github.kd8pgk.nullreader

import java.io.ByteArrayOutputStream
import java.nio.charset.Charset

object Rtf {
    private val SKIP_DEST = setOf("fonttbl", "colortbl", "stylesheet", "info", "pict", "header", "footer", "headerl", "headerr", "headerf", "footerl", "footerr", "footerf", "footnote", "listtable", "listoverridetable", "revtbl", "rsidtbl", "generator", "xmlnstbl", "themedata", "colorschememapping", "latentstyles", "datastore", "object", "fldinst", "bkmkstart", "bkmkend", "nonshppict", "shp", "mmathpr", "pgdsctbl", "filetbl", "listtext", "pntext", "pntxta", "pntxtb")
    private val SYMBOLS = mapOf(
        "emdash" to "—", "endash" to "–", "lquote" to "‘", "rquote" to "’", "ldblquote" to "“", "rdblquote" to "”",
        "bullet" to "•", "emspace" to " ", "enspace" to " ", "qmspace" to " ", "tab" to "\t", "line" to "\n",
        "~" to " ", "_" to "‑", "-" to "­",
    )
    private val WORD = Regex("\\\\([a-zA-Z]{1,32})(-?\\d{1,10})? ?")

    private fun decoderFor(cp: Int?): Charset {
        if (cp == 65001) return Charsets.UTF_8
        return try {
            Charset.forName("windows-$cp")
        } catch (_: Exception) {
            Charset.forName("windows-1252")
        }
    }

    private data class State(val b: Boolean = false, val i: Boolean = false, val skip: Boolean = false, val uc: Int = 1)

    private class Para(var level: Int = 0, var list: Boolean = false)

    fun readRtf(buf: ByteArray): Doc {
        val src = String(buf, Charsets.ISO_8859_1)
        if (!src.startsWith("{\\rtf")) throw BookError("this is not an RTF file")
        val raw = ArrayList<Block>()
        var runs = ArrayList<Run>()
        var para = Para()
        var state = State()
        val stack = ArrayList<Pair<State, Boolean>>()
        var decoder = decoderFor(1252)
        var bytes = ByteArrayOutputStream()
        var pendingSkip = 0
        val title = StringBuilder()
        var inTitle = false

        fun emit(text: String?) {
            if (text.isNullOrEmpty()) return
            if (inTitle) {
                title.append(text)
                return
            }
            if (state.skip) return
            runs.add(Run(text, state.b, state.i))
        }

        fun flushBytes() {
            if (bytes.size() == 0) return
            val data = bytes.toByteArray()
            bytes = ByteArrayOutputStream()
            emit(String(data, decoder))
        }

        fun endPara() {
            flushBytes()
            when {
                para.level != 0 -> raw.add(Block("h", runs = runs, level = minOf(4, para.level)))
                para.list -> raw.add(Block("li", depth = 0, mark = "•", runs = runs))
                else -> raw.add(Block("p", runs = runs))
            }
            runs = ArrayList()
        }

        var i = 0
        while (i < src.length) {
            val c = src[i]
            if (c == '{') {
                flushBytes()
                if (stack.size > 400) throw BookError("the RTF file nests too deeply")
                stack.add(state to inTitle)
                i++
                if (src.startsWith("\\*", i)) {
                    state = state.copy(skip = true)
                    i += 2
                }
                continue
            }
            if (c == '}') {
                flushBytes()
                if (stack.isNotEmpty()) {
                    val prev = stack.removeAt(stack.size - 1)
                    state = prev.first
                    inTitle = prev.second
                }
                i++
                continue
            }
            if (c == '\\') {
                val next = if (i + 1 < src.length) src[i + 1] else '\u0000'
                if (next == '\\' || next == '{' || next == '}') {
                    if (pendingSkip > 0) pendingSkip-- else bytes.write(next.code)
                    i += 2
                    continue
                }
                if (next == '\'') {
                    val hex = src.substring(minOf(src.length, i + 2), minOf(src.length, i + 4)).toIntOrNull(16)
                    if (pendingSkip > 0) pendingSkip-- else if (hex != null) bytes.write(hex)
                    i += 4
                    continue
                }
                if (next == '~' || next == '_' || next == '-') {
                    flushBytes()
                    if (next != '-') emit(SYMBOLS[next.toString()])
                    i += 2
                    continue
                }
                val m = WORD.matchAt(src, i)
                if (m == null) {
                    i += 2
                    continue
                }
                i += m.value.length
                val word = m.groupValues[1]
                val arg = if (m.groups[2] == null) null else m.groupValues[2].toIntOrNull()
                if (word in SKIP_DEST) {
                    state = state.copy(skip = true)
                    continue
                }
                var keepSkip = false
                when (word) {
                    "ansicpg" -> decoder = decoderFor(arg)
                    "title" -> inTitle = true
                    "par", "sect", "page" -> {
                        endPara()
                        if (word == "page") raw.add(Block("hr"))
                    }
                    "pard" -> {
                        flushBytes()
                        para = Para()
                    }
                    "outlinelevel" -> para.level = if (arg != null) arg + 1 else 1
                    "pnlvlblt", "ls" -> para.list = true
                    "plain" -> {
                        flushBytes()
                        state = state.copy(b = false, i = false)
                    }
                    "b" -> {
                        flushBytes()
                        state = state.copy(b = arg != 0)
                    }
                    "i" -> {
                        flushBytes()
                        state = state.copy(i = arg != 0)
                    }
                    "uc" -> state = state.copy(uc = maxOf(0, minOf(10, arg ?: 0)))
                    "u" -> {
                        flushBytes()
                        var code = arg ?: 0
                        if (code < 0) code += 65536
                        emit(code.toChar().toString())
                        pendingSkip = state.uc
                        keepSkip = true
                    }
                    "cell" -> {
                        flushBytes()
                        emit(" | ")
                    }
                    "row" -> endPara()
                    else -> {
                        val sym = SYMBOLS[word]
                        if (sym != null) {
                            flushBytes()
                            emit(sym)
                        }
                    }
                }
                if (!keepSkip) pendingSkip = 0
                continue
            }
            if (c == '\r' || c == '\n') {
                i++
                continue
            }
            if (pendingSkip > 0) {
                pendingSkip--
                i++
                continue
            }
            bytes.write(c.code)
            i++
        }
        flushBytes()
        if (runs.isNotEmpty()) endPara()
        return Blocks.finish(raw, title.toString().trim())
    }
}
