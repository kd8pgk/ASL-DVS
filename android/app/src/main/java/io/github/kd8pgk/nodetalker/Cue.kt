package io.github.kd8pgk.nodetalker

import kotlin.math.PI
import kotlin.math.min
import kotlin.math.roundToInt
import kotlin.math.sin

enum class Cue(private vararg val parts: Pair<Int, Int>) {
    READY(1200 to 90),
    REFUSED(300 to 150, 0 to 60, 300 to 150),
    WARNING(1000 to 75, 0 to 125, 1000 to 75),
    ENDED(900 to 120, 600 to 120, 400 to 200),
    ;

    fun samples(leadMs: Int): ShortArray {
        val all = listOf(0 to leadMs) + parts + listOf(0 to TAIL_MS)
        val out = ShortArray(all.sumOf { it.second * RATE / 1000 })
        var at = 0
        for ((hz, ms) in all) {
            val n = ms * RATE / 1000
            if (hz > 0) {
                for (i in 0 until n) {
                    val fade = min(1.0, min(i, n - 1 - i) / (RATE * FADE_SEC))
                    out[at + i] = (sin(2 * PI * hz * i / RATE) * fade * LOUD * 32767).roundToInt().toShort()
                }
            }
            at += n
        }
        return out
    }

    companion object {
        const val RATE = 16000
        const val WARN_BEFORE_MS = 10_000L
        private const val TAIL_MS = 60
        private const val FADE_SEC = 0.005
        private const val LOUD = 0.22

        fun warnAfter(guardMs: Long, totSec: Double): Long {
            val tot = (totSec * 1000).toLong()
            val end = if (tot > 0) min(guardMs, tot) else guardMs
            return if (end > 2 * WARN_BEFORE_MS) end - WARN_BEFORE_MS else -1
        }
    }
}
