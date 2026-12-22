package io.github.kd8pgk.nodetalker

import android.Manifest
import android.bluetooth.BluetoothHeadset
import android.bluetooth.BluetoothProfile
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.media.AudioDeviceInfo
import android.media.AudioManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import java.util.concurrent.Executors

class HeadsetPtt(private val service: ListenService) : BroadcastReceiver() {
    private val work = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var keyedByButton = false
    private var routed = false
    private var oldMode = AudioManager.MODE_NORMAL
    private var registered = false

    fun register() {
        val filter = IntentFilter(BluetoothHeadset.ACTION_VENDOR_SPECIFIC_HEADSET_EVENT)
        filter.addAction(BluetoothHeadset.ACTION_CONNECTION_STATE_CHANGED)
        for (id in 0..LAST_COMPANY_ID) filter.addCategory(BluetoothHeadset.VENDOR_SPECIFIC_HEADSET_EVENT_COMPANY_ID_CATEGORY + "." + id)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            service.registerReceiver(this, filter, Context.RECEIVER_EXPORTED)
        } else {
            service.registerReceiver(this, filter)
        }
        registered = true
    }

    fun close() {
        if (registered) service.unregisterReceiver(this)
        registered = false
        work.execute { release() }
        work.shutdown()
    }

    override fun onReceive(c: Context, i: Intent) {
        if (i.action == BluetoothHeadset.ACTION_CONNECTION_STATE_CHANGED) {
            if (i.getIntExtra(BluetoothProfile.EXTRA_STATE, -1) == BluetoothProfile.STATE_DISCONNECTED) work.execute { release() }
            return
        }
        @Suppress("DEPRECATION")
        val args = (i.extras?.get(BluetoothHeadset.EXTRA_VENDOR_SPECIFIC_HEADSET_EVENT_ARGS) as? Array<*>).orEmpty().map { it.toString() }
        when (HeadsetKey.parse(i.getStringExtra(BluetoothHeadset.EXTRA_VENDOR_SPECIFIC_HEADSET_EVENT_CMD), args)) {
            HeadsetKey.PRESS -> if (NodeStore.bluetooth(service).headsetPtt) work.execute { press() }
            HeadsetKey.RELEASE -> work.execute { release() }
        }
    }

    private fun press() {
        if (Talk.talking) return
        if (!Talk.open || service.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            main.post { Toast.makeText(service, R.string.headset_ptt_not_ready, Toast.LENGTH_LONG).show() }
            return
        }
        routeMic()
        keyedByButton = service.key(HeadsetKey.guard(Talk.lastGuard), Talk.lastGain, Talk.lastMic, Talk.lastQk)
        if (!keyedByButton) unrouteMic()
    }

    private fun release() {
        if (keyedByButton) service.unkey()
        keyedByButton = false
        unrouteMic()
    }

    @Suppress("DEPRECATION")
    private fun routeMic() {
        val am = service.getSystemService(AudioManager::class.java)
        oldMode = am.mode
        am.mode = AudioManager.MODE_IN_COMMUNICATION
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            val sco = am.availableCommunicationDevices.firstOrNull { it.type == AudioDeviceInfo.TYPE_BLUETOOTH_SCO }
            if (sco != null) am.setCommunicationDevice(sco)
        } else {
            am.startBluetoothSco()
            am.isBluetoothScoOn = true
        }
        routed = true
    }

    @Suppress("DEPRECATION")
    private fun unrouteMic() {
        if (!routed) return
        val am = service.getSystemService(AudioManager::class.java)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S) {
            am.clearCommunicationDevice()
        } else {
            am.isBluetoothScoOn = false
            am.stopBluetoothSco()
        }
        am.mode = oldMode
        routed = false
    }

    private companion object {
        const val LAST_COMPANY_ID = 1500
    }
}
