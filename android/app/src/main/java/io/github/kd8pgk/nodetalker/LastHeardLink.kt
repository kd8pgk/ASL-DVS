package io.github.kd8pgk.nodetalker

data class LhTarget(val https: Boolean, val host: String, val port: Int) {
    val origin: String
        get() = (if (https) "https" else "http") + "://" + (if (host.contains(':')) "[$host]" else host) + ":" + port

    fun matches(scheme: String?, uriHost: String?, uriPort: Int): Boolean {
        val s = scheme?.lowercase() ?: return false
        if (s != (if (https) "https" else "http")) return false
        val p = if (uriPort != -1) uriPort else if (s == "https") 443 else 80
        return uriHost.orEmpty().trim('[', ']').equals(host, ignoreCase = true) && p == port
    }
}

object LastHeardLink {
    enum class Trust { PROCEED, ASK, REFUSE }

    fun usable(node: Node): Boolean = !node.viaAway && node.host.isNotEmpty()

    fun target(node: Node, port: Int, https: Boolean): LhTarget? {
        if (!usable(node) || port !in 1..65535 || port == node.port) return null
        return LhTarget(https, node.host, port)
    }

    fun pins(current: Node, stored: Node?): List<String> =
        listOfNotNull(stored?.lhPin, current.pin, stored?.pin, stored?.lanPin, current.lanPin).filter { it.isNotEmpty() }.distinct()

    fun trust(current: Node, stored: Node?, fp: String): Trust {
        if (fp.isEmpty()) return Trust.REFUSE
        if (fp in pins(current, stored)) return Trust.PROCEED
        return if (current.viaLan || current.viaAway) Trust.REFUSE else Trust.ASK
    }

    const val SWIPE_BACK = """(function(){if(window.__ntlh)return;window.__ntlh=1;var x0=0,y0=0,t0=0,ok=false;
document.addEventListener('touchstart',function(e){if(e.touches.length!==1){ok=false;return;}var t=e.touches[0],el=e.target;x0=t.clientX;y0=t.clientY;t0=Date.now();
ok=!(el&&el.closest&&el.closest('input,select,textarea,#menu,.webbox'));var c=document.getElementById('cols');
if(ok&&c&&c.contains(el))ok=c.scrollLeft+c.clientWidth>=c.scrollWidth-2;},{passive:true});
document.addEventListener('touchcancel',function(){ok=false;},{passive:true});
document.addEventListener('touchend',function(e){if(!ok)return;ok=false;var t=e.changedTouches[0],dx=t.clientX-x0,dy=t.clientY-y0;
if(dx<-60&&Math.abs(dx)>2*Math.abs(dy)&&Date.now()-t0<800&&window.NtPane)NtPane.back();},{passive:true});})();"""
}
