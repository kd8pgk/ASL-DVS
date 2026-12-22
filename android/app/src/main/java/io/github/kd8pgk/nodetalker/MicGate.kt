package io.github.kd8pgk.nodetalker

class MicGate(private val waitMs: Long) {
    private var start = -1L
    private var had = false
    private var lost = false

    fun pass(headset: Boolean, nowMs: Long): Boolean {
        if (start < 0) start = nowMs
        if (lost) return false
        if (headset) {
            had = true
            return true
        }
        if (had || nowMs - start >= waitMs) lost = true
        return false
    }

    fun gaveUp() = lost
}
