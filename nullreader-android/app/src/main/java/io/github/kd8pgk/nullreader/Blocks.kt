package io.github.kd8pgk.nullreader

data class Run(val text: String, val b: Boolean = false, val i: Boolean = false, val code: Boolean = false, val link: String = "")

class VLine(val text: String, var at: Int)

class Block(
    val t: String,
    var at: Int = 0,
    val text: String = "",
    var runs: List<Run>? = null,
    val lines: List<VLine> = emptyList(),
    val level: Int = 0,
    val depth: Int = 0,
    val mark: String = "",
    var cells: List<List<Run>> = emptyList(),
)

class Formatted(val blocks: List<Block>, val width: Int)

object Blocks {
    fun plain(b: Block): String = when (b.t) {
        "pre" -> b.text
        "v" -> b.lines.joinToString("\n") { it.text }
        "hr" -> "* * *"
        "row" -> b.cells.joinToString(" | ") { c -> c.joinToString("") { it.text } }
        else -> if (b.runs != null) b.runs!!.joinToString("") { it.text } else b.text
    }
}
