package io.github.kd8pgk.nulldownloader

class Gate(private val clock: () -> Long = { System.currentTimeMillis() }, private val limitMs: Long = 60000L) {
    private var since = 0L

    fun arm() {
        since = clock()
    }

    fun disarm() {
        since = 0L
    }

    fun armed(): Boolean {
        if (since == 0L) return false
        if (clock() - since > limitMs) {
            since = 0L
            return false
        }
        return true
    }

    fun toggle(): Boolean {
        if (armed()) {
            disarm()
            return false
        }
        arm()
        return true
    }

    fun use(): Boolean {
        val on = armed()
        since = 0L
        return on
    }
}
