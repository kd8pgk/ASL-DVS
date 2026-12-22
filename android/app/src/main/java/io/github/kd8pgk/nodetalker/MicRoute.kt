package io.github.kd8pgk.nodetalker

import android.content.Context
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build

class MicRoute(private val c: Context) {
    private var routed = false
    private var oldMode = AudioManager.MODE_NORMAL

    fun headsetMic(): AudioDeviceInfo? =
        c.getSystemService(AudioManager::class.java).getDevices(AudioManager.GET_DEVICES_INPUTS).firstOrNull { isHeadsetMic(it.type) }

    @Synchronized
    @Suppress("DEPRECATION")
    fun on() {
        if (routed) return
        val am = c.getSystemService(AudioManager::class.java)
        oldMode = am.mode
        am.mode = AudioManager.MODE_IN_COMMUNICATION
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val dev = am.availableCommunicationDevices.firstOrNull { isHeadsetMic(it.type) }
            if (dev != null) am.setCommunicationDevice(dev)
        } else {
            am.startBluetoothSco()
            am.isBluetoothScoOn = true
        }
        routed = true
    }

    @Synchronized
    @Suppress("DEPRECATION")
    fun off() {
        if (!routed) return
        val am = c.getSystemService(AudioManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            am.clearCommunicationDevice()
        } else {
            am.isBluetoothScoOn = false
            am.stopBluetoothSco()
        }
        am.mode = oldMode
        routed = false
    }

    companion object {
        fun isHeadsetMic(type: Int) = type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO ||
            (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S && type == AudioDeviceInfo.TYPE_BLE_HEADSET)
    }
}
