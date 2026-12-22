package io.github.kd8pgk.nodetalker

object HeadsetKey {
    const val PRESS = 1
    const val RELEASE = 2
    const val DEFAULT_GUARD_SEC = 60.0

    fun parse(cmd: String?, args: List<String>): Int {
        if (cmd != "+ANDROID" || args.size != 3 || args[0] != "BP" || args[1] != "PTT") return 0
        return when (args[2]) {
            "P" -> PRESS
            "R" -> RELEASE
            else -> 0
        }
    }

    fun guard(lastSec: Double) = if (lastSec > 0) lastSec else DEFAULT_GUARD_SEC
}
