package io.github.kd8pgk.nullbrowser

class Watchdog(private val now: () -> Long = { System.currentTimeMillis() }, private val onFlag: (String, String) -> Unit) {
    companion object {
        const val FAKE_FILE_WINDOW_MS = 120000L
        const val FAKE_FILE_COUNT = 2
        const val POPUP_CAP_WINDOW_MS = 30000L
        const val POPUP_CAP_COUNT = 3
        const val FANOUT_WINDOW_MS = 10000L
        const val FANOUT_HOSTS = 15
    }

    private val fakeFiles = HashMap<String, ArrayList<Long>>()
    private val popupCaps = HashMap<String, ArrayList<Long>>()
    private var fanoutSite = ""
    private var fanoutStart = 0L
    private var fanoutHosts = HashSet<String>()

    @Synchronized
    private fun bump(map: HashMap<String, ArrayList<Long>>, site: String, windowMs: Long, count: Int, reason: String) {
        if (site.isEmpty()) return
        val list = map.getOrPut(site) { ArrayList() }
        val t = now()
        list.add(t)
        while (list.isNotEmpty() && t - list[0] > windowMs) list.removeAt(0)
        if (list.size >= count) {
            list.clear()
            onFlag(site, reason)
        }
    }

    fun noteFakeFile(site: String) = bump(fakeFiles, site, FAKE_FILE_WINDOW_MS, FAKE_FILE_COUNT, "sent disguised files repeatedly")

    fun notePopupCapped(site: String) = bump(popupCaps, site, POPUP_CAP_WINDOW_MS, POPUP_CAP_COUNT, "kept opening pop-ups after being capped")

    @Synchronized
    fun noteSubresource(site: String, host: String) {
        if (site.isEmpty() || host.isEmpty()) return
        val t = now()
        if (site != fanoutSite || t - fanoutStart > FANOUT_WINDOW_MS) {
            fanoutSite = site
            fanoutStart = t
            fanoutHosts = HashSet()
        }
        fanoutHosts.add(host)
        if (fanoutHosts.size >= FANOUT_HOSTS) {
            fanoutHosts = HashSet()
            fanoutStart = t
            onFlag(site, "contacted many different hosts at once")
        }
    }

    @Synchronized
    fun reset() {
        fakeFiles.clear()
        popupCaps.clear()
        fanoutSite = ""
        fanoutHosts = HashSet()
    }
}
