package io.github.kd8pgk.nullbrowser

import android.webkit.CookieManager
import android.webkit.WebStorage
import android.webkit.WebView

class SiteKeeper(private val web: WebView) {
    private val allowedSites = HashSet<String>()

    fun isAllowed(site: String): Boolean = allowedSites.contains(site)

    fun toggle(site: String): Boolean {
        if (site.isEmpty()) return false
        if (!allowedSites.add(site)) allowedSites.remove(site)
        applyThirdParty(site)
        return allowedSites.contains(site)
    }

    fun clearAllowed() {
        allowedSites.clear()
        web.post { CookieManager.getInstance().setAcceptThirdPartyCookies(web, false) }
    }

    fun applyThirdParty(site: String) {
        CookieManager.getInstance().setAcceptThirdPartyCookies(web, site.isNotEmpty() && allowedSites.contains(site))
    }

    @Suppress("DEPRECATION")
    fun clearSite(host: String) {
        val site = Sites.siteOfHost(host)
        if (site.isEmpty() || allowedSites.contains(site)) return
        val cm = CookieManager.getInstance()
        for (h in BlockRules.labels(host.lowercase())) {
            if (!h.contains('.') || Sites.siteOfHost(h) != site) continue
            for (scheme in listOf("https", "http")) {
                val url = "$scheme://$h/"
                val names = (cm.getCookie(url) ?: "").split(';').map { it.trim().substringBefore('=') }.filter { it.isNotEmpty() }.toSet()
                for (n in names) {
                    cm.setCookie(url, "$n=; Max-Age=0; Path=/")
                    cm.setCookie(url, "$n=; Max-Age=0; Path=/; Domain=$h")
                    cm.setCookie(url, "$n=; Max-Age=0; Path=/; Domain=.$h")
                }
            }
        }
        cm.flush()
        val storage = WebStorage.getInstance()
        storage.getOrigins { origins ->
            for (key in (origins as? Map<*, *>)?.keys ?: emptySet<Any?>()) {
                val origin = key as? String ?: continue
                if (Sites.siteOfHost(Sites.hostOfUrl(origin)) == site) storage.deleteOrigin(origin)
            }
        }
    }
}
