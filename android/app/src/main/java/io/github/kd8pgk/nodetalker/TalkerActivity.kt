package io.github.kd8pgk.nodetalker

import android.Manifest
import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.ClipData
import android.content.ClipboardManager
import android.content.Intent
import android.content.pm.PackageManager
import android.net.Uri
import android.net.http.SslError
import android.os.Bundle
import android.os.Message
import android.text.Spannable
import android.text.SpannableStringBuilder
import android.text.style.ForegroundColorSpan
import android.view.View
import android.view.WindowManager
import android.os.Build
import android.webkit.CookieManager
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.URLUtil
import android.webkit.ValueCallback
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast
import java.io.IOException

class TalkerActivity : Activity() {
    private lateinit var node: Node
    private lateinit var web: WebView
    private lateinit var error: View
    private lateinit var lh: LastHeardPane
    private var backCallback: Any? = null
    private var renderGone = false
    private var micRequest: PermissionRequest? = null
    private var fileCallback: ValueCallback<Array<Uri>>? = null
    private var pendingDownload: String? = null
    private var pendingText: String? = null
    private var certDialog: AlertDialog? = null
    private var learnAt = 0L
    private var popup: WebView? = null
    private var liveText: LiveText? = null
    private val liveLines = LiveLines()
    private val liveCalls = HeardCalls()
    private var livePartial = ""
    private val pushState: () -> Unit = { runOnUiThread { sendState() } }
    private val pushTalk: (String) -> Unit = { ev -> runOnUiThread { sendTalk(ev) } }
    private val pushStats: (String) -> Unit = { json ->
        runOnUiThread {
            if (::web.isInitialized) web.evaluateJavascript("window.ntAppRx && window.ntAppRx($json)", null)
        }
    }
    private val specBusy = java.util.concurrent.atomic.AtomicBoolean(false)
    private val pushSpec: (String, Double) -> Unit = { bars, peak ->
        if (::web.isInitialized && specBusy.compareAndSet(false, true)) {
            runOnUiThread {
                web.evaluateJavascript("window.ntAppSpec&&window.ntAppSpec('$bars',${String.format(java.util.Locale.US, "%.1f", peak)})") {
                    specBusy.set(false)
                }
            }
        }
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val n = NodeStore.get(this, intent.getStringExtra(EXTRA_NODE))
        if (n == null) {
            finish()
            return
        }
        node = n
        title = node.title
        setContentView(R.layout.activity_talker)
        NodesActivity.fitInsets(findViewById(R.id.root))
        if (NodeStore.keepScreenOn(this)) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        web = findViewById(R.id.web)
        error = findViewById(R.id.error)
        findViewById<Button>(R.id.retry).setOnClickListener { if (renderGone) reopen() else load() }
        findViewById<Button>(R.id.back).setOnClickListener { finish() }
        setup()
        lh = LastHeardPane(this, findViewById<FrameLayout>(R.id.lh_box), { node }, ::lhShown)
        liveSetup()
        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) load()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val n = NodeStore.get(this, intent.getStringExtra(EXTRA_NODE)) ?: return
        if (n.id == node.id) return
        setIntent(intent)
        if (::lh.isInitialized) lh.reset()
        node = n
        title = node.title
        load()
    }

    override fun onResume() {
        super.onResume()
        Listen.listeners.add(pushState)
        Talk.listeners.add(pushTalk)
        specBusy.set(false)
        Listen.specSink = pushSpec
        Listen.statsSink = pushStats
        if (::lh.isInitialized) lh.resume()
        sendState()
    }

    override fun onPause() {
        if (::lh.isInitialized) lh.pause()
        Listen.listeners.remove(pushState)
        Talk.listeners.remove(pushTalk)
        Listen.specSink = null
        Listen.statsSink = null
        Listen.statsOn = false
        super.onPause()
    }

    private fun sendTalk(ev: String) {
        if (!::web.isInitialized || (Talk.nodeId != null && Talk.nodeId != node.id)) return
        web.evaluateJavascript("window.ntAppTalk && window.ntAppTalk($ev)", null)
    }

    private fun sendState() {
        if (!::web.isInitialized) return
        val st = if (Listen.nodeId == null || Listen.nodeId == node.id) Listen.json() else "{\"state\":\"off\"}"
        web.evaluateJavascript("window.ntAppEvent && window.ntAppEvent($st)", null)
    }

    inner class Bridge {
        @JavascriptInterface
        fun version(): String = BuildConfig.VERSION_NAME

        @JavascriptInterface
        fun audioMode(): String = NodeStore.audio(this@TalkerActivity).mode

        @JavascriptInterface
        fun listenStart(): Boolean {
            val n = node
            askNotifications()
            return try {
                Listen.start(this@TalkerActivity, n)
                true
            } catch (e: IllegalStateException) {
                false
            } catch (e: SecurityException) {
                false
            }
        }

        @JavascriptInterface
        fun listenStartWhy(src: String, why: String, detail: String): Boolean {
            val n = node
            askNotifications()
            return try {
                Listen.start(this@TalkerActivity, n, src, why, detail.take(300))
                true
            } catch (e: IllegalStateException) {
                false
            } catch (e: SecurityException) {
                false
            }
        }

        @JavascriptInterface
        fun specWanted(on: Boolean) {
            Listen.specOn = on
        }

        @JavascriptInterface
        fun statsWanted(on: Boolean) {
            Listen.statsOn = on
        }

        @JavascriptInterface
        fun listenStop() = Listen.stop(this@TalkerActivity)

        @JavascriptInterface
        fun listenStopWhy(src: String, why: String, detail: String) = Listen.stop(this@TalkerActivity, src, why, detail.take(300))

        @JavascriptInterface
        fun listenState(): String =
            if (Listen.nodeId == null || Listen.nodeId == node.id) Listen.json() else "{\"state\":\"off\"}"

        @JavascriptInterface
        fun talkOpen(): Boolean {
            if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) != PackageManager.PERMISSION_GRANTED) {
                runOnUiThread {
                    Toast.makeText(this@TalkerActivity, R.string.mic_needed, Toast.LENGTH_LONG).show()
                    requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQ_TALK_MIC)
                }
                return false
            }
            askNotifications()
            return try {
                Talk.open(this@TalkerActivity, node)
                true
            } catch (e: IllegalStateException) {
                false
            } catch (e: SecurityException) {
                false
            }
        }

        @JavascriptInterface
        fun talkKey(opts: String): Boolean {
            val o = try {
                org.json.JSONObject(opts)
            } catch (e: org.json.JSONException) {
                org.json.JSONObject()
            }
            val s = Talk.svc ?: return false
            val m = o.optJSONObject("mic")
            val opts = m?.let {
                MicOpts(
                    it.optBoolean("hp"), it.optBoolean("eq"), it.optInt("gate").coerceIn(0, 2), it.optBoolean("lev"),
                    it.optBoolean("ns") || it.optBoolean("ec") || it.optBoolean("agc"),
                )
            }
            val qk = if (o.has("qk")) o.optBoolean("qk") else null
            Talk.lastGuard = o.optDouble("guard", 0.0)
            Talk.lastGain = o.optDouble("gain", 0.0)
            Talk.lastMic = opts
            Talk.lastQk = qk
            return s.key(Talk.lastGuard, Talk.lastGain, opts, qk)
        }

        @JavascriptInterface
        fun talkUnkey() {
            Talk.svc?.unkey()
        }

        @JavascriptInterface
        fun talkState(): String =
            if (Talk.nodeId == null || Talk.nodeId == node.id) Talk.json() else "{\"open\":false,\"talking\":false}"

        @JavascriptInterface
        fun rxMute(on: Boolean) {
            Listen.muted = on
        }

        @JavascriptInterface
        fun setVolume(v: Double) {
            Listen.volume = v.toFloat().coerceIn(0f, 2f)
        }

        @JavascriptInterface
        fun audioInfo(): String {
            val a = NodeStore.audio(this@TalkerActivity)
            return org.json.JSONObject()
                .put("output", if (a.earpiece) "earpiece" else "speaker")
                .put("bufferMs", a.bufferMs)
                .put("voiceMic", a.voiceMic)
                .put("rxClean", a.rxClean)
                .put("txClean", a.txClean)
                .put("micOpts", true)
                .apply { if (Talk.micRate > 0) put("micRate", Talk.micRate) }
                .toString()
        }

        @JavascriptInterface
        fun bluetoothInfo(): String = try {
            Bluetooth.json(Bluetooth.snapshot(this@TalkerActivity))
        } catch (e: RuntimeException) {
            "null"
        }

        @JavascriptInterface
        fun bluetoothDetail(): String = try {
            Bluetooth.detailJson(Bluetooth.detail(this@TalkerActivity))
        } catch (e: RuntimeException) {
            "null"
        }

        @JavascriptInterface
        fun bluetoothDetailAsk(): Boolean {
            val c = this@TalkerActivity
            if (Bluetooth.granted(c)) return true
            runOnUiThread { requestPermissions(arrayOf(Manifest.permission.BLUETOOTH_CONNECT), REQ_BT) }
            return true
        }

        @JavascriptInterface
        fun earpiece(): Boolean = NodeStore.audio(this@TalkerActivity).earpiece

        @JavascriptInterface
        fun setEarpiece(on: Boolean): Boolean {
            val c = this@TalkerActivity
            val a = NodeStore.audio(c)
            if (a.earpiece != on) NodeStore.setAudio(c, a.copy(earpiece = on))
            if (Listen.state != Listen.OFF) Listen.nodeId?.let { id -> NodeStore.get(c, id)?.let { Listen.start(c, it) } }
            return true
        }

        @JavascriptInterface
        fun lastHeardOk(): Boolean = LastHeardLink.usable(node)

        @JavascriptInterface
        fun lastHeardShow(port: Int, scheme: String, navCssPx: Double): Boolean {
            if (LastHeardLink.target(node, port, scheme == "https") == null) return false
            runOnUiThread { if (!isDestroyed) lh.show(port, scheme == "https", navCssPx) }
            return true
        }

        @JavascriptInterface
        fun lastHeardHide() {
            runOnUiThread { if (::lh.isInitialized) lh.hide() }
        }

        @JavascriptInterface
        fun copyText(text: String): Boolean {
            if (text.isEmpty() || text.length > MAX_COPY) return false
            return try {
                val cm = getSystemService(ClipboardManager::class.java) ?: return false
                cm.setPrimaryClip(ClipData.newPlainText(getString(R.string.app_name), text))
                true
            } catch (e: RuntimeException) {
                false
            }
        }

        @JavascriptInterface
        fun saveFile(name: String, mime: String, text: String): Boolean {
            val safe = name.replace(Regex("[^A-Za-z0-9._-]"), "_").take(80).ifBlank { "nodetalker.json" }
            runOnUiThread { askSave(safe, mime.ifBlank { "application/json" }, text) }
            return true
        }

        @JavascriptInterface
        fun setBufferMs(ms: Int): Boolean {
            val c = this@TalkerActivity
            val v = (ms / 50 * 50).coerceIn(AudioSettings.MIN_BUFFER, AudioSettings.MAX_BUFFER)
            val a = NodeStore.audio(c)
            if (a.bufferMs == v) return true
            NodeStore.setAudio(c, a.copy(bufferMs = v))
            if (Listen.state != Listen.OFF) Listen.nodeId?.let { id -> NodeStore.get(c, id)?.let { Listen.start(c, it, "system", "format_changed") } }
            return true
        }
    }

    private fun askSave(name: String, mime: String, text: String) {
        pendingText = text
        val pick = Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
            .setType(mime)
            .putExtra(Intent.EXTRA_TITLE, name)
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(pick, REQ_SAVE_TEXT)
        } catch (e: ActivityNotFoundException) {
            pendingText = null
            Toast.makeText(this, getString(R.string.save_failed, e.message ?: "no file picker"), Toast.LENGTH_LONG).show()
        }
    }

    private fun liveSetup() {
        val panel = findViewById<View>(R.id.live)
        if (!NodeStore.liveText(this)) {
            panel.visibility = View.GONE
            return
        }
        panel.visibility = View.VISIBLE
        val stateView = findViewById<TextView>(R.id.live_state)
        val toggle = findViewById<Button>(R.id.live_toggle)
        stateView.text = getString(R.string.live_idle)
        fun mark() = toggle.setText(if (liveText?.on == true) R.string.live_stop else R.string.live_start)
        liveText = LiveText(this, object : LiveText.Ui {
            override fun line(text: String) {
                val now = System.currentTimeMillis()
                liveLines.add(now, text)
                liveCalls.add(now, text)
                liveDraw()
            }

            override fun partial(text: String) {
                livePartial = LiveLines.clean(text)
                liveDraw()
            }

            override fun state(text: String) {
                stateView.text = text
                mark()
            }
        })
        toggle.setOnClickListener {
            val l = liveText ?: return@setOnClickListener
            if (l.on) l.stop() else l.start()
            mark()
        }
        findViewById<Button>(R.id.live_copy).setOnClickListener {
            val text = liveReport()
            if (text.isEmpty()) {
                Toast.makeText(this, R.string.live_empty, Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }
            try {
                getSystemService(ClipboardManager::class.java)?.setPrimaryClip(ClipData.newPlainText(getString(R.string.app_name), text))
                Toast.makeText(this, R.string.live_copied, Toast.LENGTH_SHORT).show()
            } catch (e: RuntimeException) {
                Toast.makeText(this, getString(R.string.save_failed, e.message ?: "clipboard"), Toast.LENGTH_LONG).show()
            }
        }
        findViewById<Button>(R.id.live_save).setOnClickListener {
            val text = liveReport()
            if (text.isEmpty()) {
                Toast.makeText(this, R.string.live_empty, Toast.LENGTH_SHORT).show()
                return@setOnClickListener
            }
            val stamp = java.text.SimpleDateFormat("yyyyMMdd-HHmm", java.util.Locale.US).format(java.util.Date())
            askSave("live-text-$stamp.txt", "text/plain", text + "\n")
        }
        findViewById<Button>(R.id.live_clear).setOnClickListener {
            liveLines.clear()
            liveCalls.clear()
            livePartial = ""
            liveDraw()
        }
    }

    private fun liveReport(): String {
        val lines = liveLines.text()
        if (lines.isEmpty()) return ""
        val calls = liveCalls.report()
        return if (calls.isEmpty()) lines else calls + "\n\n" + lines
    }

    private fun liveDraw() {
        val calls = findViewById<TextView>(R.id.live_calls)
        calls.visibility = if (liveCalls.size > 0) View.VISIBLE else View.GONE
        calls.text = getString(R.string.live_heard, liveCalls.summary())
        val tv = findViewById<TextView>(R.id.live_lines)
        val sc = findViewById<ScrollView>(R.id.live_scroll)
        val atEnd = !sc.canScrollVertically(1)
        val sb = SpannableStringBuilder(liveLines.text())
        if (livePartial.isNotEmpty()) {
            if (sb.isNotEmpty()) sb.append('\n')
            val st = sb.length
            sb.append(livePartial)
            sb.setSpan(ForegroundColorSpan(getColor(R.color.muted)), st, sb.length, Spannable.SPAN_EXCLUSIVE_EXCLUSIVE)
        }
        tv.text = sb
        if (atEnd) sc.post { sc.fullScroll(View.FOCUS_DOWN) }
    }

    private fun askNotifications() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        if (checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) == PackageManager.PERMISSION_GRANTED) return
        runOnUiThread { requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQ_NOTIFY) }
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        web.saveState(outState)
    }

    override fun onDestroy() {
        if (liveText?.on == true) liveText?.stop()
        certDialog?.dismiss()
        dropPopup()
        if (::lh.isInitialized) lh.destroy()
        if (isFinishing && ::node.isInitialized && Talk.nodeId == node.id) Talk.close(this)
        if (::web.isInitialized) {
            web.stopLoading()
            web.destroy()
        }
        super.onDestroy()
    }

    private fun lhShown(on: Boolean) {
        if (Build.VERSION.SDK_INT >= 33) {
            val d = onBackInvokedDispatcher
            val old = backCallback as? android.window.OnBackInvokedCallback
            if (old != null) d.unregisterOnBackInvokedCallback(old)
            backCallback = null
            if (on) {
                val cb = android.window.OnBackInvokedCallback { lh.hide() }
                d.registerOnBackInvokedCallback(android.window.OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb)
                backCallback = cb
            }
        }
        if (::web.isInitialized) web.evaluateJavascript("window.ntAppLh && window.ntAppLh($on)", null)
    }

    override fun onKeyDown(keyCode: Int, event: android.view.KeyEvent): Boolean {
        if (Build.VERSION.SDK_INT < 33 && keyCode == android.view.KeyEvent.KEYCODE_BACK && ::lh.isInitialized && lh.shown) {
            lh.hide()
            return true
        }
        return super.onKeyDown(keyCode, event)
    }

    private fun load() {
        if (::lh.isInitialized) lh.reset()
        error.visibility = View.GONE
        val base = NodeStore.get(this, node.id) ?: node
        Thread({
            val routed = NodeRoute.pick(base)
            runOnUiThread {
                if (isDestroyed || isFinishing) return@runOnUiThread
                node = routed
                title = if (routed.viaAway) getString(R.string.title_away, routed.title) else routed.title
                if (routed.https && routed.pin.isEmpty() && !routed.viaAway && !routed.viaLan) web.clearSslPreferences()
                web.loadUrl(routed.origin + "/")
            }
        }, "nt-route").apply { isDaemon = true }.start()
    }

    private fun learnAway() {
        val now = System.currentTimeMillis()
        if (node.viaAway || node.viaLan || now - learnAt < LEARN_GAP_MS) return
        learnAt = now
        val id = node.id
        val home = node
        val certPin = if (home.https && home.pin.isEmpty()) Certs.der(web.certificate)?.let { Certs.fingerprint(it) }.orEmpty() else ""
        Thread({
            val cookie = try {
                CookieManager.getInstance().getCookie(home.origin)
            } catch (e: RuntimeException) {
                null
            }
            val stored = NodeStore.get(this, id) ?: return@Thread
            val changed = AwayLearn.apply(stored, AwayLearn.fetch(home, cookie))
            if (changed != null) NodeStore.put(this, changed)
            val withLan = LanLearn.apply(changed ?: stored, LanLearn.fetch(home, cookie), certPin)
            if (withLan != null) NodeStore.put(this, withLan)
        }, "nt-away").apply { isDaemon = true }.start()
    }

    private fun reopen() {
        val again = Intent(this, TalkerActivity::class.java).putExtra(EXTRA_NODE, node.id)
        finish()
        startActivity(again)
    }

    private fun showError(text: String) {
        findViewById<TextView>(R.id.error_text).text = getString(R.string.load_failed, node.origin, text)
        error.visibility = View.VISIBLE
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun setup() {
        CookieManager.getInstance().setAcceptCookie(true)
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            mediaPlaybackRequiresUserGesture = false
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(true)
            javaScriptCanOpenWindowsAutomatically = true
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            userAgentString = "$userAgentString NodeTalkerApp/${BuildConfig.VERSION_NAME}"
        }
        web.addJavascriptInterface(Bridge(), "NodeTalkerApp")
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame || node.sameOrigin(request.url)) return false
                if (node.httpsUpgrade(request.url)) {
                    node = (NodeStore.get(this@TalkerActivity, node.id) ?: node).copy(https = true, pin = "")
                    NodeStore.put(this@TalkerActivity, node)
                    view.clearSslPreferences()
                    return false
                }
                if (!isWeb(request.url)) return true
                openExternal(request.url)
                return true
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, err: SslError) {
                checkCert(handler, err)
            }

            override fun onPageFinished(view: WebView, url: String?) {
                sendState()
                learnAway()
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                renderGone = true
                showError(getString(R.string.page_stopped))
                return true
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, err: WebResourceError) {
                if (request.isForMainFrame) showError(err.description.toString())
            }
        }
        web.webChromeClient = object : WebChromeClient() {
            override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean {
                if (!isUserGesture) return false
                dropPopup()
                val child = WebView(this@TalkerActivity)
                child.webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(v: WebView, request: WebResourceRequest): Boolean {
                        if (isWeb(request.url)) {
                            openExternal(request.url)
                            web.post { dropPopup() }
                        }
                        return true
                    }
                }
                popup = child
                val transport = resultMsg.obj as WebView.WebViewTransport
                transport.webView = child
                resultMsg.sendToTarget()
                web.postDelayed({ if (popup === child) dropPopup() }, 15000)
                return true
            }

            override fun onCloseWindow(window: WebView) {
                if (popup === window) dropPopup()
            }

            override fun onPermissionRequest(request: PermissionRequest) {
                runOnUiThread { askMic(request) }
            }

            override fun onShowFileChooser(view: WebView, callback: ValueCallback<Array<Uri>>, params: FileChooserParams): Boolean {
                fileCallback?.onReceiveValue(null)
                fileCallback = callback
                return try {
                    @Suppress("DEPRECATION")
                    startActivityForResult(params.createIntent(), REQ_FILE)
                    true
                } catch (e: ActivityNotFoundException) {
                    fileCallback = null
                    false
                }
            }
        }
        web.setDownloadListener { url, _, disposition, mime, _ ->
            val uri = Uri.parse(url)
            if (!node.sameOrigin(uri)) {
                openExternal(uri)
                return@setDownloadListener
            }
            pendingDownload = url
            val name = URLUtil.guessFileName(url, disposition, mime)
            val pick = Intent(Intent.ACTION_CREATE_DOCUMENT).addCategory(Intent.CATEGORY_OPENABLE)
                .setType(mime?.takeIf { it.isNotBlank() } ?: "application/octet-stream")
                .putExtra(Intent.EXTRA_TITLE, name)
            @Suppress("DEPRECATION")
            startActivityForResult(pick, REQ_SAVE)
        }
    }

    private fun checkCert(handler: SslErrorHandler, err: SslError) {
        if (node.viaLan) {
            val der = Certs.der(err.certificate)
            if (der != null && node.pin.isNotEmpty() && node.sameOrigin(Uri.parse(err.url)) && Certs.fingerprint(der) == node.pin) {
                handler.proceed()
            } else {
                handler.cancel()
                showError(getString(R.string.cert_refused))
            }
            return
        }
        if (node.viaAway) {
            handler.cancel()
            showError(getString(R.string.cert_refused))
            return
        }
        if (!node.sameOrigin(Uri.parse(err.url))) {
            handler.cancel()
            return
        }
        val der = Certs.der(err.certificate)
        if (der == null) {
            handler.cancel()
            showError(getString(R.string.cert_unreadable))
            return
        }
        val fp = Certs.fingerprint(der)
        val current = NodeStore.get(this, node.id) ?: node
        if (current.pin == fp) {
            handler.proceed()
            return
        }
        val first = current.pin.isEmpty()
        certDialog?.dismiss()
        certDialog = AlertDialog.Builder(this)
            .setTitle(if (first) R.string.cert_first_title else R.string.cert_changed_title)
            .setMessage(getString(if (first) R.string.cert_first_body else R.string.cert_changed_body, node.title, Certs.pretty(fp)))
            .setCancelable(false)
            .setPositiveButton(if (first) R.string.trust else R.string.trust_new) { _, _ ->
                node = current.copy(pin = fp)
                NodeStore.put(this, node)
                handler.proceed()
            }
            .setNegativeButton(R.string.cancel) { _, _ ->
                handler.cancel()
                showError(getString(R.string.cert_refused))
            }
            .show()
    }

    private fun isWeb(uri: Uri): Boolean {
        val scheme = uri.scheme?.lowercase()
        return scheme == "http" || scheme == "https"
    }

    private fun dropPopup() {
        val old = popup ?: return
        popup = null
        old.stopLoading()
        old.destroy()
    }

    private fun openExternal(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (e: ActivityNotFoundException) {
            Toast.makeText(this, getString(R.string.no_browser, uri.toString()), Toast.LENGTH_LONG).show()
        }
    }

    private fun askMic(request: PermissionRequest) {
        val wantsMic = PermissionRequest.RESOURCE_AUDIO_CAPTURE in request.resources
        if (!wantsMic || !node.sameOrigin(request.origin)) {
            request.deny()
            return
        }
        if (checkSelfPermission(Manifest.permission.RECORD_AUDIO) == PackageManager.PERMISSION_GRANTED) {
            request.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
            return
        }
        micRequest?.deny()
        micRequest = request
        requestPermissions(arrayOf(Manifest.permission.RECORD_AUDIO), REQ_MIC)
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_BT) {
            val ok = grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED
            web.evaluateJavascript("window.ntAppBt && window.ntAppBt($ok)", null)
            return
        }
        if (requestCode == REQ_TALK_MIC) {
            if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) {
                web.evaluateJavascript("window.ntAppTalk && window.ntAppTalk({ev:'retry'})", null)
            }
            return
        }
        if (requestCode != REQ_MIC) return
        val r = micRequest ?: return
        micRequest = null
        if (grantResults.firstOrNull() == PackageManager.PERMISSION_GRANTED) {
            r.grant(arrayOf(PermissionRequest.RESOURCE_AUDIO_CAPTURE))
        } else {
            r.deny()
            Toast.makeText(this, R.string.mic_denied, Toast.LENGTH_LONG).show()
        }
    }

    @Deprecated("Activity result API")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        @Suppress("DEPRECATION")
        super.onActivityResult(requestCode, resultCode, data)
        when (requestCode) {
            REQ_FILE -> {
                fileCallback?.onReceiveValue(WebChromeClient.FileChooserParams.parseResult(resultCode, data))
                fileCallback = null
            }
            REQ_SAVE -> {
                val url = pendingDownload
                pendingDownload = null
                val dest = data?.data
                if (resultCode == RESULT_OK && url != null && dest != null) saveTo(url, dest)
            }
            REQ_SAVE_TEXT -> {
                val text = pendingText
                pendingText = null
                val dest = data?.data
                if (resultCode == RESULT_OK && text != null && dest != null) saveText(text, dest)
            }
        }
    }

    private fun saveText(text: String, dest: Uri) {
        Thread {
            val msg = try {
                val out = contentResolver.openOutputStream(dest) ?: throw IOException("can't write there")
                out.use { it.write(text.toByteArray(Charsets.UTF_8)) }
                getString(R.string.saved_file, dest.lastPathSegment ?: "")
            } catch (e: IOException) {
                getString(R.string.save_failed, e.message ?: e.javaClass.simpleName)
            } catch (e: RuntimeException) {
                getString(R.string.save_failed, e.message ?: e.javaClass.simpleName)
            }
            runOnUiThread { Toast.makeText(this, msg, Toast.LENGTH_LONG).show() }
        }.start()
    }

    private fun saveTo(url: String, dest: Uri) {
        val path = Uri.parse(url).let { (it.encodedPath ?: "/") + (it.encodedQuery?.let { q -> "?$q" } ?: "") }
        val cookie = CookieManager.getInstance().getCookie(node.origin)
        val n = node
        Thread {
            val msg = try {
                val c = NodeHttp.open(n, path, cookie)
                try {
                    if (c.responseCode != 200) throw IOException("HTTP ${c.responseCode}")
                    val out = contentResolver.openOutputStream(dest) ?: throw IOException("can't write there")
                    out.use { o -> c.inputStream.use { it.copyTo(o) } }
                } finally {
                    c.disconnect()
                }
                getString(R.string.saved_file, dest.lastPathSegment ?: "")
            } catch (e: IOException) {
                getString(R.string.save_failed, e.message ?: e.javaClass.simpleName)
            } catch (e: RuntimeException) {
                getString(R.string.save_failed, e.message ?: e.javaClass.simpleName)
            }
            runOnUiThread { Toast.makeText(this, msg, Toast.LENGTH_LONG).show() }
        }.start()
    }

    companion object {
        const val EXTRA_NODE = "node"
        private const val REQ_MIC = 1
        private const val LEARN_GAP_MS = 600000L
        private const val REQ_FILE = 2
        private const val REQ_SAVE = 3
        private const val REQ_NOTIFY = 4
        private const val REQ_TALK_MIC = 5
        private const val REQ_SAVE_TEXT = 6
        private const val REQ_BT = 7
        private const val MAX_COPY = 500000
    }
}
