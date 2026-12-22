package io.github.kd8pgk.nodetalker

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.bluetooth.BluetoothHeadset
import android.content.BroadcastReceiver
import android.content.Context
import android.content.Intent
import android.content.IntentFilter
import android.content.pm.PackageManager
import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.os.Build
import android.view.KeyEvent
import android.widget.ScrollView
import android.widget.TextView
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

object ButtonTest {
    private const val REQ = 71
    private const val LAST_COMPANY_ID = 1500

    @Volatile var open = false
        private set

    fun show(a: Activity) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.S &&
            a.checkSelfPermission(Manifest.permission.BLUETOOTH_CONNECT) != PackageManager.PERMISSION_GRANTED
        ) {
            a.requestPermissions(arrayOf(Manifest.permission.BLUETOOTH_CONNECT), REQ)
        }
        val log = TextView(a).apply {
            val pad = (20 * resources.displayMetrics.density).toInt()
            setPadding(pad, pad, pad, pad)
            setTextIsSelectable(true)
            text = a.getString(R.string.button_test_help)
        }
        val clock = SimpleDateFormat("HH:mm:ss.SSS", Locale.US)
        fun add(line: String) = log.append("\n" + clock.format(Date()) + "  " + line)

        fun key(e: KeyEvent?, from: String) {
            if (e == null) return
            val action = if (e.action == KeyEvent.ACTION_DOWN) "down" else "up"
            add("$from: ${KeyEvent.keyCodeToString(e.keyCode)} $action")
        }

        val session = MediaSession(a, "NodeTalkerButtonTest")
        session.setCallback(object : MediaSession.Callback() {
            override fun onMediaButtonEvent(intent: Intent): Boolean {
                @Suppress("DEPRECATION")
                key(intent.getParcelableExtra(Intent.EXTRA_KEY_EVENT), "media button")
                return true
            }
        })
        session.setPlaybackState(
            PlaybackState.Builder()
                .setActions(PlaybackState.ACTION_PLAY_PAUSE or PlaybackState.ACTION_PLAY or PlaybackState.ACTION_PAUSE)
                .setState(PlaybackState.STATE_PLAYING, PlaybackState.PLAYBACK_POSITION_UNKNOWN, 1f)
                .build()
        )
        session.isActive = true

        val receiver = object : BroadcastReceiver() {
            override fun onReceive(c: Context, i: Intent) {
                val cmd = i.getStringExtra(BluetoothHeadset.EXTRA_VENDOR_SPECIFIC_HEADSET_EVENT_CMD).orEmpty()
                @Suppress("DEPRECATION")
                val args = (i.extras?.get(BluetoothHeadset.EXTRA_VENDOR_SPECIFIC_HEADSET_EVENT_ARGS) as? Array<*>)?.joinToString()
                add("headset command: $cmd ${args.orEmpty()}")
            }
        }
        val filter = IntentFilter(BluetoothHeadset.ACTION_VENDOR_SPECIFIC_HEADSET_EVENT)
        for (id in 0..LAST_COMPANY_ID) filter.addCategory(BluetoothHeadset.VENDOR_SPECIFIC_HEADSET_EVENT_COMPANY_ID_CATEGORY + "." + id)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            a.registerReceiver(receiver, filter, Context.RECEIVER_EXPORTED)
        } else {
            a.registerReceiver(receiver, filter)
        }

        val silence = silentTrack()

        val dialog = AlertDialog.Builder(a)
            .setTitle(R.string.button_test)
            .setView(ScrollView(a).apply { addView(log) })
            .setPositiveButton(android.R.string.ok, null)
            .setOnDismissListener {
                open = false
                a.unregisterReceiver(receiver)
                session.release()
                silence?.release()
            }
            .create()
        dialog.setOnKeyListener { _, code, e ->
            if (code == KeyEvent.KEYCODE_BACK || code == KeyEvent.KEYCODE_VOLUME_UP || code == KeyEvent.KEYCODE_VOLUME_DOWN) {
                false
            } else {
                key(e, "key")
                true
            }
        }
        open = true
        dialog.show()
    }

    private fun silentTrack(): AudioTrack? = try {
        val frames = 8000
        val track = AudioTrack.Builder()
            .setAudioAttributes(
                AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA).setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build()
            )
            .setAudioFormat(
                AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(8000)
                    .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build()
            )
            .setBufferSizeInBytes(frames * 2)
            .setTransferMode(AudioTrack.MODE_STATIC)
            .build()
        track.write(ShortArray(frames), 0, frames)
        track.setLoopPoints(0, frames, -1)
        track.play()
        track
    } catch (e: RuntimeException) {
        null
    }
}
