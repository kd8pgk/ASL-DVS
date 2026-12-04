package io.github.kd8pgk.nullbrowser

import android.annotation.SuppressLint
import android.app.Activity
import android.Manifest
import android.content.ClipboardManager
import android.content.ContentValues
import android.os.Environment
import android.provider.MediaStore
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.os.Message
import android.view.KeyEvent
import android.view.View
import android.view.ViewGroup
import android.view.WindowInsets
import android.view.inputmethod.EditorInfo
import android.webkit.CookieManager
import android.webkit.GeolocationPermissions
import android.webkit.MimeTypeMap
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebStorage
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.ImageButton
import android.widget.TextView
import android.window.OnBackInvokedCallback
import android.window.OnBackInvokedDispatcher
import java.io.File
import java.io.FileOutputStream
import java.net.HttpURLConnection
import java.net.URL

private val FILENAME_RE = Regex("filename=\"?([^\";]+)\"?")
private val SCHEME_RE = Regex("^[a-z][a-z0-9+.-]*:", RegexOption.IGNORE_CASE)
private val SPACE_RE = Regex("\\s")
private const val MAX_REDIRECTS = 5

class BrowserActivity : Activity() {
    private var clearingClip = false
    private val clipGate = Gate()
    private val linkGate = Gate()
    private val clipGuard = ClipboardManager.OnPrimaryClipChangedListener {
        if (!clearingClip && !clipGate.armed()) {
            clearingClip = true
            runCatching { getSystemService(ClipboardManager::class.java)?.let { NoClip.clear(it) } }
            clearingClip = false
        }
    }
    private lateinit var web: WebView
    private lateinit var addr: EditText
    private lateinit var notice: TextView
    private lateinit var askBar: View
    private lateinit var askText: TextView
    private lateinit var askOpen: Button
    private lateinit var askCancel: Button
    private lateinit var blank: View
    private lateinit var errorView: View
    private lateinit var errorTitle: TextView
    private lateinit var errorBody: TextView
    private lateinit var errorMain: Button
    private lateinit var errorRetry: Button

    private val upgradedHosts = mutableSetOf<String>()
    private val allowHttp = mutableSetOf<String>()
    private var editing = false
    private var pending: Pending? = null
    private var lastMainError: String? = null
    private var loadingHost: String? = null
    private var customView: View? = null
    private var customCallback: WebChromeClient.CustomViewCallback? = null
    private var backCallback: Any? = null
    private var rendererGone = false
    private var shotWindow = false
    private var shotSeq = 0
    private var pendingShot: ShotRec? = null

    private class ShotRec(val file: File, val sha: String, val pages: Int)
    private lateinit var line: SlowLine
    private lateinit var pop: PopGuard
    private lateinit var popSheet: PopSheet
    private lateinit var viewGuard: ViewGuard
    private lateinit var dl: DlGuard
    private lateinit var keeper: SiteKeeper
    private lateinit var watchdog: Watchdog
    private lateinit var bmSheet: BookmarkSheet
    private val bookmarks = BookmarkList()
    private var leaveDialog: android.app.AlertDialog? = null

    @Volatile
    private var topSite = ""
    private lateinit var dlSheet: DlSheet
    private var storageWaiting: (() -> Unit)? = null
    private var popNoticed = false
    private var starvedActive = 0
    private lateinit var lineStatus: View
    private lateinit var lineText: TextView

    private class Pending(
        val kind: Kind,
        val name: String,
        val url: String,
        val cookie: String?,
        val userAgent: String,
    )

    @SuppressLint("SetJavaScriptEnabled")
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        wipe()
        setContentView(R.layout.activity_browser)

        web = findViewById(R.id.web)
        addr = findViewById(R.id.addr)
        notice = findViewById(R.id.notice)
        askBar = findViewById(R.id.askBar)
        askText = findViewById(R.id.askText)
        askOpen = findViewById(R.id.askOpen)
        askCancel = findViewById(R.id.askCancel)
        blank = findViewById(R.id.blank)
        errorView = findViewById(R.id.errorView)
        errorTitle = findViewById(R.id.errorTitle)
        errorBody = findViewById(R.id.errorBody)
        errorMain = findViewById(R.id.errorMain)
        errorRetry = findViewById(R.id.errorRetry)
        lineStatus = findViewById(R.id.lineStatus)
        lineText = findViewById(R.id.lineText)

        CookieManager.getInstance().setAcceptThirdPartyCookies(web, false)

        web.settings.javaScriptEnabled = true
        web.settings.domStorageEnabled = true
        web.settings.databaseEnabled = false
        web.settings.allowFileAccess = false
        web.settings.allowContentAccess = false
        web.settings.setGeolocationEnabled(false)
        web.settings.mediaPlaybackRequiresUserGesture = true
        web.settings.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        web.settings.setSupportMultipleWindows(true)
        web.settings.javaScriptCanOpenWindowsAutomatically = false
        web.settings.userAgentString = LessInfo.userAgent(web.settings.userAgentString)
        line = SlowLine(web) { renderLine() }
        pop = PopGuard(web, { showNotice(it) }) { if (::popSheet.isInitialized) popSheet.refresh() }
        keeper = SiteKeeper(web)
        watchdog = Watchdog { site, why -> runOnUiThread { flagSite(site, why) } }
        popSheet = PopSheet(this, pop, { chooseBlockList() }, { siteInfo() }, { toggleSite() })
        bmSheet = BookmarkSheet(this, bookmarks, { navigate(it) }) { chooseBookmarks() }
        pop.onPicked = { popSheet.show() }
        viewGuard = ViewGuard(web) { }
        viewGuard.userAgent = web.settings.userAgentString
        viewGuard.imagesOn = { line.images }
        dl = DlGuard(web, { showNotice(it) }, { bytes, name, mime -> writeToDownloads(bytes, name, mime) }) { runOnUiThread { if (::dlSheet.isInitialized) dlSheet.refresh() } }
        dl.userAgent = web.settings.userAgentString
        dl.onFakeFile = { href -> watchdog.noteFakeFile(Sites.siteOfHost(Sites.hostOfUrl(href))) }
        dlSheet = DlSheet(
            this, dl, { href -> withStorage { dl.downloadOne(href) } }, { withStorage { dl.downloadAll() } }, { dl.scan(true) },
            canSend = { HandOff.installed(this) },
            onSend = { urls -> showNotice(HandOff.send(this, urls)) },
            onSendPage = { showNotice(HandOff.send(this, listOf(web.url))) },
            onSendSigned = { href -> showNotice(HandOff.sendWithSignIn(this, href, android.webkit.CookieManager.getInstance().getCookie(href))) },
        )
        findViewById<FrameLayout>(R.id.titleHost).addView(Chrome.titleLine(this, getString(R.string.app_name)))
        web.setOnLongClickListener { holdOnPage() }
        NoClip.armed = { clipGate.armed() }
        NoClip.used = { kind -> if (kind == "paste") runOnUiThread { clipOff() } }
        notice.setOnClickListener { if (clipGate.armed() || linkGate.armed()) gatesOff() else notice.visibility = View.GONE }

        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame) return false
                val url = request.url
                if (url.scheme != "http" && url.scheme != "https") return true
                val chosen = !request.isRedirect && !Sites.sameDocument(view.url, url.toString())
                if (chosen && !linkGate.armed()) {
                    showNotice(getString(R.string.links_off))
                    return true
                }
                val target = url.host ?: ""
                val here = Sites.hostOfUrl(view.url)
                val listed = pop.blockedBy(target)
                if (listed.isNotEmpty()) {
                    pop.logPop("jump", Sites.siteOfHost(here), target, "blocked")
                    pop.noteBlocked(listed)
                    showNotice("Blocked a jump to $target (it is on your block list).")
                    return true
                }
                if (here.isNotEmpty() && Sites.siteOfHost(target) != Sites.siteOfHost(here)) {
                    if (!request.isRedirect) {
                        pop.logPop("jump", Sites.siteOfHost(here), target, "asked")
                        askLeave(here, url.toString())
                        return true
                    }
                    pop.logPop("jump", Sites.siteOfHost(here), target, "went")
                }
                if (chosen) linkUsed()
                val up = upgradeIfNeeded(url)
                if (up != null) {
                    view.loadUrl(up, extraHeaders())
                    return true
                }
                if (line.saveData && request.method == "GET" && !request.isRedirect) {
                    view.loadUrl(url.toString(), extraHeaders())
                    return true
                }
                return false
            }

            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? = noteRequest(request) ?: pop.intercept(request) ?: viewGuard.interceptPicture(request) ?: viewGuard.interceptMain(request) ?: line.intercept(request)

            override fun onPageCommitVisible(view: WebView, url: String) {
                pop.applyCss(view, url)
                line.pageVisible()
            }

            override fun onPageStarted(view: WebView, url: String, favicon: Bitmap?) {
                loadingHost = Uri.parse(url).host
                hideError()
                pop.resetPage()
                dl.resetPage()
                topSite = Sites.siteOfHost(Sites.hostOfUrl(url))
                keeper.applyThirdParty(topSite)
                popNoticed = false
                view.evaluateJavascript(NoClip.js(clipGate.armed()), null)
                view.evaluateJavascript(LessInfo.JS, null)
                pop.applyCss(view, url)
                line.pageStarted(url)
            }

            override fun onPageFinished(view: WebView, url: String) {
                view.evaluateJavascript(NoClip.js(clipGate.armed()), null)
                view.evaluateJavascript(LessInfo.JS, null)
                pop.applyCss(view, url)
                dl.scan(dlSheet.isShowing())
                line.pageFinished()
                refreshUi()
            }

            override fun doUpdateVisitedHistory(view: WebView, url: String, isReload: Boolean) {
                refreshUi()
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, error: WebResourceError) {
                if (!request.isForMainFrame) return
                val url = request.url
                lastMainError = url.toString()
                val host = url.host ?: ""
                if (url.scheme == "https" && upgradedHosts.contains(host)) {
                    showNoHttps(host, url.buildUpon().scheme("http").build().toString())
                } else {
                    showLoadError(error.description?.toString() ?: "It did not load.")
                }
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, error: SslError) {
                handler.cancel()
                val host = Uri.parse(error.url).host
                if (host != null && host == loadingHost) showCertError(host)
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                rendererGone = true
                recreate()
                return true
            }
        }

        web.webChromeClient = object : WebChromeClient() {
            override fun onGeolocationPermissionsShowPrompt(origin: String, callback: GeolocationPermissions.Callback) {
                callback.invoke(origin, false, false)
            }

            override fun onPermissionRequest(request: PermissionRequest) {
                request.deny()
            }

            override fun onCreateWindow(view: WebView, isDialog: Boolean, isUserGesture: Boolean, resultMsg: Message): Boolean {
                val from = Sites.siteOfHost(Sites.hostOfUrl(view.url))
                if (!isUserGesture && starvedActive >= MAX_STARVED) {
                    pop.logPop("window", from, "", "dropped")
                    watchdog.notePopupCapped(from)
                    return false
                }
                val temp = WebView(this@BrowserActivity)
                temp.settings.javaScriptEnabled = false
                temp.settings.allowFileAccess = false
                temp.settings.allowContentAccess = false
                var gone = false
                val closeTemp = {
                    if (!gone) {
                        gone = true
                        if (!isUserGesture) starvedActive -= 1
                        temp.post { temp.destroy() }
                    }
                }
                if (!isUserGesture) {
                    starvedActive += 1
                    temp.postDelayed({ closeTemp() }, STARVE_MS)
                    if (!popNoticed) {
                        popNoticed = true
                        showNotice(getString(R.string.popup_dropped))
                    }
                }
                temp.webViewClient = object : WebViewClient() {
                    override fun shouldOverrideUrlLoading(v: WebView, request: WebResourceRequest): Boolean {
                        val host = request.url.host ?: ""
                        val listed = pop.blockedBy(host)
                        if (!isUserGesture) {
                            pop.logPop("window", from, host, if (listed.isNotEmpty()) "blocked" else "dropped")
                            if (listed.isNotEmpty()) pop.noteBlocked(listed)
                        } else if (listed.isNotEmpty()) {
                            pop.logPop("window", from, host, "blocked")
                            pop.noteBlocked(listed)
                            showNotice("Blocked a pop-up to $host (it is on your block list).")
                        } else if (request.url.scheme == "http" || request.url.scheme == "https") {
                            if (linkGate.armed()) jump(request.url.toString()) else showNotice(getString(R.string.links_off))
                        }
                        closeTemp()
                        return true
                    }

                    override fun shouldInterceptRequest(v: WebView, request: WebResourceRequest): WebResourceResponse? {
                        if (isUserGesture) return null
                        val host = request.url.host ?: ""
                        if (request.isForMainFrame) {
                            val listed = pop.blockedBy(host)
                            pop.logPop("window", from, host, if (listed.isNotEmpty()) "blocked" else "dropped")
                            if (listed.isNotEmpty()) pop.noteBlocked(listed)
                        }
                        return WebResourceResponse("text/plain", "utf-8", 403, "Dropped", emptyMap(), java.io.ByteArrayInputStream(ByteArray(0)))
                    }
                }
                val transport = resultMsg.obj as WebView.WebViewTransport
                transport.webView = temp
                resultMsg.sendToTarget()
                return true
            }

            override fun onShowCustomView(view: View, callback: CustomViewCallback) {
                if (customView != null) {
                    callback.onCustomViewHidden()
                    return
                }
                customView = view
                customCallback = callback
                (window.decorView as FrameLayout).addView(
                    view,
                    FrameLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.MATCH_PARENT),
                )
                if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
                    window.insetsController?.hide(WindowInsets.Type.systemBars())
                }
                syncBack()
            }

            override fun onHideCustomView() {
                exitFullscreen()
            }
        }

        web.setDownloadListener { url, userAgent, contentDisposition, mimeType, _ ->
            val raw = safeName(guessFileName(url, contentDisposition))
            val kind = classify(mimeType, raw)
            if (kind == null) {
                showNotice(getString(R.string.downloads_off))
                return@setDownloadListener
            }
            if (pending != null || pendingShot != null) {
                showNotice("Answer the question about the other file first.")
                return@setDownloadListener
            }
            val mimeExt = MimeTypeMap.getSingleton().getExtensionFromMimeType(mimeType?.substringBefore(';')?.trim())
            val name = withExtension(raw, kind, mimeExt)
            val cookie = CookieManager.getInstance().getCookie(url)
            pending = Pending(kind, name, url, cookie, userAgent)
            askText.text = getString(R.string.ask_open_file, name, kindLabel(kind), appLabel(kind))
            askOpen.isEnabled = true
            askCancel.isEnabled = true
            askBar.visibility = View.VISIBLE
        }

        askOpen.setOnClickListener { if (pendingShot != null) saveShot() else answerPending(true) }
        askCancel.setOnClickListener { if (pendingShot != null) discardShot() else answerPending(false) }

        findViewById<ImageButton>(R.id.back).setOnClickListener { if (web.canGoBack()) web.goBack() }
        findViewById<ImageButton>(R.id.forward).setOnClickListener { if (web.canGoForward()) web.goForward() }
        findViewById<ImageButton>(R.id.reload).setOnClickListener { web.reload() }
        findViewById<ImageButton>(R.id.home).setOnClickListener { wipeAll() }
        errorRetry.setOnClickListener { lastMainError?.let { navigate(it) } ?: web.reload() }
        findViewById<View>(R.id.menuBtn).setOnClickListener { showMenu(it) }
        findViewById<Button>(R.id.lineStop).setOnClickListener { line.stop() }
        renderLine()

        addr.setOnEditorActionListener { _, actionId, event ->
            if (actionId == EditorInfo.IME_ACTION_GO || (event != null && event.keyCode == KeyEvent.KEYCODE_ENTER && event.action == KeyEvent.ACTION_DOWN)) {
                editing = false
                addr.clearFocus()
                go(addr.text.toString())
                true
            } else {
                false
            }
        }
        addr.setOnFocusChangeListener { _, has -> editing = has }

        goBlank()
    }

    private fun showMenu(anchor: View) {
        Chrome.showMenu(anchor, listOf(
            Chrome.Item({ getString(when (line.mode) {
                SlowMode.AUTO -> R.string.slow_auto
                SlowMode.ON -> R.string.slow_on
                SlowMode.OFF -> R.string.slow_off
            }) }, keepOpen = true) {
                line.setMode(when (line.mode) {
                    SlowMode.AUTO -> SlowMode.ON
                    SlowMode.ON -> SlowMode.OFF
                    SlowMode.OFF -> SlowMode.AUTO
                })
            },
            Chrome.Item({ getString(if (line.images) R.string.images_on else R.string.images_off) }, keepOpen = true) { line.setImages(!line.images) },
            Chrome.Item({ getString(if (line.saveData) R.string.save_data_on else R.string.save_data_off) }, keepOpen = true) { line.setSaveData(!line.saveData) },
            Chrome.Item({ getString(if (line.readAhead) R.string.read_ahead_on else R.string.read_ahead_off) }, keepOpen = true) { line.setReadAhead(!line.readAhead) },
            Chrome.Item({ getString(R.string.screenshot) }) { takeShot() },
            Chrome.Item({ getString(if (shotWindow) R.string.shot_window_on else R.string.shot_window_off) }, keepOpen = true) { shotWindow = !shotWindow },
            Chrome.Item({ getString(R.string.bookmarks) }) { bmSheet.show() },
            Chrome.Item({ getString(R.string.downloads) }) {
                dlSheet.show()
                if (dl.allowed) dl.scan(true)
            },
            Chrome.Item({ "View: " + ViewTier.SHORT[viewGuard.tier] }) { showViewDialog() },
            Chrome.Item({ getString(R.string.pop) }) { popSheet.show() },
            Chrome.Item({ getString(if (clipGate.armed()) R.string.clipboard_on else R.string.clipboard_off) }) { if (clipGate.armed()) clipOff() else clipOn() },
            Chrome.Item({ getString(if (linkGate.armed()) R.string.links_on else R.string.links_off_item) }) { if (linkGate.armed()) linkOff() else linkOn() },
        ))
    }

    private fun storageReady(): Boolean =
        Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q || checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) == android.content.pm.PackageManager.PERMISSION_GRANTED

    private fun withStorage(action: () -> Unit) {
        if (storageReady()) {
            action()
            return
        }
        storageWaiting = action
        requestPermissions(arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), REQ_DL_STORAGE)
    }

    private fun showViewDialog() {
        val pad = (16 * resources.displayMetrics.density).toInt()
        val box = android.widget.LinearLayout(this)
        box.orientation = android.widget.LinearLayout.VERTICAL
        box.setPadding(pad, pad / 2, pad, 0)
        val intro = TextView(this)
        intro.text = "Pictures only is the base. Each box turns more of the page back on, and ticks the ones above it. Changing it reloads the page."
        box.addView(intro)
        val keys = listOf("text" to "Text", "links" to "Links", "layout" to "The page's own layout, video and audio (still no scripts)", "scripts" to "Scripts (the full page)")
        val checks = keys.map { (_, label) -> CheckBox(this).also { it.text = label } }
        val label = TextView(this)
        var busy = false
        fun sync() {
            busy = true
            checks.forEachIndexed { i, c -> c.isChecked = viewGuard.tier >= i + 1 }
            busy = false
            label.text = ViewTier.LABELS[viewGuard.tier]
        }
        checks.forEachIndexed { i, c ->
            c.setOnCheckedChangeListener { _, on ->
                if (!busy) {
                    viewGuard.setTier(ViewTier.applyTick(viewGuard.tier, keys[i].first, on))
                    sync()
                }
            }
            box.addView(c)
        }
        box.addView(label)
        sync()
        android.app.AlertDialog.Builder(this).setTitle("View").setView(box).setPositiveButton("Close", null).show()
    }

    private fun upgradeIfNeeded(url: Uri): String? {
        val host = url.host ?: return null
        if (url.scheme != "http" || isPrivateHost(host) || allowHttp.contains(host)) return null
        upgradedHosts.add(host)
        return url.buildUpon().scheme("https").build().toString()
    }

    private fun navigate(target: String) {
        val uri = Uri.parse(target)
        val leaving = Sites.hostOfUrl(web.url)
        if (leaving.isNotEmpty() && Sites.siteOfHost(leaving) != Sites.siteOfHost(uri.host)) keeper.clearSite(leaving)
        hideError()
        blank.visibility = View.GONE
        web.visibility = View.VISIBLE
        web.loadUrl(upgradeIfNeeded(uri) ?: target, extraHeaders())
    }

    private fun extraHeaders(): Map<String, String> = if (line.saveData) mapOf("Save-Data" to "on") else emptyMap()

    private fun renderLine() {
        if (isDestroyed) return
        val text = line.status()
        lineText.text = text
        lineStatus.visibility = if (text.isEmpty()) View.GONE else View.VISIBLE
        findViewById<Button>(R.id.lineStop).visibility = if (line.busy()) View.VISIBLE else View.GONE
    }

    private fun exitFullscreen() {
        val v = customView ?: return
        (window.decorView as FrameLayout).removeView(v)
        customView = null
        customCallback?.onCustomViewHidden()
        customCallback = null
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.R) {
            window.insetsController?.show(WindowInsets.Type.systemBars())
        }
        syncBack()
    }

    private fun handleBack(): Boolean {
        if (customView != null) {
            exitFullscreen()
            return true
        }
        if (web.canGoBack()) {
            web.goBack()
            return true
        }
        return false
    }

    private fun syncBack() {
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.TIRAMISU) return
        val want = customView != null || web.canGoBack()
        val current = backCallback as OnBackInvokedCallback?
        if (want && current == null) {
            val cb = OnBackInvokedCallback { handleBack() }
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb)
            backCallback = cb
        } else if (!want && current != null) {
            onBackInvokedDispatcher.unregisterOnBackInvokedCallback(current)
            backCallback = null
        }
    }

    private fun quarantineDir(): File = File(cacheDir, "quarantine").apply { mkdirs() }

    private fun takeShot() {
        if (pending != null || pendingShot != null) {
            showNotice("Answer the question about the other file first.")
            return
        }
        shotSeq += 1
        val file = File(quarantineDir(), "shot-$shotSeq.pdf")
        askText.text = getString(R.string.shot_making)
        askOpen.isEnabled = false
        askCancel.isEnabled = false
        askBar.visibility = View.VISIBLE
        val done: (Boolean) -> Unit = { ok -> onShotMade(file, ok) }
        if (shotWindow) Screenshot.window(this, file, done) else Screenshot.page(web, file, done)
    }

    private fun onShotMade(file: File, ok: Boolean) {
        if (isDestroyed) return
        val bytes = if (ok && file.exists()) file.readBytes() else null
        val sha = bytes?.let { ShotCheck.sha256(it) } ?: ""
        val check = if (bytes != null) ShotCheck.check(bytes, sha) else ShotCheck.Result(false, "the screenshot could not be made")
        if (!check.ok) {
            file.delete()
            askBar.visibility = View.GONE
            showNotice("The screenshot was not saved: ${check.reason}.")
            return
        }
        pendingShot = ShotRec(file, sha, check.pages)
        val kb = maxOf(1L, bytes!!.size / 1024L)
        askText.text = getString(R.string.shot_ask, kb, check.pages)
        askOpen.isEnabled = true
        askCancel.isEnabled = true
    }

    private fun discardShot() {
        val rec = pendingShot ?: return
        pendingShot = null
        rec.file.delete()
        askBar.visibility = View.GONE
    }

    private fun saveShot() {
        val rec = pendingShot ?: return
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != android.content.pm.PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), REQ_SHOT_STORAGE)
            return
        }
        askOpen.isEnabled = false
        askCancel.isEnabled = false
        askText.text = getString(R.string.shot_saving)
        Thread {
            val result = try {
                val bytes = rec.file.readBytes()
                val check = ShotCheck.check(bytes, rec.sha)
                if (!check.ok) throw IllegalStateException(check.reason)
                writeToDownloads(bytes, ShotCheck.downloadName(System.currentTimeMillis()))
            } catch (e: Exception) {
                null
            }
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                discardShot()
                showNotice(if (result != null) getString(R.string.shot_saved, result) else getString(R.string.shot_failed))
            }
        }.start()
    }

    @Suppress("DEPRECATION")
    private fun writeToDownloads(bytes: ByteArray, name: String, mime: String = "application/pdf"): String? {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) {
            val values = ContentValues().apply {
                put(MediaStore.Downloads.DISPLAY_NAME, name)
                put(MediaStore.Downloads.MIME_TYPE, mime)
                put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
                put(MediaStore.Downloads.IS_PENDING, 1)
            }
            val uri = contentResolver.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
            contentResolver.openOutputStream(uri)?.use { it.write(bytes) } ?: return null
            val done = ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }
            contentResolver.update(uri, done, null, null)
            return name
        }
        val dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
        if (!dir.exists() && !dir.mkdirs()) return null
        val unique = ShotCheck.uniqueName(name) { File(dir, it).exists() } ?: return null
        val tmp = File(dir, ".nb-partial-" + System.nanoTime())
        tmp.writeBytes(bytes)
        if (!tmp.renameTo(File(dir, unique))) {
            tmp.delete()
            return null
        }
        return unique
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode == REQ_DL_STORAGE) {
            val action = storageWaiting
            storageWaiting = null
            if (grantResults.isNotEmpty() && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) action?.invoke() else showNotice("Saving a file needs storage permission. It was not kept.")
            return
        }
        if (requestCode != REQ_SHOT_STORAGE || pendingShot == null) return
        if (grantResults.isNotEmpty() && grantResults[0] == android.content.pm.PackageManager.PERMISSION_GRANTED) {
            saveShot()
        } else {
            discardShot()
            showNotice(getString(R.string.shot_needs_storage))
        }
    }

    private fun answerPending(open: Boolean) {
        val rec = pending ?: return
        if (!open) {
            askBar.visibility = View.GONE
            pending = null
            return
        }
        askText.text = getString(R.string.ask_open_file, rec.name, kindLabel(rec.kind), appLabel(rec.kind)) + " Loading…"
        askOpen.isEnabled = false
        askCancel.isEnabled = false
        Thread {
            val file = fetchDownload(rec)
            val ok = file != null && contentMatches(rec.kind, readHead(file))
            if (file != null && !ok) {
                file.delete()
                watchdog.noteFakeFile(Sites.siteOfHost(Sites.hostOfUrl(rec.url)))
            }
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                pending = null
                askBar.visibility = View.GONE
                when {
                    file == null -> showNotice("${rec.name} could not be fetched.")
                    !ok -> showNotice(getString(R.string.not_really, rec.name, kindLabel(rec.kind)))
                    else -> openFile(file, rec.kind)
                }
            }
        }.start()
    }

    private fun readHead(file: File): ByteArray = file.inputStream().use { input ->
        val buf = ByteArray(64)
        var n = 0
        while (n < buf.size) {
            val r = input.read(buf, n, buf.size - n)
            if (r < 0) break
            n += r
        }
        buf.copyOf(n)
    }

    private fun fetchDownload(rec: Pending): File? {
        var url = URL(rec.url)
        var hops = 0
        val out = File(downloadsDir(cacheDir), "${System.currentTimeMillis()}-${rec.name}")
        var got = 0L
        var expected = -1L
        var validator = ""
        var tries = 0
        while (true) {
            val c = try {
                url.openConnection() as HttpURLConnection
            } catch (e: Exception) {
                out.delete()
                return null
            }
            try {
                c.instanceFollowRedirects = false
                c.setRequestProperty("User-Agent", rec.userAgent)
                if (hops == 0) rec.cookie?.let { c.setRequestProperty("Cookie", it) }
                if (line.saveData) c.setRequestProperty("Save-Data", "on")
                if (got > 0) {
                    c.setRequestProperty("Range", "bytes=$got-")
                    if (validator.isNotEmpty()) c.setRequestProperty("If-Range", validator)
                }
                c.connectTimeout = 15000
                c.readTimeout = 30000
                val code = c.responseCode
                if (code in 300..399) {
                    val loc = c.getHeaderField("Location") ?: return null.also { out.delete() }
                    val next = URL(url, loc)
                    if (next.protocol != "https" && next.protocol != "http") return null.also { out.delete() }
                    if (url.protocol == "https" && next.protocol == "http") return null.also { out.delete() }
                    hops += 1
                    if (hops > MAX_REDIRECTS) return null.also { out.delete() }
                    url = next
                    continue
                }
                val append: Boolean
                if (code == 206 && got > 0) {
                    val r = Slow.parseContentRange(c.getHeaderField("Content-Range"))
                    if (r == null || r.start != got) {
                        got = 0
                        validator = ""
                        throw java.io.IOException("range mismatch")
                    }
                    if (r.total > 0) expected = r.total
                    append = true
                } else if (code in 200..299) {
                    got = 0
                    expected = c.contentLengthLong
                    append = false
                } else if (code >= 500 || code == 408 || code == 429) {
                    throw java.io.IOException("server busy")
                } else {
                    out.delete()
                    return null
                }
                if (expected > MAX_BYTES) {
                    out.delete()
                    return null
                }
                validator = c.getHeaderField("ETag") ?: c.getHeaderField("Last-Modified") ?: validator
                c.inputStream.use { input ->
                    FileOutputStream(out, append).use { output ->
                        val buf = ByteArray(64 * 1024)
                        while (true) {
                            val n = input.read(buf)
                            if (n < 0) break
                            if (got + n > MAX_BYTES) {
                                out.delete()
                                return null
                            }
                            output.write(buf, 0, n)
                            got += n
                        }
                    }
                }
                if (expected > 0 && got < expected) throw java.io.IOException("short body")
                return out
            } catch (e: java.io.IOException) {
                tries += 1
                if (tries > Slow.RETRIES) {
                    out.delete()
                    return null
                }
                try {
                    Thread.sleep(Slow.backoffMs(tries))
                } catch (_: InterruptedException) {
                    out.delete()
                    return null
                }
            } catch (e: Exception) {
                out.delete()
                return null
            } finally {
                c.disconnect()
            }
        }
    }

    private fun openFile(file: File, kind: Kind) {
        val uri = Uri.parse("content://io.github.kd8pgk.nullbrowser.fileprovider/${Uri.encode(file.name)}")
        val mime = MimeTypeMap.getSingleton().getMimeTypeFromExtension(file.extension.lowercase()) ?: when (kind) {
            Kind.PDF -> "application/pdf"
            Kind.AUDIO -> "audio/*"
            Kind.VIDEO -> "video/*"
        }
        val intent = Intent(Intent.ACTION_VIEW)
        intent.setDataAndType(uri, mime)
        intent.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        try {
            startActivity(intent)
        } catch (e: android.content.ActivityNotFoundException) {
            showNotice(getString(R.string.no_app, file.name))
        }
    }

    private fun guessFileName(url: String, contentDisposition: String?): String {
        contentDisposition?.let { FILENAME_RE.find(it) }?.groupValues?.get(1)?.let { return it }
        return Uri.parse(url).lastPathSegment ?: "file"
    }

    private fun go(text: String) {
        val t = text.trim()
        if (t.isEmpty()) {
            goBlank()
            return
        }
        if (SPACE_RE.containsMatchIn(t)) {
            showNotice("Type a web address, for example example.com. There is no search box.")
            return
        }
        val candidate = if (SCHEME_RE.containsMatchIn(t)) t else "https://$t"
        val uri = Uri.parse(candidate)
        if (uri.scheme != "http" && uri.scheme != "https") {
            showNotice("${uri.scheme} addresses are not opened here.")
            return
        }
        if (uri.host.isNullOrEmpty()) {
            showNotice("That is not a web address.")
            return
        }
        navigate(candidate)
    }

    @Suppress("DEPRECATION")
    private fun wipeAll() {
        pending = null
        askBar.visibility = View.GONE
        pop.resetRun()
        keeper.clearAllowed()
        watchdog.reset()
        leaveDialog?.dismiss()
        dl.wipe()
        gatesOff()
        line.clearAhead()
        line.stop()
        upgradedHosts.clear()
        allowHttp.clear()
        lastMainError = null
        web.stopLoading()
        web.clearHistory()
        web.clearCache(true)
        web.clearFormData()
        CookieManager.getInstance().removeAllCookies(null)
        CookieManager.getInstance().flush()
        WebStorage.getInstance().deleteAllData()
        downloadsDir(cacheDir).deleteRecursively()
        goBlank()
        showNotice(getString(R.string.wipe_done))
    }

    private fun goBlank() {
        hideError()
        web.loadUrl("about:blank")
        web.visibility = View.GONE
        blank.visibility = View.VISIBLE
        addr.setText("")
    }

    private fun refreshUi() {
        if (!editing) addr.setText(if (web.url == "about:blank") "" else web.url)
        syncBack()
    }

    private fun hideError() {
        errorView.visibility = View.GONE
    }

    private fun showNotice(text: String) {
        notice.text = text
        notice.visibility = View.VISIBLE
        notice.postDelayed({
            if (notice.text == text) {
                notice.visibility = View.GONE
                renderGates()
            }
        }, 6000)
    }

    private fun holdOnPage(): Boolean {
        val hit = web.hitTestResult
        val kind = hit.type
        val extra = hit.extra
        val isWeb = { u: String? -> u != null && (u.startsWith("http://") || u.startsWith("https://")) }
        when (kind) {
            WebView.HitTestResult.IMAGE_TYPE -> {
                if (!isWeb(extra)) return false
                offerSend(null, extra)
                return true
            }
            WebView.HitTestResult.SRC_ANCHOR_TYPE, WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE -> {
                val reply = object : android.os.Handler(mainLooper) {
                    override fun handleMessage(m: Message) {
                        val link = m.data.getString("url")
                        val image = m.data.getString("src")
                        offerSend(link.takeIf { isWeb(it) }, image.takeIf { kind == WebView.HitTestResult.SRC_IMAGE_ANCHOR_TYPE && isWeb(it) })
                    }
                }
                web.requestFocusNodeHref(reply.obtainMessage())
                return true
            }
        }
        return false
    }

    private fun offerSend(link: String?, image: String?) {
        if (isDestroyed) return
        val choices = ArrayList<Pair<String, String>>()
        if (link != null) choices.add("Link: ${HandOff.hostOf(link)}" to link)
        if (image != null) choices.add("Image: ${HandOff.hostOf(image)}" to image)
        if (choices.isEmpty()) return
        if (!HandOff.installed(this)) {
            showNotice("Null Downloader Mobile is not installed.")
            return
        }
        android.app.AlertDialog.Builder(this)
            .setTitle("Send to Null Downloader")
            .setItems(choices.map { it.first }.toTypedArray()) { _, i -> showNotice(HandOff.send(this, listOf(choices[i].second))) }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun renderGates() {
        if (isDestroyed) return
        val on = listOfNotNull(
            if (clipGate.armed()) "Clipboard is on for one use: cut or copy, then paste." else null,
            if (linkGate.armed()) "Links are on for one link: tap it." else null,
        )
        if (on.isEmpty()) return
        notice.text = on.joinToString(" ") + " Tap here to turn off."
        notice.visibility = View.VISIBLE
    }

    private fun gateTimer() {
        web.postDelayed({
            if (isDestroyed) return@postDelayed
            if (!clipGate.armed() && clipShown) clipOff()
            if (!linkGate.armed() && linkShown) linkOff()
        }, 61000)
    }

    private var clipShown = false
    private var linkShown = false

    private fun clearClip() {
        clearingClip = true
        runCatching { getSystemService(ClipboardManager::class.java)?.let { NoClip.clear(it) } }
        clearingClip = false
    }

    private fun clipOn() {
        clipGate.arm()
        clipShown = true
        web.evaluateJavascript(NoClip.js(true), null)
        renderGates()
        gateTimer()
    }

    private fun clipOff() {
        clipGate.disarm()
        clipShown = false
        web.evaluateJavascript(NoClip.js(false), null)
        clearClip()
        afterGates()
    }

    private fun linkOn() {
        linkGate.arm()
        linkShown = true
        renderGates()
        gateTimer()
    }

    private fun linkOff() {
        linkGate.disarm()
        linkShown = false
        afterGates()
    }

    private fun linkUsed() {
        if (linkGate.use()) linkOff()
    }

    private fun gatesOff() {
        if (clipGate.armed() || clipShown) clipOff()
        if (linkGate.armed() || linkShown) linkOff()
    }

    private fun afterGates() {
        if (clipGate.armed() || linkGate.armed()) {
            renderGates()
        } else {
            notice.visibility = View.GONE
        }
    }

    private fun showLoadError(message: String) {
        errorTitle.text = getString(R.string.load_failed_title)
        errorBody.text = message
        errorMain.visibility = View.GONE
        errorView.visibility = View.VISIBLE
        blank.visibility = View.GONE
    }

    private fun showNoHttps(host: String, plainUrl: String) {
        errorTitle.text = getString(R.string.no_https_title)
        errorBody.text = getString(R.string.no_https_body, host)
        errorMain.text = getString(R.string.open_anyway)
        errorMain.visibility = View.VISIBLE
        errorMain.setOnClickListener {
            allowHttp.add(host)
            navigate(plainUrl)
        }
        errorView.visibility = View.VISIBLE
        blank.visibility = View.GONE
    }

    private fun showCertError(host: String) {
        errorTitle.text = getString(R.string.cert_title)
        errorBody.text = getString(R.string.cert_body, host)
        errorMain.visibility = View.GONE
        errorView.visibility = View.VISIBLE
        blank.visibility = View.GONE
    }

    companion object {
        private const val REQ_SHOT_STORAGE = 71
        private const val REQ_POP_IMPORT = 72
        private const val REQ_DL_STORAGE = 73
        private const val REQ_BM_IMPORT = 74
        private const val MAX_STARVED = 3
        private const val STARVE_MS = 3000L
    }

    private fun noteRequest(request: WebResourceRequest): WebResourceResponse? {
        if (!request.isForMainFrame) {
            val host = request.url.host
            if (host != null && host != Gallery.PIC_HOST) watchdog.noteSubresource(topSite, host)
        }
        return null
    }

    private fun siteInfo(): Pair<String, Boolean> {
        val site = Sites.siteOfHost(Sites.hostOfUrl(web.url))
        return Pair(site, site.isNotEmpty() && keeper.isAllowed(site))
    }

    private fun toggleSite() {
        val site = Sites.siteOfHost(Sites.hostOfUrl(web.url))
        if (site.isEmpty()) return
        val on = keeper.toggle(site)
        showNotice(if (on) "Allowed $site until Null Browser closes: its data is kept when you leave it, and its third-party cookies are accepted." else "$site is no longer allowed.")
    }

    private fun flagSite(site: String, why: String) {
        if (isDestroyed || keeper.isAllowed(site)) return
        val here = Sites.hostOfUrl(web.url)
        keeper.clearSite(if (Sites.siteOfHost(here) == site) here else site)
        showNotice("Cleared $site's cookies and storage: it $why. The page stays open.")
    }

    private fun jump(url: String) {
        val here = Sites.hostOfUrl(web.url)
        if (here.isNotEmpty() && Sites.siteOfHost(Sites.hostOfUrl(url)) != Sites.siteOfHost(here)) {
            askLeave(here, url)
        } else {
            linkUsed()
            navigate(url)
        }
    }

    private fun askLeave(here: String, url: String) {
        if (isDestroyed || leaveDialog?.isShowing == true) return
        val cleared = if (keeper.isAllowed(Sites.siteOfHost(here))) "" else " Its cookies and storage are cleared."
        leaveDialog = android.app.AlertDialog.Builder(this)
            .setTitle("Leave $here for ${Sites.hostOfUrl(url)}?")
            .setMessage("You are leaving $here.$cleared")
            .setPositiveButton("Go") { _, _ ->
                linkUsed()
                navigate(url)
            }
            .setNegativeButton("Stay", null)
            .show()
    }

    private fun chooseBookmarks() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.type = "*/*"
        @Suppress("DEPRECATION")
        startActivityForResult(intent, REQ_BM_IMPORT)
    }

    private fun chooseBlockList() {
        val intent = Intent(Intent.ACTION_OPEN_DOCUMENT)
        intent.addCategory(Intent.CATEGORY_OPENABLE)
        intent.type = "*/*"
        @Suppress("DEPRECATION")
        startActivityForResult(intent, REQ_POP_IMPORT)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        if (resultCode != RESULT_OK || (requestCode != REQ_POP_IMPORT && requestCode != REQ_BM_IMPORT)) return
        val uri = data?.data ?: return
        val bookmarkImport = requestCode == REQ_BM_IMPORT
        val limit = if (bookmarkImport) Bookmarks.MAX_FILE_BYTES else BlockRules.MAX_FILE_BYTES
        Thread {
            val text = try {
                contentResolver.openInputStream(uri)?.use { input ->
                    val out = java.io.ByteArrayOutputStream()
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        out.write(buf, 0, n)
                        if (out.size() > limit) return@use null
                    }
                    out.toString("UTF-8")
                }
            } catch (e: Exception) {
                null
            }
            runOnUiThread {
                if (isDestroyed) return@runOnUiThread
                if (bookmarkImport) {
                    if (text == null) {
                        showNotice("That bookmarks file could not be read, or it is too big.")
                    } else {
                        val found = Bookmarks.parse(text)
                        val (added, full) = bookmarks.import(found)
                        showNotice(
                            if (added > 0) "$added bookmark${if (added == 1) "" else "s"} imported${if (full) " (the list is now full)" else ""}."
                            else if (full) "The bookmarks list is full."
                            else if (found.isNotEmpty()) "Those bookmarks were already imported."
                            else "No bookmarks were found in that file.",
                        )
                    }
                    bmSheet.show()
                } else {
                    if (text == null) showNotice("That block list could not be read, or it is too big.") else pop.importText(text)
                    popSheet.show()
                }
            }
        }.start()
    }

    @SuppressLint("GestureBackNavigation")
    override fun onBackPressed() {
        if (!handleBack()) super.onBackPressed()
    }

    override fun onResume() {
        super.onResume()
        getSystemService(ClipboardManager::class.java)?.addPrimaryClipChangedListener(clipGuard)
    }

    override fun onPause() {
        getSystemService(ClipboardManager::class.java)?.removePrimaryClipChangedListener(clipGuard)
        super.onPause()
    }

    private fun wipe() {
        File(cacheDir, "quarantine").deleteRecursively()
        CookieManager.getInstance().removeAllCookies(null)
        CookieManager.getInstance().flush()
        WebStorage.getInstance().deleteAllData()
        downloadsDir(cacheDir).deleteRecursively()
    }

    override fun onDestroy() {
        if (::popSheet.isInitialized) popSheet.dismiss()
        if (::dlSheet.isInitialized) dlSheet.dismiss()
        if (::bmSheet.isInitialized) bmSheet.dismiss()
        leaveDialog?.dismiss()
        if (::dl.isInitialized) dl.shutdown()
        if (::pop.isInitialized) pop.cancelPick()
        if (::line.isInitialized) line.shutdown()
        if (::web.isInitialized) {
            if (!rendererGone) {
                web.stopLoading()
                web.clearHistory()
                web.clearCache(true)
            }
            (web.parent as? ViewGroup)?.removeView(web)
            web.destroy()
        }
        wipe()
        super.onDestroy()
    }
}
