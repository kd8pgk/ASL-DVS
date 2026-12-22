package io.github.kd8pgk.nodetalker

import kotlin.math.abs

class RxGap {
    @Volatile private var lastRx = NEVER
    @Volatile private var lastOwn = NEVER

    fun heard(frame: ShortArray, nowMs: Long) {
        if (nowMs - lastOwn < OWN_TX_IGNORE_MS) return
        if (frame.any { abs(it.toInt()) > ACTIVE_PEAK }) lastRx = nowMs
    }

    fun unkeyed(nowMs: Long) {
        lastOwn = nowMs
    }

    fun left(nowMs: Long): Long = (GAP_MS - (nowMs - lastRx)).coerceAtLeast(0)

    private companion object {
        const val NEVER = -1_000_000L
        const val GAP_MS = 4000L
        const val OWN_TX_IGNORE_MS = 2500L
        const val ACTIVE_PEAK = 103
    }
}
