package io.github.kd8pgk.nodetalker

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.net.http.SslError
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.webkit.JavascriptInterface
import android.webkit.PermissionRequest
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebChromeClient
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.FrameLayout
import android.widget.LinearLayout
import android.widget.TextView
import android.widget.Toast

class LastHeardPane(
    private val act: Activity,
    private val box: FrameLayout,
    private val nodeOf: () -> Node,
    private val onShown: (Boolean) -> Unit,
) {
    private var web: WebView? = null
    private var target: LhTarget? = null
    private var last: LhTarget? = null
    private var errorView: View? = null
    private var errorText: TextView? = null
    private var certDialog: AlertDialog? = null
    var shown = false
        private set

    fun show(port: Int, https: Boolean, navCssPx: Double): Boolean {
        val t = LastHeardLink.target(nodeOf(), port, https) ?: return false
        last = t
        val lp = box.layoutParams as ViewGroup.MarginLayoutParams
        val bottom = (navCssPx.coerceIn(0.0, 400.0) * act.resources.displayMetrics.density).toInt()
        if (lp.bottomMargin != bottom) {
            lp.bottomMargin = bottom
            box.layoutParams = lp
        }
        if (web == null || target != t) {
            drop()
            target = t
            build().loadUrl(t.origin + "/")
        } else {
            web?.onResume()
        }
        if (!shown) {
            shown = true
            box.visibility = View.VISIBLE
            val w = box.width.takeIf { it > 0 } ?: act.resources.displayMetrics.widthPixels
            box.translationX = -w.toFloat()
            box.animate().translationX(0f).setDuration(SLIDE_MS).start()
            onShown(true)
        }
        return true
    }

    fun hide(animate: Boolean = true) {
        if (!shown) return
        shown = false
        certDialog?.dismiss()
        web?.onPause()
        val w = box.width.toFloat()
        if (animate && w > 0) {
            box.animate().translationX(-w).setDuration(SLIDE_MS).withEndAction {
                if (!shown) box.visibility = View.GONE
            }.start()
        } else {
            box.animate().cancel()
            box.visibility = View.GONE
        }
        onShown(false)
    }

    fun pause() {
        if (shown) web?.onPause()
    }

    fun resume() {
        if (shown) web?.onResume()
    }

    fun reset() {
        hide(false)
        drop()
    }

    fun destroy() {
        certDialog?.dismiss()
        drop()
    }

    private fun drop() {
        val old = web ?: return
        web = null
        target = null
        box.removeView(old)
        old.stopLoading()
        old.destroy()
        errorView?.visibility = View.GONE
    }

    inner class PaneBridge {
        @JavascriptInterface
        fun back() {
            act.runOnUiThread { hide() }
        }
    }

    @SuppressLint("SetJavaScriptEnabled")
    private fun build(): WebView {
        val v = WebView(act)
        v.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(false)
            javaScriptCanOpenWindowsAutomatically = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            userAgentString = "$userAgentString NodeTalkerApp/${BuildConfig.VERSION_NAME}"
        }
        v.setBackgroundColor(act.getColor(R.color.bg))
        v.addJavascriptInterface(PaneBridge(), "NtPane")
        v.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                val t = target ?: return true
                val u = request.url
                if (t.matches(u.scheme, u.host, u.port)) return false
                if (!request.isForMainFrame) return false
                val s = u.scheme?.lowercase()
                if (s == "http" || s == "https") openExternal(u)
                return true
            }

            override fun onPageFinished(view: WebView, url: String?) {
                errorView?.visibility = View.GONE
                view.evaluateJavascript(LastHeardLink.SWIPE_BACK, null)
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, err: SslError) {
                checkCert(handler, err)
            }

            override fun onReceivedError(view: WebView, request: WebResourceRequest, err: WebResourceError) {
                if (request.isForMainFrame) showError(err.description.toString())
            }

            override fun onRenderProcessGone(view: WebView, detail: RenderProcessGoneDetail): Boolean {
                act.runOnUiThread {
                    drop()
                    showError(act.getString(R.string.page_stopped))
                }
                return true
            }
        }
        v.webChromeClient = object : WebChromeClient() {
            override fun onPermissionRequest(request: PermissionRequest) {
                request.deny()
            }
        }
        v.setDownloadListener { _, _, _, _, _ -> }
        box.addView(v, 0, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        web = v
        return v
    }

    private fun checkCert(handler: SslErrorHandler, err: SslError) {
        val t = target
        val u = Uri.parse(err.url)
        if (t == null || !t.matches(u.scheme, u.host, u.port)) {
            handler.cancel()
            return
        }
        val der = Certs.der(err.certificate)
        if (der == null) {
            handler.cancel()
            showError(act.getString(R.string.cert_unreadable))
            return
        }
        val fp = Certs.fingerprint(der)
        val current = nodeOf()
        val stored = NodeStore.get(act, current.id)
        when (LastHeardLink.trust(current, stored, fp)) {
            LastHeardLink.Trust.PROCEED -> handler.proceed()
            LastHeardLink.Trust.REFUSE -> {
                handler.cancel()
                showError(act.getString(R.string.cert_refused))
            }
            LastHeardLink.Trust.ASK -> {
                val first = stored?.lhPin.isNullOrEmpty()
                certDialog?.dismiss()
                certDialog = AlertDialog.Builder(act)
                    .setTitle(if (first) R.string.lh_cert_first_title else R.string.cert_changed_title)
                    .setMessage(act.getString(if (first) R.string.lh_cert_first_body else R.string.lh_cert_changed_body, current.title, Certs.pretty(fp)))
                    .setCancelable(false)
                    .setPositiveButton(if (first) R.string.trust else R.string.trust_new) { _, _ ->
                        NodeStore.get(act, current.id)?.let { NodeStore.put(act, it.copy(lhPin = fp)) }
                        handler.proceed()
                    }
                    .setNegativeButton(R.string.cancel) { _, _ ->
                        handler.cancel()
                        showError(act.getString(R.string.cert_refused))
                    }
                    .show()
            }
        }
    }

    private fun showError(text: String) {
        val ev = errorView ?: buildError()
        errorText?.text = act.getString(R.string.lh_failed, last?.origin ?: act.getString(R.string.lh_name), text)
        ev.visibility = View.VISIBLE
        ev.bringToFront()
    }

    private fun buildError(): View {
        val d = act.resources.displayMetrics.density
        val col = LinearLayout(act).apply {
            orientation = LinearLayout.VERTICAL
            gravity = Gravity.CENTER
            setBackgroundColor(act.getColor(R.color.bg))
            setPadding((24 * d).toInt(), (24 * d).toInt(), (24 * d).toInt(), (24 * d).toInt())
            isClickable = true
        }
        val msg = TextView(act).apply {
            setTextColor(act.getColor(R.color.text))
            textSize = 15f
            gravity = Gravity.CENTER
        }
        col.addView(msg, LinearLayout.LayoutParams(LinearLayout.LayoutParams.MATCH_PARENT, LinearLayout.LayoutParams.WRAP_CONTENT))
        val row = LinearLayout(act).apply { orientation = LinearLayout.HORIZONTAL }
        val retry = Button(act).apply {
            text = act.getString(R.string.retry)
            minHeight = (48 * d).toInt()
            backgroundTintList = android.content.res.ColorStateList.valueOf(act.getColor(R.color.accent))
            setTextColor(act.getColor(R.color.accent_ink))
            setOnClickListener {
                errorView?.visibility = View.GONE
                val t = last
                val w = web
                if (t != null && w != null && target == t) w.loadUrl(t.origin + "/") else if (t != null) {
                    drop()
                    target = t
                    build().loadUrl(t.origin + "/")
                }
            }
        }
        val back = Button(act).apply {
            text = act.getString(R.string.lh_back)
            minHeight = (48 * d).toInt()
            setOnClickListener { hide() }
        }
        row.addView(retry)
        row.addView(back, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { marginStart = (12 * d).toInt() })
        col.addView(row, LinearLayout.LayoutParams(LinearLayout.LayoutParams.WRAP_CONTENT, LinearLayout.LayoutParams.WRAP_CONTENT).apply { topMargin = (16 * d).toInt() })
        box.addView(col, FrameLayout.LayoutParams(FrameLayout.LayoutParams.MATCH_PARENT, FrameLayout.LayoutParams.MATCH_PARENT))
        errorView = col
        errorText = msg
        return col
    }

    private fun openExternal(uri: Uri) {
        try {
            act.startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (e: ActivityNotFoundException) {
            Toast.makeText(act, act.getString(R.string.no_browser, uri.toString()), Toast.LENGTH_LONG).show()
        }
    }

    companion object {
        private const val SLIDE_MS = 220L
    }
}
