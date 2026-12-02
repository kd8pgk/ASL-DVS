package io.github.kd8pgk.nullreader.reflow

import android.app.Activity
import android.os.Build
import android.os.Bundle
import android.view.ViewGroup
import android.webkit.WebView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class MainActivity : Activity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Work.sweep(cacheDir)
        val version = if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) WebView.getCurrentWebViewPackage()?.versionName else null
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        val pad = (16 * resources.displayMetrics.density).toInt()
        box.setPadding(pad, pad, pad, pad)
        box.fitsSystemWindows = true
        fun line(text: String, size: Float, color: Int) {
            val t = TextView(this)
            t.text = text
            t.textSize = size
            t.setTextColor(color)
            t.setPadding(0, 0, 0, pad)
            box.addView(t, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        line("Null Reader Reflow", 22f, resources.getColor(R.color.text, theme))
        line("A helper for Null Reader Mobile. It turns the pages of a PDF into reflowed text when you tap Reflow there. Nothing to set up: open a PDF in Null Reader and tap Reflow.", 15f, resources.getColor(R.color.muted, theme))
        line("It has no network access and keeps nothing: the PDF and the text it makes are deleted as soon as Null Reader has them. It only answers Null Reader, and only when both apps carry the expected signing keys.", 15f, resources.getColor(R.color.muted, theme))
        val ready = WebViewVersion.ok(version)
        line(
            if (ready) "Android System WebView $version: ready." else "Android System WebView ${version ?: "not found"}: too old. Update Android System WebView (version ${WebViewVersion.MIN_MAJOR} or newer) to use Reflow.",
            15f,
            resources.getColor(if (ready) R.color.green else R.color.amber, theme),
        )
        line("Reading PDFs uses pdf.js (Mozilla, Apache 2.0).", 13f, resources.getColor(R.color.muted, theme))
        val scroll = ScrollView(this)
        scroll.setBackgroundColor(resources.getColor(R.color.bg, theme))
        scroll.addView(box)
        setContentView(scroll)
    }
}
