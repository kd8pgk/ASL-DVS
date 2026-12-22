package io.github.kd8pgk.nodetalker

import android.Manifest
import android.bluetooth.BluetoothHeadset
import android.bluetooth.BluetoothProfile
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.widget.Toast
import java.util.concurrent.Executors

class HeadsetPtt(private val service: ListenService) : BroadcastReceiver() {
    private val work = Executors.newSingleThreadExecutor()
    private val main = Handler(Looper.getMainLooper())
    private var keyedSeq = -1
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
            HeadsetKey.PRESS -> if (NodeStore.bluetooth(service).headsetPtt && !ButtonTest.open) work.execute { press() }
            HeadsetKey.RELEASE -> work.execute { release() }
        }
    }

    private fun press() {
        if (Talk.talking) return
        if (!Talk.open || service.checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
            say(service.getString(R.string.headset_ptt_not_ready))
            return
        }
        val wait = if (Talk.lastQk == false) 0L else service.gapLeftMs()
        if (wait > 0) {
            say(service.getString(R.string.headset_ptt_wait, (wait + 999) / 1000))
            return
        }
        if (service.key(HeadsetKey.guard(Talk.lastGuard), Talk.lastGain, Talk.lastMic, Talk.lastQk, true)) {
            keyedSeq = service.keySeq
        } else if (!Talk.talking) {
            service.refusedCue()
        }
    }

    private fun release() {
        if (keyedSeq >= 0) service.unkey(keyedSeq)
        keyedSeq = -1
    }

    private fun say(text: String) {
        service.refusedCue()
        main.post { Toast.makeText(service, text, Toast.LENGTH_LONG).show() }
    }

    private companion object {
        const val LAST_COMPANY_ID = 1500
    }
}
