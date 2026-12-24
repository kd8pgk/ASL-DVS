package io.github.kd8pgk.nodetalker

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.Manifest
import android.content.pm.PackageManager
import android.content.pm.ServiceInfo
import android.media.AudioAttributes
import android.media.AudioFocusRequest
import android.media.AudioFormat
import android.media.AudioManager
import android.media.AudioTrack
import android.media.audiofx.LoudnessEnhancer
import android.media.session.MediaSession
import android.media.session.PlaybackState
import android.net.wifi.WifiManager
import android.os.Build
import android.os.Handler
import android.os.IBinder
import android.os.PowerManager
import android.os.SystemClock
import android.webkit.CookieManager
import org.json.JSONArray
import android.widget.Toast
import org.json.JSONObject
import java.io.IOException
import java.io.InputStream
import java.util.concurrent.ArrayBlockingQueue
import java.util.concurrent.CopyOnWriteArrayList
import java.util.concurrent.TimeUnit
import kotlin.math.abs
import kotlin.math.log10
import kotlin.math.max
import kotlin.math.roundToInt

object Listen {
    const val OFF = "off"
    const val CONNECTING = "connecting"
    const val PLAYING = "playing"
    const val RECONNECTING = "reconnecting"
    const val PAUSED = "paused"

    @Volatile var nodeId: String? = null
    @Volatile var state: String = OFF
    @Volatile var error: String = ""
    @Volatile var level: Double = -120.0
    @Volatile var muted = false
    @Volatile var volume = 1f
    @Volatile var specOn = false
    @Volatile var specSink: ((String, Double) -> Unit)? = null
    @Volatile var statsOn = false
    @Volatile var statsSink: ((String) -> Unit)? = null

    val listeners = CopyOnWriteArrayList<() -> Unit>()

    fun json(): String = JSONObject().put("state", state).put("error", error)
        .put("level", if (state == PLAYING) level else -120.0).toString()

    fun changed() = listeners.forEach { it() }

    fun start(c: Context, node: Node, src: String = "system", why: String = "app_start", detail: String = "") {
        NodeStore.setLastNode(c, node.id)
        val i = Intent(c, ListenService::class.java).setAction(ListenService.ACTION_START).putExtra(ListenService.EXTRA_NODE, node.id)
            .putExtra(ListenService.EXTRA_SRC, ListenLog.src(src)).putExtra(ListenService.EXTRA_WHY, ListenLog.why(why, "app_start"))
            .putExtra(ListenService.EXTRA_DETAIL, detail)
        c.startForegroundService(i)
    }

    fun stop(c: Context, src: String = "system", why: String = "app_stop", detail: String = "") {
        if (state == OFF) return
        c.startService(
            Intent(c, ListenService::class.java).setAction(ListenService.ACTION_LISTEN_STOP)
                .putExtra(ListenService.EXTRA_SRC, ListenLog.src(src)).putExtra(ListenService.EXTRA_WHY, ListenLog.why(why, "app_stop"))
                .putExtra(ListenService.EXTRA_DETAIL, detail)
        )
    }
}

object Talk {
    @Volatile var nodeId: String? = null
    @Volatile var open = false
    @Volatile var talking = false
    @Volatile var error = ""
    @Volatile var why = ""
    @Volatile var fails = 0
    @Volatile var svc: ListenService? = null
    @Volatile var micRate = 0
    @Volatile var lastGuard = 0.0
    @Volatile var lastGain = 0.0
    @Volatile var lastMic: MicOpts? = null
    @Volatile var lastQk: Boolean? = null

    val listeners = CopyOnWriteArrayList<(String) -> Unit>()

    fun emit(json: String) = listeners.forEach { it(json) }

    fun keyOp(qk: Boolean?): String = if (qk == null) "{\"op\":\"key\"}" else "{\"op\":\"key\",\"qk\":$qk}"

    fun json(): String = JSONObject().put("open", open).put("talking", talking).put("error", error).put("why", why).put("fails", fails).toString()

    fun open(c: Context, node: Node) {
        val i = Intent(c, ListenService::class.java).setAction(ListenService.ACTION_TALK).putExtra(ListenService.EXTRA_NODE, node.id)
        c.startForegroundService(i)
    }

    fun close(c: Context) {
        if (svc == null) return
        c.startService(Intent(c, ListenService::class.java).setAction(ListenService.ACTION_TALK_CLOSE))
    }
}

class ListenService : Service() {
    private var node: Node? = null
    private var net: Thread? = null
    private var player: Thread? = null
    private var reporter: Thread? = null
    private val stats = PlayStats()
    private var netInfo: NetInfo? = null
    private val spec = Spectrum()
    private var specAt = 0L
    @Volatile private var trimLevel = 0
    @Volatile private var connectAt = 0L
    @Volatile private var playStartedAt = 0L
    @Volatile private var running = false
    @Volatile private var gen = 0
    private var playerSettings: AudioSettings? = null
    @Volatile private var focusLost = false
    private var session: MediaSession? = null
    private var headset: HeadsetPtt? = null
    private val queue = ArrayBlockingQueue<ShortArray>(QUEUE_FRAMES)
    private val jitter = JitterEst()
    private var wake: PowerManager.WakeLock? = null
    private var wifi: WifiManager.WifiLock? = null
    private var wifiLow: WifiManager.WifiLock? = null
    private var focus: AudioFocusRequest? = null
    @Volatile private var stream: InputStream? = null
    private val handler by lazy { Handler(mainLooper) }
    @Volatile private var talkWanted = false
    @Volatile private var talkGen = 0
    private var talkThread: Thread? = null
    @Volatile private var ws: WsClient? = null
    private var mic: Mic? = null
    private val route by lazy { MicRoute(this) }
    private val setupLock = Any()
    private val cues by lazy { CuePlayer(handler) }
    @Volatile private var byButton = false
    private val rxGap = RxGap()
    @Volatile var keySeq = 0
        private set
    @Volatile private var onHeadset = false
    private var keySent = false
    private var keyText = ""
    private val talkLock = Any()
    @Volatile private var talking = false
    @Volatile private var keyed = false
    private val preKey = ArrayList<ByteArray>()
    private var guardMs = 0L
    private val guardRun = Runnable {
        if (talking && keyed) {
            Talk.emit("{\"ev\":\"guard\"}")
            unkey()
            if (byButton) endCue(Cue.ENDED)
        }
    }
    private val warnRun = Runnable { if (talking && keyed && byButton) cues.play(Cue.WARNING, true, 0) }
    private val unmute = Runnable { if (!talking) Listen.muted = false }

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        Talk.svc = this
        headset = HeadsetPtt(this).apply { register() }
        session = MediaSession(this, "NodeTalker").apply {
            setCallback(object : MediaSession.Callback() {})
            setPlaybackState(PlaybackState.Builder().setState(PlaybackState.STATE_PAUSED, PlaybackState.PLAYBACK_POSITION_UNKNOWN, 1f).build())
            setActive(true)
        }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        when (intent?.action) {
            ACTION_STOP -> {
                logEnd("user", "notification")
                shutdown()
                return START_NOT_STICKY
            }
            ACTION_LISTEN_STOP -> {
                logEnd(
                    ListenLog.src(intent?.getStringExtra(EXTRA_SRC)), ListenLog.why(intent?.getStringExtra(EXTRA_WHY), "app_stop"),
                    intent?.getStringExtra(EXTRA_DETAIL)
                )
                listenStop()
                return START_NOT_STICKY
            }
            ACTION_TALK_CLOSE -> {
                talkClose()
                if (!running) shutdown() else node?.let { notifyState(it) }
                return START_NOT_STICKY
            }
        }
        val n = NodeStore.get(this, intent?.getStringExtra(EXTRA_NODE))
        if (n == null) {
            if (!running && !talkWanted) shutdown()
            return START_NOT_STICKY
        }
        if (node != null && node?.id != n.id) {
            talkClose()
            stopWorkers()
            Listen.nodeId = null
            Listen.level = -120.0
            set(Listen.OFF, "")
        }
        node = n
        startInForeground(n)
        locks(true)
        if (focus == null) requestFocus()
        if (intent?.action == ACTION_TALK) {
            talkOpen(n)
            return START_NOT_STICKY
        }
        if (running && node?.id == n.id) {
            if (NodeStore.audio(this) != playerSettings) restartPlayer()
            if (focusLost) requestFocus()
            return START_NOT_STICKY
        }
        stopWorkers()
        Listen.nodeId = n.id
        Listen.error = ""
        set(Listen.CONNECTING)
        running = true
        ListenLog.add(
            this, "connect", ListenLog.src(intent?.getStringExtra(EXTRA_SRC)),
            ListenLog.why(intent?.getStringExtra(EXTRA_WHY), "app_start"), intent?.getStringExtra(EXTRA_DETAIL)
        )
        val g = ++gen
        queue.clear()
        stats.clear()
        netInfo?.stop()
        netInfo = NetInfo(this, { stats.netChange() }, { from, to -> stats.netKind(from, to) }).also { it.start() }
        net = Thread({ netLoop(n, g) }, "nt-listen-net").apply { start() }
        player = Thread({ playLoop(g) }, "nt-listen-play").apply { start() }
        reporter = Thread({ reportLoop(n, g) }, "nt-listen-report").apply { start() }
        return START_NOT_STICKY
    }

    override fun onTrimMemory(level: Int) {
        trimLevel = level
        super.onTrimMemory(level)
    }

    private fun logEnd(src: String, why: String, detail: String? = null) {
        if (!running) return
        ListenLog.add(this, "disconnect", src, why, detail)
    }

    override fun onDestroy() {
        headset?.close()
        headset = null
        if (running) logEnd("system", "service_destroyed", "{\"trim\":$trimLevel}")
        shutdown()
        if (Talk.svc === this) Talk.svc = null
        session?.release()
        session = null
        super.onDestroy()
    }

    private fun listenStop() {
        stopWorkers()
        Listen.nodeId = null
        Listen.level = -120.0
        set(Listen.OFF, "")
        if (!talkWanted) shutdown() else node?.let { notifyState(it) }
    }

    private val talkFails = FailureReporter()
    @Volatile private var txFailSent = false

    private fun talkFailed(e: IOException) {
        val why = SocketErrors.classify(e)
        Talk.why = why
        Talk.fails++
        Talk.emit(JSONObject().put("ev", "failed").put("why", why).put("error", Talk.error).toString())
        val down = talkFails.fail(SystemClock.elapsedRealtime()) ?: return
        val detail = JSONObject().put("err", SocketErrors.detail(e)).put("n", down.failures)
        val code = SocketErrors.httpCode(e)
        if (code > 0) detail.put("code", code)
        ListenLog.talk(this, "talk_fail", why, detail.toString())
    }

    private fun talkRecovered() {
        val up = talkFails.up(SystemClock.elapsedRealtime()) ?: return
        ListenLog.talk(this, "talk_up", "reconnected", JSONObject().put("secs", up.secs).put("n", up.failures).toString())
    }

    private fun talkWriteFailed(e: IOException) {
        if (txFailSent) return
        txFailSent = true
        Talk.error = e.message ?: e.javaClass.simpleName
        Talk.why = SocketErrors.classify(e)
        Talk.emit(JSONObject().put("ev", "txfail").put("why", Talk.why).put("error", Talk.error).toString())
        val c = ws ?: return
        Thread({ c.close() }, "nt-talk-close").start()
    }

    private fun talkOpen(n: Node) {
        Talk.nodeId = n.id
        if (talkWanted && talkThread?.isAlive == true) {
            if (Talk.open) Talk.emit("{\"ev\":\"open\"}")
            return
        }
        talkWanted = true
        val g = ++talkGen
        talkThread = Thread({ talkLoop(n, g) }, "nt-talk").apply { start() }
    }

    private fun talkClose() {
        unkey()
        talkWanted = false
        talkGen++
        val c = ws
        ws = null
        if (c != null) Thread({ c.close() }, "nt-talk-close").start()
        talkThread?.interrupt()
        talkThread = null
        Talk.open = false
        Talk.nodeId = null
    }

    private fun talkLoop(home: Node, g: Int) {
        val backoff = Backoff(2000L)
        while (talkWanted && g == talkGen) {
            var upMs = 0L
            val n = NodeRoute.pick(NodeStore.get(this, home.id) ?: home)
            val c = WsClient(n, CookieManager.getInstance().getCookie(n.origin))
            try {
                c.connect()
                if (!(talkWanted && g == talkGen)) {
                    c.close()
                    return
                }
                ws = c
                if (!(talkWanted && g == talkGen)) {
                    ws = null
                    c.close()
                    return
                }
                Talk.open = true
                Talk.error = ""
                Talk.why = ""
                Talk.fails = 0
                talkRecovered()
                Talk.emit("{\"ev\":\"open\"}")
                node?.let { notifyState(it) }
                val upAt = SystemClock.elapsedRealtime()
                try {
                    c.read { onTalkText(it) }
                } finally {
                    upMs = SystemClock.elapsedRealtime() - upAt
                }
            } catch (e: IOException) {
                NodeRoute.forget(home.id)
                Talk.error = e.message ?: e.javaClass.simpleName
                if (talkWanted && g == talkGen) talkFailed(e)
            }
            ws = null
            if (talking) {
                stopTalk()
                if (byButton) endCue(Cue.ENDED)
            }
            c.close()
            val was = Talk.open
            Talk.open = false
            if (!(talkWanted && g == talkGen)) return
            if (was) Talk.emit(JSONObject().put("ev", "closed").put("error", Talk.error).toString())
            node?.let { notifyState(it) }
            try {
                Thread.sleep(backoff.next(upMs))
            } catch (e: InterruptedException) {
                return
            }
        }
    }

    private fun onTalkText(t: String) {
        val m = try {
            JSONObject(t)
        } catch (e: org.json.JSONException) {
            return
        }
        when (m.optString("ev")) {
            "keyed" -> {
                val pk: List<ByteArray>
                val lead = m.optInt("lead_ms", 0) > 0
                synchronized(talkLock) {
                    keyed = talking
                    pk = if (lead) emptyList() else preKey.toList()
                    preKey.clear()
                }
                val c = ws
                try {
                    pk.forEach { c?.sendBinary(it) }
                } catch (e: IOException) {
                    talkWriteFailed(e)
                }
                if (guardMs > 0 && talking) handler.postDelayed(guardRun, guardMs)
                if (byButton && talking) {
                    val seq = keySeq
                    handler.postDelayed({ if (talking && seq == keySeq) cues.play(Cue.READY, true, 0) }, m.optLong("lead_ms", 0))
                    val warn = Cue.warnAfter(guardMs, m.optDouble("tot", 0.0))
                    if (warn > 0) handler.postDelayed(warnRun, warn)
                }
            }
            "denied", "unkeyed" -> if (talking) {
                stopTalk()
                if (byButton) endCue(if (m.optString("ev") == "denied") Cue.REFUSED else Cue.ENDED)
            }
        }
        Talk.emit(t)
    }

    fun key(guardSec: Double, gainDb: Double, opts: MicOpts? = null, qk: Boolean? = null, button: Boolean = false): Boolean = synchronized(setupLock) {
        val c = ws ?: return false
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) return false
        if (talking) return !button
        val headsetOnly = button || (NodeStore.bluetooth(this).noPhoneMic && Bluetooth.outputs(this).isNotEmpty())
        val only = if (headsetOnly) route.headsetMic() else null
        if (headsetOnly && only == null) {
            micRefused(R.string.headset_mic_missing)
            return false
        }
        val seq = ++keySeq
        byButton = button
        synchronized(talkLock) {
            talking = true
            keyed = false
            keySent = !headsetOnly
            keyText = Talk.keyOp(qk)
            preKey.clear()
            guardMs = (guardSec * 1000).toLong()
        }
        onHeadset = headsetOnly
        txFailSent = false
        handler.removeCallbacks(unmute)
        handler.removeCallbacks(guardRun)
        handler.removeCallbacks(warnRun)
        Listen.muted = true
        if (headsetOnly) {
            route.on()
        } else {
            try {
                c.sendText(keyText)
            } catch (e: IOException) {
                talkWriteFailed(e)
                stopTalk()
                return false
            }
        }
        val a = NodeStore.audio(this)
        val statsOut: ((String) -> Unit)? = if (opts != null) { json -> Talk.emit(json) } else null
        val m = Mic(a.voiceMic && (opts == null || opts.voice), a.txClean, opts, gainDb, ::micFrame, { db ->
            Talk.emit(JSONObject().put("ev", "level").put("db", db).toString())
        }, statsOut, only, {
            Thread({ stopFor(seq, R.string.headset_mic_missing) }, "nt-unkey").start()
        })
        if (!m.start()) {
            endKey()
            Talk.emit("{\"ev\":\"micfail\"}")
            return false
        }
        Talk.micRate = m.rate
        mic = m
        Talk.talking = true
        node?.let { notifyState(it) }
        return true
    }

    private fun micRefused(text: Int) {
        Talk.emit("{\"ev\":\"micfail\"}")
        handler.post { Toast.makeText(this, text, Toast.LENGTH_LONG).show() }
    }

    fun refusedCue() = cues.play(Cue.REFUSED, false, 0)

    private fun endCue(cue: Cue) = cues.play(cue, false, AFTER_CALL_MS)

    private fun stopFor(seq: Int, text: Int) {
        synchronized(setupLock) {
            if (!talking || seq != keySeq) return
            val onAir = keyed
            endKey()
            if (byButton) endCue(if (onAir) Cue.ENDED else Cue.REFUSED)
        }
        micRefused(text)
    }

    fun bluetoothConnected() {
        if (!NodeStore.bluetooth(this).noPhoneMic) return
        Thread({
            val seq = synchronized(setupLock) { if (talking && !onHeadset) keySeq else -1 }
            if (seq >= 0) stopFor(seq, R.string.phone_mic_stopped)
        }, "nt-unkey").start()
    }

    private fun micFrame(f: ByteArray) {
        try {
            synchronized(talkLock) {
                if (!talking) return
                if (!keyed) {
                    if (preKey.size < PRE_KEY_FRAMES) preKey.add(f)
                    if (!keySent) {
                        keySent = true
                        ws?.sendText(keyText)
                    }
                    return
                }
            }
            ws?.sendBinary(f)
        } catch (e: IOException) {
            talkWriteFailed(e)
        }
    }

    fun unkey() {
        if (!talking) return
        if (android.os.Looper.myLooper() == mainLooper) {
            Thread({ unkey() }, "nt-unkey").start()
            return
        }
        endKey()
    }

    fun unkey(seq: Int) = synchronized(setupLock) { if (seq == keySeq) endKey() }

    private fun endKey() {
        synchronized(setupLock) {
            val sent = synchronized(talkLock) {
                if (!talking) return
                talking = false
                keySent
            }
            if (sent) {
                try {
                    ws?.sendText("{\"op\":\"unkey\"}")
                } catch (e: IOException) {
                    talkWriteFailed(e)
                }
            }
            stopTalk()
        }
    }

    private fun stopTalk() {
        synchronized(setupLock) {
            synchronized(talkLock) {
                talking = false
                keyed = false
                preKey.clear()
            }
            rxGap.unkeyed(SystemClock.elapsedRealtime())
            handler.removeCallbacks(guardRun)
            handler.removeCallbacks(warnRun)
            mic?.stop()
            mic = null
            route.off()
            Talk.talking = false
            handler.postDelayed(unmute, 1000)
            node?.let { notifyState(it) }
        }
    }

    fun gapLeftMs(): Long = rxGap.left(SystemClock.elapsedRealtime())

    private fun set(state: String, err: String = Listen.error) {
        val changed = state != Listen.state || err != Listen.error
        Listen.state = state
        Listen.error = err
        session?.setPlaybackState(
            PlaybackState.Builder()
                .setState(if (state == Listen.PLAYING) PlaybackState.STATE_PLAYING else PlaybackState.STATE_PAUSED, PlaybackState.PLAYBACK_POSITION_UNKNOWN, 1f)
                .build(),
        )
        if (changed) {
            node?.let { notifyState(it) }
            Listen.changed()
        }
    }

    private fun shutdown() {
        talkClose()
        stopWorkers()
        locks(false)
        focus?.let { (getSystemService(AUDIO_SERVICE) as AudioManager).abandonAudioFocusRequest(it) }
        focus = null
        Listen.nodeId = null
        Listen.level = -120.0
        Listen.muted = false
        node = null
        set(Listen.OFF)
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    private fun stopWorkers() {
        running = false
        gen++
        val s = stream
        stream = null
        if (s != null) Thread({
            try {
                s.close()
            } catch (e: IOException) {
                return@Thread
            } catch (e: RuntimeException) {
                return@Thread
            }
        }, "nt-listen-close").start()
        net?.interrupt()
        player?.interrupt()
        reporter?.interrupt()
        netInfo?.stop()
        netInfo = null
        net?.join(2000)
        player?.join(2000)
        reporter?.join(2000)
        net = null
        player = null
        reporter = null
    }

    private fun restartPlayer() {
        player?.interrupt()
        player?.join(2000)
        val g = gen
        player = Thread({ playLoop(g) }, "nt-listen-play").apply { start() }
    }

    private fun live(g: Int) = running && g == gen

    private fun netLoop(home: Node, g: Int) {
        val backoff = Backoff(1000L)
        while (live(g)) {
            var upMs = 0L
            val n = NodeRoute.pick(NodeStore.get(this, home.id) ?: home)
            try {
                val cookie = CookieManager.getInstance().getCookie(n.origin)
                connectAt = SystemClock.elapsedRealtime()
                val c = NodeHttp.open(n, "/api/listen?fmt=s16&client=android", cookie)
                c.readTimeout = 6000
                c.useCaches = false
                val code = c.responseCode
                if (!live(g)) {
                    c.disconnect()
                    return
                }
                if (code == 401) {
                    c.disconnect()
                    logEnd("system", "login_rejected")
                    set(Listen.OFF, getString(R.string.listen_login))
                    running = false
                    mainHandler().post { shutdown() }
                    return
                }
                if (code != 200) {
                    val msg = try {
                        JSONObject(c.errorStream?.bufferedReader()?.readText() ?: "").optString("error")
                    } catch (e: org.json.JSONException) {
                        ""
                    }
                    c.disconnect()
                    throw NodeHttpException(code, msg.ifEmpty { "HTTP $code" })
                }
                val pcm = c.getHeaderField("X-Audio-Format").orEmpty().startsWith("s16le")
                val input = c.inputStream
                if (!live(g)) {
                    c.disconnect()
                    return
                }
                stream = input
                Listen.error = ""
                val upAt = SystemClock.elapsedRealtime()
                try {
                    readFrames(input, pcm, g)
                } finally {
                    upMs = SystemClock.elapsedRealtime() - upAt
                }
                c.disconnect()
                if (live(g)) throw IOException(getString(R.string.listen_ended))
            } catch (e: IOException) {
                NodeRoute.forget(home.id)
                if (!live(g)) return
                stats.reconnect(if (e.message == getString(R.string.listen_ended)) SocketErrors.CLOSED else SocketErrors.classify(e))
                val waitMs = backoff.next(upMs)
                set(Listen.RECONNECTING, getString(R.string.listen_retry, e.message ?: e.javaClass.simpleName, waitMs / 1000))
                try {
                    Thread.sleep(waitMs)
                } catch (x: InterruptedException) {
                    return
                }
            }
        }
    }

    private fun readFrames(input: InputStream, pcm: Boolean, g: Int) {
        val bytesPer = if (pcm) FRAME * 2 else FRAME
        val buf = ByteArray(bytesPer)
        var lastAt = 0L
        jitter.reset()
        while (live(g)) {
            var got = 0
            while (got < bytesPer) {
                val r = input.read(buf, got, bytesPer - got)
                if (r < 0) return
                got += r
            }
            val now = SystemClock.elapsedRealtime()
            if (lastAt == 0L) stats.firstByte(now - connectAt) else stats.gap(now - lastAt)
            lastAt = now
            jitter.note(now)
            val f = ShortArray(FRAME)
            if (pcm) {
                for (i in 0 until FRAME) f[i] = ((buf[2 * i].toInt() and 0xff) or (buf[2 * i + 1].toInt() shl 8)).toShort()
            } else {
                for (i in 0 until FRAME) f[i] = ULAW[buf[i].toInt() and 0xff]
            }
            if (!queue.offer(f)) {
                queue.poll()
                queue.offer(f)
                if (counting()) stats.reset()
            }
        }
    }

    private fun counting(): Boolean {
        val at = playStartedAt
        return at != 0L && SystemClock.elapsedRealtime() - at > STATS_GRACE_MS && !(Listen.muted || focusLost)
    }

    private fun reportLoop(home: Node, g: Int) {
        var beats = 0
        try {
            var tick = 0
            while (live(g)) {
                Thread.sleep(STATS_SAMPLE_MS)
                netInfo?.sample()
                tick++
                if (tick < STATS_SEND_MS / STATS_SAMPLE_MS) continue
                tick = 0
                beats++
                val beat = beats % STATS_BEAT_EVERY == 0
                ListenLog.flush(this)
                val snap = stats.take(beat, netInfo?.take().orEmpty()) ?: continue
                val n = NodeRoute.pick(NodeStore.get(this, home.id) ?: home)
                val cookie = CookieManager.getInstance().getCookie(n.origin)
                val t0 = SystemClock.elapsedRealtime()
                when (RxReport.send(n, cookie, snap)) {
                    RxReport.SENT -> stats.probe(SystemClock.elapsedRealtime() - t0)
                    RxReport.UNSUPPORTED -> return
                    else -> stats.put(snap)
                }
            }
        } catch (e: InterruptedException) {
            return
        }
    }

    private fun playLoop(g: Int) {
        val s = NodeStore.audio(this)
        playerSettings = s
        val attrs = AudioAttributes.Builder()
            .setUsage(if (s.earpiece) AudioAttributes.USAGE_VOICE_COMMUNICATION else AudioAttributes.USAGE_MEDIA)
            .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH)
            .build()
        val fmt = AudioFormat.Builder().setSampleRate(RATE).setChannelMask(AudioFormat.CHANNEL_OUT_MONO)
            .setEncoding(AudioFormat.ENCODING_PCM_16BIT).build()
        val min = AudioTrack.getMinBufferSize(RATE, AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT)
        val track = AudioTrack.Builder().setAudioAttributes(attrs).setAudioFormat(fmt)
            .setBufferSizeInBytes(max(min, RATE * 2 * TRACK_MS / 1000)).setTransferMode(AudioTrack.MODE_STREAM).build()
        val enh = try {
            LoudnessEnhancer(track.audioSessionId).apply { enabled = true }
        } catch (e: RuntimeException) {
            null
        }
        val chain = if (s.rxClean) VoiceChain(RATE) else null
        val fstats = FrameStats()
        val hum = Hum()
        var statRows = JSONArray()
        var boostMb = -1
        val target = (s.bufferMs / FRAME_MS).coerceAtLeast(2)
        val silence = ShortArray(FRAME)
        val plc = Plc()
        var filling = true
        var peak = 0
        var n = 0
        var stallAt = 0L
        var lastUnder = 0
        try {
            track.play()
            playStartedAt = SystemClock.elapsedRealtime()
            lastUnder = track.underrunCount
            fun closeStall() {
                if (stallAt == 0L) return
                val gap = SystemClock.elapsedRealtime() - stallAt
                val now = track.underrunCount
                val missed = now - lastUnder
                lastUnder = now
                if (counting()) {
                    stats.stall(gap)
                    if (missed > 0) stats.underrun(missed, gap)
                }
                stallAt = 0L
            }
            while (live(g) && !Thread.currentThread().isInterrupted) {
                val want = Adapt.framesFor(jitter.leadMs(s.bufferMs)).coerceAtMost(target)
                if (filling) {
                    if (queue.size < want) {
                        Thread.sleep(FRAME_MS.toLong())
                        continue
                    }
                    filling = false
                    closeStall()
                }
                var trimmed = false
                while (queue.size > target * 3 + 5) {
                    queue.poll()
                    trimmed = true
                }
                if (trimmed && counting()) stats.reset()
                val polled: ShortArray? = queue.poll(FRAME_MS.toLong(), TimeUnit.MILLISECONDS)
                val raw: ShortArray
                var concealed = false
                if (polled == null) {
                    if (stallAt == 0L) stallAt = SystemClock.elapsedRealtime() - FRAME_MS
                    val c = plc.next()
                    if (c == null) {
                        filling = true
                        continue
                    }
                    raw = c
                    concealed = true
                } else {
                    closeStall()
                    raw = plc.accept(polled)
                    val act = Adapt.step(Adapt.quiet(raw), queue.size, want)
                    if (act == Adapt.DROP) continue
                    if (act == Adapt.PAD) track.write(silence, 0, FRAME)
                }
                if (!concealed && !talking) rxGap.heard(raw, SystemClock.elapsedRealtime())
                val f = chain?.process(raw) ?: raw
                LiveFeed.sink?.invoke(f)
                val statsSink = Listen.statsSink
                if (statsSink != null && Listen.statsOn && !concealed && !(Listen.muted || focusLost)) {
                    val r = fstats.of(raw)
                    hum.push(raw)
                    statRows.put(JSONArray().put(r[0]).put(r[1]).put(r[2]).put(r[3]))
                    if (statRows.length() >= STAT_BATCH) {
                        val o = JSONObject().put("f", statRows)
                        val h = hum.db()
                        if (!h.isNaN()) o.put("hum", h)
                        statsSink(o.toString())
                        statRows = JSONArray()
                    }
                } else if (statRows.length() > 0) {
                    statRows = JSONArray()
                }
                val vol = Listen.volume
                track.setVolume(vol.coerceAtMost(1f))
                val mb = ((s.boostDb + overDb(vol)) * 100).roundToInt().coerceIn(0, MAX_GAIN_MB)
                if (mb != boostMb) {
                    boostMb = mb
                    enh?.setTargetGain(mb)
                }
                val quiet = Listen.muted || focusLost
                track.write(if (quiet) silence else f, 0, FRAME)
                val sink = Listen.specSink
                if (sink != null && Listen.specOn) {
                    spec.push(if (quiet) silence else f)
                    val at = SystemClock.elapsedRealtime()
                    if (at - specAt >= SPEC_MS) {
                        specAt = at
                        sink(spec.encode(), spec.peakDb())
                    }
                }
                for (v in f) peak = max(peak, abs(v.toInt()))
                if (++n >= LEVEL_FRAMES) {
                    val under = track.underrunCount
                    if (under != lastUnder) {
                        if (counting()) stats.underrun(under - lastUnder, 0, true)
                        lastUnder = under
                    }
                    Listen.level = if (peak == 0) -120.0 else 20 * log10(peak / 32768.0)
                    peak = 0
                    n = 0
                    val st = if (focusLost) Listen.PAUSED else Listen.PLAYING
                    if (Listen.state != st) set(st, "") else Listen.changed()
                }
            }
        } catch (e: InterruptedException) {
            Listen.level = -120.0
        } finally {
            playStartedAt = 0L
            track.pause()
            track.flush()
            track.release()
            enh?.release()
        }
    }

    private fun overDb(v: Float): Double = if (v > 1f) 20 * log10(v.toDouble()) else 0.0

    private fun requestFocus() {
        val am = getSystemService(AUDIO_SERVICE) as AudioManager
        val req = focus ?: AudioFocusRequest.Builder(AudioManager.AUDIOFOCUS_GAIN)
            .setAudioAttributes(AudioAttributes.Builder().setUsage(AudioAttributes.USAGE_MEDIA)
                .setContentType(AudioAttributes.CONTENT_TYPE_SPEECH).build())
            .setWillPauseWhenDucked(false)
            .setAcceptsDelayedFocusGain(true)
            .setOnAudioFocusChangeListener { change ->
                focusLost = change == AudioManager.AUDIOFOCUS_LOSS_TRANSIENT
                if (focusLost && talking) handler.post { unkey() }
                if (running && Listen.state != Listen.RECONNECTING && Listen.state != Listen.CONNECTING) {
                    set(if (focusLost) Listen.PAUSED else Listen.PLAYING, "")
                }
            }
            .build()
        focus = req
        focusLost = am.requestAudioFocus(req) != AudioManager.AUDIOFOCUS_REQUEST_GRANTED
    }

    @Suppress("DEPRECATION")
    @android.annotation.SuppressLint("WakelockTimeout", "Wakelock")
    private fun locks(on: Boolean) {
        if (on) {
            if (wake == null) {
                wake = (getSystemService(POWER_SERVICE) as PowerManager)
                    .newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "NodeTalker:listen").apply { setReferenceCounted(false); acquire() }
            }
            val wm = applicationContext.getSystemService(WIFI_SERVICE) as WifiManager
            if (wifi == null) {
                wifi = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_HIGH_PERF, "NodeTalker:listen")
                    .apply { setReferenceCounted(false); acquire() }
            }
            if (wifiLow == null && Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
                wifiLow = wm.createWifiLock(WifiManager.WIFI_MODE_FULL_LOW_LATENCY, "NodeTalker:listen-low")
                    .apply { setReferenceCounted(false); acquire() }
            }
        } else {
            wake?.let { if (it.isHeld) it.release() }
            wifi?.let { if (it.isHeld) it.release() }
            wifiLow?.let { if (it.isHeld) it.release() }
            wake = null
            wifi = null
            wifiLow = null
        }
    }

    private fun mainHandler() = android.os.Handler(mainLooper)

    private fun startInForeground(n: Node) {
        val nm = getSystemService(NOTIFICATION_SERVICE) as NotificationManager
        if (nm.getNotificationChannel(CHANNEL) == null) {
            nm.createNotificationChannel(
                NotificationChannel(CHANNEL, getString(R.string.channel_listen), NotificationManager.IMPORTANCE_LOW)
                    .apply { setShowBadge(false) },
            )
        }
        val notif = build(n)
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            val micOk = checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK or
                (if (micOk) ServiceInfo.FOREGROUND_SERVICE_TYPE_MICROPHONE else 0))
        } else if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            startForeground(NOTIF_ID, notif, ServiceInfo.FOREGROUND_SERVICE_TYPE_MEDIA_PLAYBACK)
        } else {
            startForeground(NOTIF_ID, notif)
        }
    }

    private fun notifyState(n: Node) {
        if (Listen.state == Listen.OFF && !talkWanted) return
        (getSystemService(NOTIFICATION_SERVICE) as NotificationManager).notify(NOTIF_ID, build(n))
    }

    private fun build(n: Node): Notification {
        val open = PendingIntent.getActivity(
            this, 0,
            Intent(this, TalkerActivity::class.java).putExtra(TalkerActivity.EXTRA_NODE, n.id)
                .addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )
        val stop = PendingIntent.getService(
            this, 1, Intent(this, ListenService::class.java).setAction(ACTION_STOP), PendingIntent.FLAG_IMMUTABLE,
        )
        val text = when {
            talking -> getString(R.string.notif_talking)
            Listen.state == Listen.OFF -> getString(if (Talk.open) R.string.notif_talk_ready else R.string.notif_connecting)
            else -> listenText()
        }
        return Notification.Builder(this, CHANNEL)
            .setSmallIcon(R.drawable.ic_stat_listen)
            .setContentTitle(n.title)
            .setContentText(text)
            .setContentIntent(open)
            .setOngoing(true)
            .setOnlyAlertOnce(true)
            .setCategory(Notification.CATEGORY_TRANSPORT)
            .addAction(Notification.Action.Builder(null, getString(R.string.stop), stop).build())
            .build()
    }

    private fun listenText(): String {
        return when (Listen.state) {
            Listen.PLAYING -> getString(R.string.notif_playing)
            Listen.PAUSED -> getString(R.string.notif_paused)
            Listen.RECONNECTING -> getString(R.string.notif_reconnecting)
            else -> getString(R.string.notif_connecting)
        }
    }

    companion object {
        const val ACTION_START = "io.github.kd8pgk.nodetalker.LISTEN"
        const val ACTION_STOP = "io.github.kd8pgk.nodetalker.STOP"
        const val ACTION_LISTEN_STOP = "io.github.kd8pgk.nodetalker.LISTEN_STOP"
        const val ACTION_TALK = "io.github.kd8pgk.nodetalker.TALK"
        const val ACTION_TALK_CLOSE = "io.github.kd8pgk.nodetalker.TALK_CLOSE"
        private const val PRE_KEY_FRAMES = 25
        private const val AFTER_CALL_MS = 1000L
        const val EXTRA_NODE = "node"
        const val EXTRA_SRC = "src"
        const val EXTRA_WHY = "why"
        const val EXTRA_DETAIL = "detail"
        private const val CHANNEL = "listen"
        private const val NOTIF_ID = 1
        private const val RATE = 8000
        private const val STAT_BATCH = 5
        private const val TRACK_MS = 80
        private const val FRAME = 160
        private const val FRAME_MS = 20
        private const val QUEUE_FRAMES = 150
        private const val LEVEL_FRAMES = 10
        private const val STATS_SEND_MS = 30000L
        private const val SPEC_MS = 40L
        private const val STATS_SAMPLE_MS = 5000L
        private const val STATS_BEAT_EVERY = 5
        private const val STATS_GRACE_MS = 3000L
        private const val MAX_GAIN_MB = 1800

        private val ULAW = ShortArray(256) { i ->
            val u = i.inv() and 0xff
            val t = ((u and 0x0f) shl 3) + 0x84 shl ((u and 0x70) shr 4)
            (if (u and 0x80 != 0) 0x84 - t else t - 0x84).toShort()
        }
    }
}
