package io.github.kd8pgk.nodetalker

import android.annotation.TargetApi
import android.content.Context
import android.content.Intent
import android.media.AudioFormat
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.os.ParcelFileDescriptor
import android.speech.RecognitionListener
import android.speech.RecognizerIntent
import android.speech.SpeechRecognizer
import java.io.IOException
import java.io.OutputStream
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale
import java.util.TimeZone
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.TimeUnit

object LiveFeed {
    @Volatile
    var sink: ((ShortArray) -> Unit)? = null
}

class Upsampler {
    private var last = 0

    fun up2(f: ShortArray): ByteArray {
        val out = ByteArray(f.size * 4)
        var o = 0
        for (s in f) {
            val v = s.toInt()
            val mid = (last + v) / 2
            out[o++] = (mid and 0xff).toByte()
            out[o++] = ((mid shr 8) and 0xff).toByte()
            out[o++] = (v and 0xff).toByte()
            out[o++] = ((v shr 8) and 0xff).toByte()
            last = v
        }
        return out
    }
}

class LiveLines(private val max: Int = MAX_LINES) {
    private val lines = ArrayDeque<String>()

    val size get() = lines.size

    fun add(at: Long, text: String, zone: TimeZone = TimeZone.getDefault()): String? {
        val t = clean(text)
        if (t.isEmpty()) return null
        val line = "[" + stamp(at, zone) + "] " + t
        lines.addLast(line)
        while (lines.size > max) lines.removeFirst()
        return line
    }

    fun text(): String = lines.joinToString("\n")

    fun clear() = lines.clear()

    companion object {
        const val MAX_LINES = 500
        private val CTRL = Regex("\\p{Cntrl}")
        private val SPACES = Regex("\\s+")

        fun clean(s: String): String = s.replace(CTRL, " ").replace(SPACES, " ").trim().take(600)

        fun stamp(at: Long, zone: TimeZone): String =
            SimpleDateFormat("HH:mm:ss", Locale.US).apply { timeZone = zone }.format(Date(at))
    }
}

class LiveText(private val c: Context, private val ui: Ui) {
    interface Ui {
        fun line(text: String)
        fun partial(text: String)
        fun state(text: String)
    }

    private val main = Handler(Looper.getMainLooper())
    private val queue = ArrayBlockingQueue<ShortArray>(QUEUE_FRAMES)
    private var rec: SpeechRecognizer? = null
    private var read: ParcelFileDescriptor? = null
    private var write: OutputStream? = null
    private var pump: Thread? = null
    @Volatile
    private var gen = 0
    private var fails = 0
    private var asked = false
    @Volatile
    var on = false
        private set

    fun start() {
        if (on) return
        val why = unsupported()
        if (why != null) {
            ui.state(why)
            return
        }
        on = true
        fails = 0
        queue.clear()
        LiveFeed.sink = { f ->
            val copy = f.copyOf()
            if (!queue.offer(copy)) {
                queue.poll()
                queue.offer(copy)
            }
        }
        begin()
    }

    fun stop(note: String = c.getString(R.string.live_off)) {
        on = false
        LiveFeed.sink = null
        gen++
        main.removeCallbacksAndMessages(null)
        end()
        queue.clear()
        ui.partial("")
        ui.state(note)
    }

    private fun unsupported(): String? {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return c.getString(R.string.live_needs_13)
        if (!SpeechRecognizer.isOnDeviceRecognitionAvailable(c)) return c.getString(R.string.live_no_engine)
        return null
    }

    private fun begin() {
        if (!on || Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        end()
        val g = ++gen
        val pipe = try {
            ParcelFileDescriptor.createPipe()
        } catch (e: IOException) {
            retry(g, c.getString(R.string.live_error, e.message ?: "pipe"))
            return
        }
        read = pipe[0]
        val out = ParcelFileDescriptor.AutoCloseOutputStream(pipe[1])
        write = out
        try {
            val r = SpeechRecognizer.createOnDeviceSpeechRecognizer(c)
            rec = r
            r.setRecognitionListener(Listener(g))
            r.startListening(intent(pipe[0]))
        } catch (e: RuntimeException) {
            retry(g, c.getString(R.string.live_error, e.message ?: e.javaClass.simpleName))
            return
        }
        pump = Thread({ pumpLoop(out, g) }, "nt-live").apply {
            isDaemon = true
            start()
        }
        ui.state(c.getString(R.string.live_listening))
    }

    private fun pumpLoop(out: OutputStream, g: Int) {
        val up = Upsampler()
        val silence = ShortArray(FRAME)
        try {
            while (on && g == gen) {
                val f = queue.poll(FRAME_MS, TimeUnit.MILLISECONDS) ?: silence
                out.write(up.up2(f))
            }
        } catch (e: IOException) {
            return
        } catch (e: InterruptedException) {
            return
        } finally {
            try {
                out.close()
            } catch (e: IOException) {
                Unit
            }
        }
    }

    private fun closeRead() {
        val r = read
        read = null
        try {
            r?.close()
        } catch (e: IOException) {
            Unit
        }
    }

    private fun end() {
        val r = rec
        rec = null
        if (r != null) {
            try {
                r.cancel()
            } catch (e: RuntimeException) {
                Unit
            }
            try {
                r.destroy()
            } catch (e: RuntimeException) {
                Unit
            }
        }
        closeRead()
        val w = write
        write = null
        try {
            w?.close()
        } catch (e: IOException) {
            Unit
        }
        pump?.interrupt()
        pump = null
    }

    private fun again(g: Int, ms: Long) {
        main.postDelayed({ if (on && g == gen) begin() }, ms)
    }

    private fun retry(g: Int, msg: String) {
        if (!on || g != gen) return
        end()
        fails++
        if (fails > MAX_FAILS) {
            stop(c.getString(R.string.live_gave_up, msg))
            return
        }
        ui.state(msg)
        again(g, RETRY_MS * fails)
    }

    @TargetApi(Build.VERSION_CODES.TIRAMISU)
    private fun intent(src: ParcelFileDescriptor?) = Intent(RecognizerIntent.ACTION_RECOGNIZE_SPEECH).apply {
        putExtra(RecognizerIntent.EXTRA_LANGUAGE_MODEL, RecognizerIntent.LANGUAGE_MODEL_FREE_FORM)
        putExtra(RecognizerIntent.EXTRA_LANGUAGE, Locale.getDefault().toLanguageTag())
        putExtra(RecognizerIntent.EXTRA_PARTIAL_RESULTS, true)
        putExtra(RecognizerIntent.EXTRA_PREFER_OFFLINE, true)
        if (src != null) {
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE, src)
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_ENCODING, AudioFormat.ENCODING_PCM_16BIT)
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_CHANNEL_COUNT, 1)
            putExtra(RecognizerIntent.EXTRA_AUDIO_SOURCE_SAMPLING_RATE, RATE)
            putExtra(RecognizerIntent.EXTRA_SEGMENTED_SESSION, RecognizerIntent.EXTRA_AUDIO_SOURCE)
        }
    }

    private fun first(b: Bundle?): String =
        b?.getStringArrayList(SpeechRecognizer.RESULTS_RECOGNITION)?.firstOrNull().orEmpty()

    @TargetApi(Build.VERSION_CODES.TIRAMISU)
    private inner class Listener(private val g: Int) : RecognitionListener {
        private fun live() = on && g == gen

        override fun onReadyForSpeech(params: Bundle?) {
            if (live()) closeRead()
        }

        override fun onBeginningOfSpeech() = Unit

        override fun onRmsChanged(rmsdB: Float) = Unit

        override fun onBufferReceived(buffer: ByteArray?) = Unit

        override fun onEndOfSpeech() = Unit

        override fun onPartialResults(partialResults: Bundle?) {
            if (live()) ui.partial(first(partialResults))
        }

        override fun onSegmentResults(segmentResults: Bundle) {
            if (!live()) return
            fails = 0
            ui.partial("")
            val t = first(segmentResults)
            if (t.isNotBlank()) ui.line(t)
        }

        override fun onResults(results: Bundle?) {
            if (!live()) return
            fails = 0
            ui.partial("")
            val t = first(results)
            if (t.isNotBlank()) ui.line(t)
            again(g, 0)
        }

        override fun onEndOfSegmentedSession() {
            if (live()) again(g, 0)
        }

        override fun onEvent(eventType: Int, params: Bundle?) = Unit

        override fun onError(error: Int) {
            if (!live()) return
            when (error) {
                SpeechRecognizer.ERROR_NO_MATCH, SpeechRecognizer.ERROR_SPEECH_TIMEOUT -> again(g, 0)
                SpeechRecognizer.ERROR_INSUFFICIENT_PERMISSIONS -> stop(c.getString(R.string.live_no_permission))
                SpeechRecognizer.ERROR_LANGUAGE_UNAVAILABLE, SpeechRecognizer.ERROR_LANGUAGE_NOT_SUPPORTED -> {
                    if (!asked) {
                        asked = true
                        try {
                            rec?.triggerModelDownload(intent(null))
                        } catch (e: RuntimeException) {
                            Unit
                        }
                        end()
                        ui.state(c.getString(R.string.live_download))
                        again(g, DOWNLOAD_WAIT_MS)
                    } else {
                        stop(c.getString(R.string.live_no_language, Locale.getDefault().displayName))
                    }
                }
                else -> retry(g, c.getString(R.string.live_error, "code $error"))
            }
        }
    }

    companion object {
        private const val RATE = 16000
        private const val FRAME = 160
        private const val FRAME_MS = 20L
        private const val QUEUE_FRAMES = 250
        private const val MAX_FAILS = 5
        private const val RETRY_MS = 2000L
        private const val DOWNLOAD_WAIT_MS = 30000L
    }
}
