package io.github.kd8pgk.nullbrowser

import android.app.Activity
import android.app.AlertDialog
import android.app.Dialog
import android.graphics.Color
import android.graphics.Typeface
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.Button
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class DlSheet(
    private val activity: Activity,
    private val guard: DlGuard,
    private val onOne: (String) -> Unit,
    private val onAll: () -> Unit,
    private val onScan: () -> Unit,
    private val canSend: () -> Boolean = { false },
    private val onSend: (List<String>) -> Unit = {},
    private val onSendPage: () -> Unit = {},
    private val onSendSigned: (String) -> Unit = {},
) {
    private val dialog = Dialog(activity, R.style.Theme_NullBrowser)
    private val listBox = LinearLayout(activity)
    private val queueBox = LinearLayout(activity)
    private val noteView = TextView(activity)
    private val actions = LinearLayout(activity)
    private val body = LinearLayout(activity)

    private fun dp(n: Int): Int = (n * activity.resources.displayMetrics.density).toInt()

    private fun color(id: Int): Int = activity.resources.getColor(id, activity.theme)

    private fun text(value: String, size: Float, colorId: Int, bold: Boolean = false): TextView {
        val t = TextView(activity)
        t.text = value
        t.textSize = size
        t.setTextColor(color(colorId))
        if (bold) t.setTypeface(t.typeface, Typeface.BOLD)
        return t
    }

    private fun button(label: String, onClick: () -> Unit): Button {
        val b = Button(activity, null, android.R.attr.buttonStyleSmall)
        b.text = label
        b.isAllCaps = false
        b.minWidth = 0
        b.setOnClickListener { onClick() }
        return b
    }

    private fun section(title: String): LinearLayout {
        val box = LinearLayout(activity)
        box.orientation = LinearLayout.VERTICAL
        val t = text(title, 15f, R.color.amber, true)
        t.setPadding(0, dp(14), 0, dp(6))
        box.addView(t)
        return box
    }

    private fun row(title: String, sub: String, state: String, buttons: List<Pair<String, () -> Unit>>): View {
        val card = LinearLayout(activity)
        card.orientation = LinearLayout.VERTICAL
        card.setBackgroundColor(color(R.color.card))
        card.setPadding(dp(10), dp(8), dp(10), dp(8))
        val lp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        lp.bottomMargin = dp(6)
        card.layoutParams = lp
        card.addView(text(title, 14f, R.color.text))
        if (sub.isNotEmpty()) card.addView(text(sub, 12f, R.color.muted))
        if (state.isNotEmpty()) card.addView(text(state, 12f, R.color.amber))
        if (buttons.isNotEmpty()) {
            val scroll = HorizontalScrollView(activity)
            val line = LinearLayout(activity)
            line.orientation = LinearLayout.HORIZONTAL
            for ((label, fn) in buttons) line.addView(button(label, fn))
            scroll.addView(line)
            card.addView(scroll)
        }
        return card
    }

    private fun empty(message: String): View = text(message, 13f, R.color.muted).also { it.setPadding(0, 0, 0, dp(6)) }

    init {
        val root = LinearLayout(activity)
        root.orientation = LinearLayout.VERTICAL
        root.setBackgroundColor(color(R.color.bg))

        val head = LinearLayout(activity)
        head.orientation = LinearLayout.HORIZONTAL
        head.gravity = Gravity.CENTER_VERTICAL
        head.setBackgroundColor(color(R.color.bar))
        head.setPadding(dp(12), dp(8), dp(8), dp(8))
        head.addView(text("Downloads", 18f, R.color.amber, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        head.addView(button("Close") { dialog.dismiss() })
        root.addView(head)

        val scroll = ScrollView(activity)
        body.orientation = LinearLayout.VERTICAL
        body.setPadding(dp(12), dp(8), dp(12), dp(24))

        actions.orientation = LinearLayout.HORIZONTAL
        val actionScroll = HorizontalScrollView(activity)
        actionScroll.addView(actions)
        body.addView(actionScroll)

        noteView.textSize = 13f
        noteView.setTextColor(color(R.color.muted))
        noteView.setPadding(0, dp(8), 0, 0)
        body.addView(noteView)

        listBox.orientation = LinearLayout.VERTICAL
        queueBox.orientation = LinearLayout.VERTICAL
        val s1 = section("Files on this page")
        s1.addView(listBox)
        body.addView(s1)
        val s2 = section("Queue")
        s2.addView(queueBox)
        body.addView(s2)

        scroll.addView(body)
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        dialog.setContentView(root)
        dialog.window?.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(Color.BLACK))
    }

    fun show() {
        render()
        dialog.show()
    }

    fun isShowing(): Boolean = dialog.isShowing

    fun refresh() {
        if (dialog.isShowing) render()
    }

    fun dismiss() {
        if (dialog.isShowing) dialog.dismiss()
    }

    private fun confirmSigned(href: String, host: String) {
        AlertDialog.Builder(activity)
            .setTitle("Send with your $host sign-in?")
            .setMessage("The link goes to Null Downloader with $host's cookies from this run, so it can fetch a file that needs you signed in. Null Downloader keeps them in memory only, sends them only to $host, and forgets them when the file is done or it closes. Only do this for a site you trust.")
            .setPositiveButton("Send with sign-in") { _, _ -> onSendSigned(href) }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun warnAll() {
        val n = guard.list.size
        AlertDialog.Builder(activity)
            .setTitle("Download all $n files from this page?")
            .setMessage("These files download one at a time into your Downloads folder, up to ${DlChecks.MAX_BATCH_FILES} files and 1 GB in total. Each file is checked, but a check cannot prove a file is safe. Only do this for a page you trust.")
            .setPositiveButton("Download all $n files") { _, _ -> onAll() }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun render() {
        actions.removeAllViews()
        listBox.removeAllViews()
        queueBox.removeAllViews()
        val send = canSend()
        if (!guard.allowed) {
            if (send) actions.addView(button("Send this page to Null Downloader") { onSendPage() })
            noteView.text = "Downloads are off this run. Nothing is fetched or saved until you allow them. The answer lasts until Null Browser closes."
            noteView.visibility = View.VISIBLE
            actions.addView(button("Allow downloads") { guard.answer(true); onScan() })
            return
        }
        actions.addView(button("Scan again") { onScan() })
        val n = guard.list.size
        val all = button(if (n > 0) "Download all $n files…" else "Download all") { warnAll() }
        all.isEnabled = n > 0
        actions.addView(all)
        if (send) {
            actions.addView(button("Send this page to Null Downloader") { onSendPage() })
            if (n > 0) actions.addView(button("Send all $n to Null Downloader") { onSend(guard.list.map { it.href }) })
        }
        val notes = ArrayList<String>()
        if (guard.note.isNotEmpty()) notes.add(guard.note)
        if (guard.probing > 0) notes.add("Checking ${guard.probing} more link${if (guard.probing == 1) "" else "s"}…")
        if (guard.total > n) notes.add("Showing the first $n of ${guard.total} files.")
        if (guard.skipped > 0) notes.add("${guard.skipped} more link${if (guard.skipped == 1) "" else "s"} were not checked (limit ${DlChecks.MAX_PROBES}).")
        noteView.text = notes.joinToString(" ")
        noteView.visibility = if (notes.isEmpty()) View.GONE else View.VISIBLE

        for (e in guard.list) listBox.addView(row(e.name, "${e.path}  ·  ${e.host}", e.kind.label, listOf("Download" to { onOne(e.href) }) + if (send) listOf("Send to Null Downloader" to { onSend(listOf(e.href)) }, "Send with ${e.host} sign-in…" to { confirmSigned(e.href, e.host) }) else emptyList()))
        if (guard.list.isEmpty() && guard.probing == 0 && guard.note.isEmpty()) listBox.addView(empty("No PDF, MP3, WAV, WebM, MP4, JPG, PNG, GIF, MPEG or WebP files found on this page."))

        val items = guard.queue.snapshot()
        for (q in items) {
            val state = when (q.state) {
                "waiting" -> "Waiting"
                "downloading" -> "Downloading…"
                "done" -> "Saved as ${q.saved}"
                "cancelled" -> "Cancelled"
                else -> q.reason
            }
            val buttons = ArrayList<Pair<String, () -> Unit>>()
            if (q.state == "waiting" || q.state == "downloading") buttons.add("Cancel" to { guard.cancel(q.id) })
            if (q.state == "login") buttons.add("Retry with sign-in" to { guard.retryWithSignIn(q.id) })
            if (q.state != "waiting" && q.state != "downloading") buttons.add("Remove" to { guard.remove(q.id) })
            queueBox.addView(row(q.entry.name, "", state, buttons))
        }
        if (items.isEmpty()) queueBox.addView(empty("Nothing queued."))
        else queueBox.addView(button("Clear finished") { guard.clearFinished() })
    }
}
