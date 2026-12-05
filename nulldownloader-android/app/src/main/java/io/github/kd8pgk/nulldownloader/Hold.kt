package io.github.kd8pgk.nulldownloader

import android.content.Context
import android.net.wifi.WifiManager
import android.os.Build
import android.os.PowerManager

object Hold {
    const val LEASE_MS = 120_000L
    private var power: PowerManager.WakeLock? = null
    private var wifi: WifiManager.WifiLock? = null

    @Synchronized
    fun renew(c: Context) {
        try {
            val p = power ?: (c.getSystemService(Context.POWER_SERVICE) as PowerManager).newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "nulldownloader:fetch").apply { setReferenceCounted(false) }.also { power = it }
            p.acquire(LEASE_MS)
        } catch (e: Exception) {
        }
        try {
            val w = wifi ?: (c.applicationContext.getSystemService(Context.WIFI_SERVICE) as WifiManager).createWifiLock(wifiMode(), "nulldownloader:fetch").apply { setReferenceCounted(false) }.also { wifi = it }
            if (!w.isHeld) w.acquire()
        } catch (e: Exception) {
        }
    }

    @Suppress("DEPRECATION")
    private fun wifiMode(): Int = if (Build.VERSION.SDK_INT >= 29) WifiManager.WIFI_MODE_FULL_LOW_LATENCY else WifiManager.WIFI_MODE_FULL_HIGH_PERF

    @Synchronized
    fun release() {
        try {
            power?.let { if (it.isHeld) it.release() }
        } catch (e: Exception) {
        }
        try {
            wifi?.let { if (it.isHeld) it.release() }
        } catch (e: Exception) {
        }
    }
}
