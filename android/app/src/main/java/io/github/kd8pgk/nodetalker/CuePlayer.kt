package io.github.kd8pgk.nodetalker

import android.media.AudioAttributes
import android.media.AudioFormat
import android.media.AudioTrack
import android.os.Handler

class CuePlayer(private val handler: Handler) {
    fun play(cue: Cue, onCall: Boolean, delayMs: Long) {
        handler.postDelayed({ start(cue, onCall) }, delayMs)
    }

    private fun start(cue: Cue, onCall: Boolean) {
        val pcm = cue.samples(if (onCall) 0 else WAKE_MS)
        val track = try {
            AudioTrack.Builder()
                .setAudioAttributes(
                    AudioAttributes.Builder()
                        .setUsage(if (onCall) AudioAttributes.USAGE_VOICE_COMMUNICATION else AudioAttributes.USAGE_MEDIA)
                        .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build(),
                )
                .setAudioFormat(
                    AudioFormat.Builder().setEncoding(AudioFormat.ENCODING_PCM_16BIT).setSampleRate(Cue.RATE)
                        .setChannelMask(AudioFormat.CHANNEL_OUT_MONO).build(),
                )
                .setBufferSizeInBytes(pcm.size * 2)
                .setTransferMode(AudioTrack.MODE_STATIC)
                .build()
        } catch (e: UnsupportedOperationException) {
            return
        } catch (e: IllegalArgumentException) {
            return
        }
        try {
            track.write(pcm, 0, pcm.size)
            track.play()
        } catch (e: IllegalStateException) {
            track.release()
            return
        }
        handler.postDelayed({ track.release() }, pcm.size * 1000L / Cue.RATE + RELEASE_MS)
    }

    private companion object {
        const val WAKE_MS = 150
        const val RELEASE_MS = 700L
    }
}
