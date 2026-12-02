package io.github.kd8pgk.nullreader.reflow

import android.app.Activity
import android.content.Intent
import android.graphics.Bitmap
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.WebResourceRequest
import android.webkit.WebResourceResponse
import android.webkit.WebSettings
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.LinearLayout
import android.widget.TextView
import java.io.BufferedWriter
import java.io.ByteArrayInputStream
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.io.OutputStreamWriter

class ReflowActivity : Activity() {
    companion object {
        const val EXTRA_PAGES = "pages"
        const val EXTRA_TITLE = "title"
        const val EXTRA_ERROR = "error"
    }

    private val ui = Handler(Looper.getMainLooper())
    private var web: WebView? = null
    private var status: TextView? = null
    private var writer: BufferedWriter? = null
    private var finished = false
    private var pages = 0
    private var title = ""
    private var lines = 0
    private var bytes = 0L

    private fun trusted(): Boolean {
        val caller = callingActivity?.packageName
        val d = intent?.data
        return Caller.packageOk(caller) && Signer.isOurs(this, caller, Signer.NULL_READER_CERT) &&
            Caller.dataOk(d?.scheme, d?.authority, d?.path)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Work.sweep(cacheDir)
        if (!trusted()) {
            setResult(RESULT_CANCELED)
            finish()
            return
        }
        val version = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) WebView.getCurrentWebViewPackage()?.versionName else null
        if (!WebViewVersion.ok(version)) {
            end(null, "webview")
            return
        }
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setBackgroundColor(resources.getColor(R.color.bg, theme))
        box.fitsSystemWindows = true
        val pad = (16 * resources.displayMetrics.density).toInt()
        box.setPadding(pad, pad, pad, pad)
        val t = TextView(this)
        t.text = "Reading the PDF…"
        t.textSize = 16f
        t.setTextColor(resources.getColor(R.color.text, theme))
        status = t
        box.addView(t)
        val cancel = Button(this)
        cancel.text = "Cancel"
        cancel.isAllCaps = false
        cancel.setOnClickListener { end(null, null) }
        box.addView(cancel)
        setContentView(box)
        val uri = intent.data!!
        Thread {
            val ok = copyDoc(uri)
            ui.post {
                if (finished) return@post
                if (ok) start(box) else end(null, "unreadable")
            }
        }.start()
    }

    private fun copyDoc(uri: Uri): Boolean = try {
        val file = File(Work.dir(cacheDir), Work.DOC)
        var total = 0L
        contentResolver.openInputStream(uri)?.use { input ->
            FileOutputStream(file).use { out ->
                val buf = ByteArray(64 * 1024)
                while (true) {
                    val n = input.read(buf)
                    if (n < 0) break
                    total += n
                    if (total > Lines.MAX_BYTES) return@use
                    out.write(buf, 0, n)
                }
            }
        } != null && total in 1..Lines.MAX_BYTES
    } catch (e: Exception) {
        false
    }

    private fun empty(code: Int = 404) = WebResourceResponse("text/plain", "utf-8", code, "Not Found", emptyMap(), ByteArrayInputStream(ByteArray(0)))

    @android.annotation.SuppressLint("SetJavaScriptEnabled", "JavascriptInterface")
    private fun start(box: LinearLayout) {
        val w = WebView(this)
        web = w
        val s = w.settings
        s.javaScriptEnabled = true
        s.allowFileAccess = false
        s.allowContentAccess = false
        s.setSupportMultipleWindows(false)
        s.javaScriptCanOpenWindowsAutomatically = false
        s.cacheMode = WebSettings.LOAD_NO_CACHE
        s.domStorageEnabled = false
        s.mixedContentMode = WebSettings.MIXED_CONTENT_NEVER_ALLOW
        w.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean = true

            override fun onPageStarted(view: WebView, url: String?, favicon: Bitmap?) {}

            override fun shouldInterceptRequest(view: WebView, request: WebResourceRequest): WebResourceResponse? {
                val u = request.url
                if (u.scheme != "https" || u.host != Routes.HOST) return empty()
                if (u.path == Routes.DOC) {
                    val f = File(File(cacheDir, Work.DIR), Work.DOC)
                    return if (f.isFile) WebResourceResponse("application/pdf", null, FileInputStream(f)) else empty()
                }
                val asset = Routes.assetFor(u.path) ?: return empty()
                return try {
                    val r = WebResourceResponse(Routes.mimeFor(asset), "utf-8", assets.open(asset))
                    if (asset == "engine/engine.html") r.responseHeaders = mapOf("Content-Security-Policy" to Routes.CSP)
                    r
                } catch (e: Exception) {
                    empty()
                }
            }
        }
        w.addJavascriptInterface(Bridge(), "Native")
        box.addView(w, LinearLayout.LayoutParams(1, 1))
        w.layoutParams = ViewGroup.LayoutParams(1, 1)
        val out = File(Work.dir(cacheDir), Work.OUT)
        writer = BufferedWriter(OutputStreamWriter(FileOutputStream(out), Charsets.UTF_8))
        w.loadUrl(Routes.PAGE)
    }

    private inner class Bridge {
        @JavascriptInterface
        fun pages(n: Int) {
            pages = n
        }

        @JavascriptInterface
        fun title(s: String?) {
            title = (s ?: "").take(200)
        }

        @JavascriptInterface
        fun progress(i: Int, n: Int) {
            ui.post { status?.text = "Reflowing page $i of $n…" }
        }

        @JavascriptInterface
        fun line(s: String?) {
            val w = writer ?: return
            if (!Lines.accept(s) || lines >= Lines.MAX_LINES || bytes + s!!.length > Lines.MAX_BYTES) {
                ui.post { end(null, "unreadable") }
                return
            }
            lines++
            bytes += s.length
            w.write(s)
            w.write("\n")
        }

        @JavascriptInterface
        fun done(n: Int) {
            try {
                writer?.close()
            } catch (_: Exception) {
            }
            writer = null
            ui.post { if (lines > 0) end(Intent().putExtra(EXTRA_PAGES, pages).putExtra(EXTRA_TITLE, title).setData(ResultProvider.URI), null) else end(null, "empty") }
        }

        @JavascriptInterface
        fun fail(code: String?) {
            ui.post { end(null, Lines.code(code)) }
        }
    }

    private fun end(result: Intent?, error: String?) {
        if (finished) return
        finished = true
        try {
            writer?.close()
        } catch (_: Exception) {
        }
        writer = null
        web?.let {
            it.stopLoading()
            it.removeJavascriptInterface("Native")
            (it.parent as? ViewGroup)?.removeView(it)
            it.destroy()
        }
        web = null
        File(File(cacheDir, Work.DIR), Work.DOC).delete()
        if (result != null) {
            result.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
            setResult(RESULT_OK, result)
        } else {
            File(File(cacheDir, Work.DIR), Work.OUT).delete()
            setResult(RESULT_CANCELED, if (error != null) Intent().putExtra(EXTRA_ERROR, error) else null)
        }
        finish()
    }

    override fun onDestroy() {
        if (!finished) {
            writer?.close()
            web?.destroy()
            File(File(cacheDir, Work.DIR), Work.DOC).delete()
        }
        super.onDestroy()
    }
}
