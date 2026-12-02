package io.github.kd8pgk.nulldownloader

import android.content.Context
import android.net.ConnectivityManager
import android.net.Network
import android.net.NetworkCapabilities

object NetWatch {
    const val NO_NETWORK = "waiting for a network"
    const val NO_WIFI = "waiting for Wi-Fi (Wi-Fi only is on)"
    @Volatile private var online = true
    @Volatile private var unmetered = true

    fun start(c: Context) {
        val cm = c.getSystemService(ConnectivityManager::class.java) ?: return
        try {
            val caps = cm.getNetworkCapabilities(cm.activeNetwork)
            read(caps)
        } catch (e: Exception) {
        }
        apply()
        try {
            cm.registerDefaultNetworkCallback(object : ConnectivityManager.NetworkCallback() {
                override fun onCapabilitiesChanged(network: Network, caps: NetworkCapabilities) {
                    read(caps)
                    apply()
                }

                override fun onLost(network: Network) {
                    online = false
                    apply()
                }
            })
        } catch (e: Exception) {
        }
    }

    private fun read(caps: NetworkCapabilities?) {
        online = caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_INTERNET)
        unmetered = caps != null && caps.hasCapability(NetworkCapabilities.NET_CAPABILITY_NOT_METERED)
    }

    fun reason(online: Boolean, unmetered: Boolean, wifiOnly: Boolean): String = when {
        !online -> NO_NETWORK
        wifiOnly && !unmetered -> NO_WIFI
        else -> ""
    }

    fun apply() {
        Engine.queue.setHold(reason(online, unmetered, Engine.wifiOnly))
    }
}
