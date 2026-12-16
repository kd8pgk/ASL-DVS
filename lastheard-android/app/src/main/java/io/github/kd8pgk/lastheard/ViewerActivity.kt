package io.github.kd8pgk.lastheard

import android.annotation.SuppressLint
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.net.Uri
import android.net.http.SslError
import android.os.Build
import android.os.Bundle
import android.view.View
import android.view.WindowManager
import android.webkit.CookieManager
import android.webkit.RenderProcessGoneDetail
import android.webkit.SslErrorHandler
import android.webkit.WebResourceError
import android.webkit.WebResourceRequest
import android.webkit.WebView
import android.webkit.WebViewClient
import android.widget.Button
import android.widget.TextView
import android.widget.Toast
import android.window.OnBackInvokedCallback
import android.window.OnBackInvokedDispatcher

class ViewerActivity : Activity() {
    private lateinit var node: Node
    private lateinit var web: WebView
    private lateinit var error: View
    private var certDialog: AlertDialog? = null
    private var renderGone = false
    private var backCallback: OnBackInvokedCallback? = null

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        val n = NodeStore.get(this, intent.getStringExtra(EXTRA_NODE))
        if (n == null) {
            finish()
            return
        }
        node = n
        title = node.title
        setContentView(R.layout.activity_viewer)
        NodesActivity.fitInsets(findViewById(R.id.root))
        if (NodeStore.keepScreenOn(this)) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
        web = findViewById(R.id.web)
        error = findViewById(R.id.error)
        findViewById<Button>(R.id.retry).setOnClickListener { if (renderGone) reopen() else load() }
        findViewById<Button>(R.id.back).setOnClickListener { finish() }
        setup()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            val cb = OnBackInvokedCallback { goBack() }
            onBackInvokedDispatcher.registerOnBackInvokedCallback(OnBackInvokedDispatcher.PRIORITY_DEFAULT, cb)
            backCallback = cb
        }
        if (savedInstanceState == null || web.restoreState(savedInstanceState) == null) load()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        val n = NodeStore.get(this, intent.getStringExtra(EXTRA_NODE)) ?: return
        if (n.id == node.id) return
        setIntent(intent)
        node = n
        title = node.title
        load()
    }

    private fun goBack() {
        if (::web.isInitialized && error.visibility != View.VISIBLE && web.canGoBack()) web.goBack() else finish()
    }

    @SuppressLint("GestureBackNavigation")
    @Deprecated("Deprecated in Java")
    override fun onBackPressed() {
        goBack()
    }

    override fun onResume() {
        super.onResume()
        if (::web.isInitialized) web.onResume()
    }

    override fun onPause() {
        if (::web.isInitialized) web.onPause()
        CookieManager.getInstance().flush()
        super.onPause()
    }

    override fun onSaveInstanceState(outState: Bundle) {
        super.onSaveInstanceState(outState)
        if (::web.isInitialized) web.saveState(outState)
    }

    override fun onDestroy() {
        certDialog?.dismiss()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU) {
            backCallback?.let { onBackInvokedDispatcher.unregisterOnBackInvokedCallback(it) }
        }
        if (::web.isInitialized) {
            web.stopLoading()
            web.destroy()
        }
        super.onDestroy()
    }

    private fun load() {
        error.visibility = View.GONE
        node = NodeStore.get(this, node.id) ?: node
        title = node.title
        web.loadUrl(node.origin + "/")
    }

    private fun reopen() {
        val again = Intent(this, ViewerActivity::class.java).putExtra(EXTRA_NODE, node.id)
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
        web.setBackgroundColor(getColor(R.color.bg))
        web.settings.apply {
            javaScriptEnabled = true
            domStorageEnabled = true
            allowFileAccess = false
            allowContentAccess = false
            setSupportMultipleWindows(false)
            javaScriptCanOpenWindowsAutomatically = false
            mixedContentMode = android.webkit.WebSettings.MIXED_CONTENT_NEVER_ALLOW
            cacheMode = android.webkit.WebSettings.LOAD_NO_CACHE
            userAgentString = "$userAgentString LastHeardApp/${BuildConfig.VERSION_NAME}"
        }
        web.webViewClient = object : WebViewClient() {
            override fun shouldOverrideUrlLoading(view: WebView, request: WebResourceRequest): Boolean {
                if (!request.isForMainFrame || node.sameOrigin(request.url)) return false
                if (node.httpsUpgrade(request.url)) {
                    node = (NodeStore.get(this@ViewerActivity, node.id) ?: node).copy(https = true, pin = "")
                    NodeStore.put(this@ViewerActivity, node)
                    return false
                }
                if (Node.isWeb(request.url.scheme)) openExternal(request.url)
                return true
            }

            override fun onReceivedSslError(view: WebView, handler: SslErrorHandler, err: SslError) {
                checkCert(handler, err)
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
        web.setDownloadListener { url, _, _, _, _ ->
            val uri = Uri.parse(url)
            if (Node.isWeb(uri.scheme)) openExternal(uri)
        }
    }

    private fun checkCert(handler: SslErrorHandler, err: SslError) {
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

    private fun openExternal(uri: Uri) {
        try {
            startActivity(Intent(Intent.ACTION_VIEW, uri).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (e: ActivityNotFoundException) {
            Toast.makeText(this, getString(R.string.no_browser, uri.toString()), Toast.LENGTH_LONG).show()
        }
    }

    companion object {
        const val EXTRA_NODE = "node"
    }
}
