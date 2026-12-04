package io.github.kd8pgk.nulldownloader

object Offenders {
    const val WINDOW_MS = 120000L
    const val COUNT = 2

    private val seen = HashMap<String, ArrayList<Long>>()
    private val flagged = LinkedHashSet<String>()
    private var announce = ""

    fun disguised(verdict: String, reason: String): Boolean =
        verdict == Quarantine.HELD && (reason.startsWith("it is named as") || reason.startsWith("it is named like"))

    @Synchronized
    fun note(host: String, now: Long = System.currentTimeMillis()): Boolean {
        if (host.isEmpty()) return false
        val list = seen.getOrPut(host) { ArrayList() }
        list.add(now)
        while (list.isNotEmpty() && now - list[0] > WINDOW_MS) list.removeAt(0)
        if (list.size < COUNT) return false
        list.clear()
        flagged.add(host)
        announce = "$host sent disguised files repeatedly. Null Browser will clear that site when it is next opened."
        return true
    }

    @Synchronized
    fun take(): List<String> {
        val out = flagged.toList()
        flagged.clear()
        return out
    }

    @Synchronized
    fun announcement(): String {
        val out = announce
        announce = ""
        return out
    }

    @Synchronized
    fun reset() {
        seen.clear()
        flagged.clear()
        announce = ""
    }
}
