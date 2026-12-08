package io.github.kd8pgk.nulldownloader

import android.Manifest
import android.app.Activity
import android.app.AlertDialog
import android.content.ActivityNotFoundException
import android.content.Intent
import android.content.pm.PackageManager
import android.graphics.Typeface
import android.net.Uri
import android.os.Build
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.text.InputType
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.view.inputmethod.EditorInfo
import android.widget.Button
import android.widget.CheckBox
import android.widget.EditText
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ProgressBar
import android.widget.RadioButton
import android.widget.RadioGroup
import android.widget.ScrollView
import android.widget.TextView
import android.widget.Toast

class MainActivity : Activity() {
    companion object {
        const val REQ_NOTES = 1
        const val REQ_STORAGE = 2
        const val CONFIRM_MS = 5000L
    }

    private class Row(
        val card: LinearLayout,
        val title: TextView,
        val meta: TextView,
        val reason: TextView,
        val sha: TextView,
        val bar: ProgressBar,
        val buttons: LinearLayout,
        var key: String = "",
    )

    private val ui = Handler(Looper.getMainLooper())
    private val rows = HashMap<Int, Row>()
    private val armed = HashMap<Int, Long>()
    private lateinit var list: LinearLayout
    private lateinit var empty: TextView
    private lateinit var noticeView: TextView
    private lateinit var lineView: TextView
    private lateinit var incomingCard: LinearLayout
    private lateinit var incomingText: TextView
    private lateinit var incomingTitle: TextView
    private lateinit var feedsCard: LinearLayout
    private lateinit var feedsBox: LinearLayout
    private var feedsKey = ""
    private lateinit var input: EditText
    private var waitingRelease = 0
    private var shown = listOf<Int>()
    @Volatile private var drawPending = false
    private val listener: () -> Unit = { schedule() }

    private fun dp(n: Int): Int = Chrome.dp(this, n)

    private fun color(id: Int): Int = Chrome.color(this, id)

    private fun text(value: String, size: Float, colorId: Int, bold: Boolean = false): TextView = Chrome.text(this, value, size, color(colorId), bold)

    private fun button(label: String, onClick: () -> Unit): Button = Chrome.smallButton(this, label, onClick)

    private fun card(): LinearLayout {
        val c = LinearLayout(this)
        c.orientation = LinearLayout.VERTICAL
        c.setBackgroundColor(color(R.color.card))
        c.setPadding(dp(10), dp(8), dp(10), dp(8))
        val lp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        lp.bottomMargin = dp(8)
        c.layoutParams = lp
        return c
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Engine.init(this)
        val root = LinearLayout(this)
        root.orientation = LinearLayout.VERTICAL
        root.setBackgroundColor(color(R.color.bg))
        root.fitsSystemWindows = true

        root.addView(Chrome.titleLine(this, getString(R.string.app_name)))

        val addRow = LinearLayout(this)
        addRow.orientation = LinearLayout.HORIZONTAL
        addRow.gravity = Gravity.CENTER_VERTICAL
        addRow.setBackgroundColor(color(R.color.bar))
        addRow.setPadding(dp(8), dp(4), dp(4), dp(6))
        input = WipeEditText(this)
        input.hint = "Paste a link, or github/owner for its releases"
        input.setTextColor(color(R.color.text))
        input.setHintTextColor(color(R.color.muted))
        input.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_URI or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        input.imeOptions = EditorInfo.IME_ACTION_GO
        input.isSingleLine = true
        input.setOnEditorActionListener { _, _, _ ->
            addTyped()
            true
        }
        addRow.addView(input, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        addRow.addView(button("Add") { addTyped() })
        val menuBtn = Chrome.menuButton(this)
        menuBtn.setOnClickListener { showMenu(it) }
        addRow.addView(menuBtn)
        root.addView(addRow)

        val scroll = ScrollView(this)
        scroll.isFillViewport = true
        val body = LinearLayout(this)
        body.orientation = LinearLayout.VERTICAL
        body.setPadding(dp(10), dp(10), dp(10), dp(10))
        scroll.addView(body)
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        lineView = text("", 12f, R.color.muted)
        lineView.setPadding(dp(4), 0, dp(4), dp(8))
        body.addView(lineView)

        feedsCard = card()
        val feedsHead = LinearLayout(this)
        feedsHead.orientation = LinearLayout.HORIZONTAL
        feedsHead.gravity = Gravity.CENTER_VERTICAL
        feedsHead.addView(text("Followed feeds", 15f, R.color.amber, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        feedsHead.addView(button("Check all now") { FeedWatch.checkNow(this, null) })
        feedsCard.addView(feedsHead)
        feedsBox = LinearLayout(this)
        feedsBox.orientation = LinearLayout.VERTICAL
        feedsCard.addView(feedsBox)
        body.addView(feedsCard)

        noticeView = text("", 13f, R.color.amber)
        noticeView.setPadding(dp(4), dp(2), dp(4), dp(8))
        noticeView.setOnClickListener { Engine.say("") }
        body.addView(noticeView)

        incomingCard = card()
        incomingTitle = text("Add to queue?", 15f, R.color.amber, true)
        incomingCard.addView(incomingTitle)
        incomingText = text("", 13f, R.color.text)
        incomingCard.addView(incomingText)
        val inButtons = LinearLayout(this)
        inButtons.orientation = LinearLayout.HORIZONTAL
        inButtons.addView(button("Add") { Engine.answerIncoming(true) })
        inButtons.addView(button("Ignore") { Engine.answerIncoming(false) })
        incomingCard.addView(inButtons)
        body.addView(incomingCard)

        val bulk = LinearLayout(this)
        bulk.orientation = LinearLayout.HORIZONTAL
        bulk.addView(button("Release all") { releaseAll() })
        bulk.addView(button("Remove all") { removeAll() })
        body.addView(bulk)

        empty = text("The queue is empty. Paste a link above, or share one to Null Downloader from another app.", 13f, R.color.muted)
        empty.setPadding(dp(4), dp(12), dp(4), dp(12))
        body.addView(empty)
        list = LinearLayout(this)
        list.orientation = LinearLayout.VERTICAL
        body.addView(list)

        setContentView(root)
        Engine.queue.onChange(listener)
        handle(intent)
        draw()
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        handle(intent)
    }

    override fun onStart() {
        super.onStart()
        KeepAlive.visible = true
        KeepAlive.poke(this)
        schedule()
    }

    override fun onStop() {
        KeepAlive.visible = false
        Thread { Engine.flush() }.start()
        super.onStop()
    }

    private fun handle(i: Intent?) {
        if (i == null) return
        val links = when (i.action) {
            Intent.ACTION_SEND -> Links.shared(i.getStringExtra(Intent.EXTRA_TEXT))
            Intent.ACTION_VIEW -> listOfNotNull(Links.fromArg(i.dataString).ifEmpty { null })
            else -> return
        }
        i.action = Intent.ACTION_MAIN
        val sender = referrer?.takeIf { it.scheme == "android-app" }?.host
        Engine.offer(links, Engine.senderName(sender))
    }

    private fun askNotes() {
        if (Build.VERSION.SDK_INT >= 33 && checkSelfPermission(Manifest.permission.POST_NOTIFICATIONS) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.POST_NOTIFICATIONS), REQ_NOTES)
        }
    }

    private val links = Gate()

    private fun showMenu(anchor: View) {
        Chrome.showMenu(anchor, listOf(
            Chrome.Item({ if (Engine.queue.isStopped()) "Resume all" else "Pause all" }, keepOpen = true) {
                if (Engine.queue.isStopped()) Engine.queue.resumeAll() else Engine.queue.pauseAll()
            },
            Chrome.Item({ "Clear finished" }) { Engine.queue.clearFinished() },
            Chrome.Item({ "Update Null apps…" }) { askUpdate() },
            Chrome.Item({ if (links.armed()) "Links: ON (one link)" else "Links: Off" }, deliberate = true) {
                if (links.toggle()) Engine.say("Links are on for one link: tap Open in browser. They turn off by themselves after a minute.") else Engine.say("")
                schedule()
            },
            Chrome.Item({ "Wi-Fi only: " + if (Engine.wifiOnly) "On" else "Off" }, keepOpen = true) {
                Engine.wifiOnly = !Engine.wifiOnly
                NetWatch.apply()
                schedule()
            },
            Chrome.Item({ "Line: " + when (Engine.mode) {
                SlowMode.AUTO -> "Auto"
                SlowMode.ON -> "Slow"
                SlowMode.OFF -> "Fast"
            } }, keepOpen = true) {
                Engine.mode = when (Engine.mode) {
                    SlowMode.AUTO -> SlowMode.ON
                    SlowMode.ON -> SlowMode.OFF
                    SlowMode.OFF -> SlowMode.AUTO
                }
                schedule()
            },
        ))
    }

    private fun askUpdate() {
        val d = AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Update Null apps")
            .setMessage("Get the newest testing build (from the main branch) of the Null apps. You pick the files afterwards; nothing downloads until you tick it.")
            .setPositiveButton("Android apps") { _, _ -> Engine.addUpdate("android") }
            .setNeutralButton("Desktop apps") { _, _ -> Engine.addUpdate("desktop") }
            .setNegativeButton("Cancel", null)
            .create()
        d.show()
    }

    private fun addTyped() {
        if (Engine.addTyped(input.text.toString()) > 0) {
            input.setText("")
            askNotes()
        }
    }

    private fun schedule() {
        if (drawPending) return
        drawPending = true
        ui.postDelayed({
            drawPending = false
            if (!isDestroyed) draw()
        }, 200)
    }

    private fun draw() {
        val q = Engine.queue
        val hold = q.holdReason()
        val slow = Slow.isActive(Engine.mode, Engine.meter.slow)
        lineView.text = listOf(
            if (hold.isNotEmpty()) hold.replaceFirstChar { it.uppercase() } + "." else "",
            if (slow) "Slow line: files come in 256 KB pieces." else "",
            if (Engine.meter.lastRate > 0) "Last speed " + Slow.rateLabel(Engine.meter.lastRate) + "." else "",
        ).filter { it.isNotEmpty() }.joinToString(" ").ifEmpty { "One file at a time, in the order of the queue." }
        noticeView.text = Engine.notice
        noticeView.visibility = if (Engine.notice.isEmpty()) View.GONE else View.VISIBLE
        val inc = Engine.incoming()
        incomingCard.visibility = if (inc.isEmpty()) View.GONE else View.VISIBLE
        incomingTitle.text = "Add to queue? (from ${Engine.incomingFrom})"
        incomingText.text = inc.take(10).joinToString("\n") { "${it.name}  (${it.host})" + if (it.cookie != null) ", with a sign-in for ${it.host}" else "" } + if (inc.size > 10) "\n…and ${inc.size - 10} more" else ""
        drawFeeds()
        val items = q.snapshot()
        empty.visibility = if (items.isEmpty()) View.VISIBLE else View.GONE
        val ids = items.map { it.id }.toSet()
        for (id in rows.keys.filter { it !in ids }) rows.remove(id)
        armed.keys.retainAll(ids)
        val order = items.map { it.id }
        if (order != shown) {
            list.removeAllViews()
            for (id in order) list.addView(rows.getOrPut(id) { makeRow() }.card)
            shown = order
        }
        for (v in items) fill(rows.getValue(v.id), v)
    }

    private fun ago(t: Long): String {
        if (t <= 0) return "not checked yet"
        val m = (System.currentTimeMillis() - t) / 60000
        return when {
            m < 1 -> "checked just now"
            m < 60 -> "checked ${m} min ago"
            m < 48 * 60 -> "checked ${m / 60} h ago"
            else -> "checked ${m / 1440} days ago"
        }
    }

    private fun drawFeeds() {
        val list = FeedWatch.list
        feedsCard.visibility = if (list.isEmpty()) View.GONE else View.VISIBLE
        val key = list.joinToString("|") { "${it.url}/${it.title}/${it.checked / 60000}/${it.note}" } + "#" + FeedWatch.checking
        if (key == feedsKey) return
        feedsKey = key
        feedsBox.removeAllViews()
        for (f in list) {
            val box = LinearLayout(this)
            box.orientation = LinearLayout.VERTICAL
            box.setPadding(0, dp(6), 0, dp(2))
            box.addView(text(f.title, 14f, R.color.text, true))
            val status = if (FeedWatch.checking == f.url) "checking now…" else ago(f.checked)
            box.addView(text(listOf(f.host, status, f.note).filter { it.isNotEmpty() }.joinToString(" · "), 12f, R.color.muted))
            val line = LinearLayout(this)
            line.orientation = LinearLayout.HORIZONTAL
            line.addView(button("Check now") { FeedWatch.checkNow(this, f.url) })
            line.addView(button("Unfollow") { Engine.say(FeedWatch.unfollow(this, f.url)) })
            box.addView(line)
            feedsBox.addView(box)
        }
    }

    private fun makeRow(): Row {
        val c = card()
        val title = text("", 14f, R.color.text, true)
        val meta = text("", 12f, R.color.muted)
        val reason = text("", 12f, R.color.amber)
        val sha = text("", 10f, R.color.muted)
        sha.typeface = Typeface.MONOSPACE
        val bar = ProgressBar(this, null, android.R.attr.progressBarStyleHorizontal)
        bar.max = 1000
        val scroll = HorizontalScrollView(this)
        val buttons = LinearLayout(this)
        buttons.orientation = LinearLayout.HORIZONTAL
        scroll.addView(buttons)
        c.addView(title)
        c.addView(meta)
        c.addView(bar)
        c.addView(reason)
        c.addView(sha)
        c.addView(scroll)
        return Row(c, title, meta, reason, sha, bar, buttons)
    }

    private fun stateLabel(v: ItemView): String = when (v.state) {
        DownloadQueue.WAITING -> "Waiting"
        DownloadQueue.FETCHING -> "Downloading"
        DownloadQueue.PAUSED -> "Paused"
        DownloadQueue.CHECKING -> "Checking"
        DownloadQueue.READY -> when (v.verdict) {
            Quarantine.CLEAN -> "Checked: ${v.label.ifEmpty { "file" }}, ready to release"
            Quarantine.PROGRAM -> "A program (${v.label}): released only on a second tap"
            else -> "Held: ${v.label.ifEmpty { "this file" }}"
        }
        DownloadQueue.RELEASED -> "Saved to Downloads as ${v.savedName}"
        DownloadQueue.FAILED -> "Failed"
        DownloadQueue.LOGIN -> "Needs a sign-in"
        DownloadQueue.PAGE -> if (v.reason.startsWith("GitHub ")) "GitHub releases" else "Web page"
        DownloadQueue.FEED -> "Podcast feed" + if (FeedWatch.following(v.url)) " (following)" else ""
        DownloadQueue.BOOK -> if (Engine.queue.get(v.id)?.book?.site == Gutenberg.SITE) "Project Gutenberg book" else "LibriVox audiobook"
        else -> "Cancelled"
    }

    private fun fill(r: Row, v: ItemView) {
        r.title.text = v.name
        val size = if (v.total > 0) Notes.size(v.got) + " of " + Notes.size(v.total) else if (v.got > 0) Notes.size(v.got) else ""
        val rate = if (v.state == DownloadQueue.FETCHING && v.rate > 0) Slow.rateLabel(v.rate.toDouble()) else ""
        r.meta.text = listOf(stateLabel(v), v.host, size, rate).filter { it.isNotEmpty() }.joinToString(" · ")
        val showBar = v.state == DownloadQueue.FETCHING || v.state == DownloadQueue.PAUSED || v.state == DownloadQueue.WAITING && v.got > 0
        r.bar.visibility = if (showBar) View.VISIBLE else View.GONE
        if (v.total > 0) {
            r.bar.isIndeterminate = false
            r.bar.progress = (v.got * 1000 / v.total).toInt().coerceIn(0, 1000)
        } else r.bar.isIndeterminate = v.state == DownloadQueue.FETCHING
        val retry = if (v.state == DownloadQueue.FETCHING && v.retryReason.isNotEmpty()) {
            val secs = ((v.retryAt - System.currentTimeMillis()) / 1000).coerceAtLeast(0)
            "${v.retryReason}; trying again" + if (secs > 0) " in ${secs}s" else ""
        } else ""
        val armedNow = (armed[v.id] ?: 0L) > System.currentTimeMillis()
        val signed = Signins.has(v.id)
        val reasonText = listOf(v.reason, retry, if (signed) "A sign-in is held in memory for this file, sent only to ${v.host}." else "", if (armedNow) "Tap again to release it to Downloads." else "").filter { it.isNotEmpty() }.joinToString("\n")
        r.reason.text = reasonText
        r.reason.visibility = if (reasonText.isEmpty()) View.GONE else View.VISIBLE
        r.sha.text = if (v.sha.isNotEmpty()) "SHA-256 ${v.sha}" else ""
        r.sha.visibility = if (v.sha.isEmpty()) View.GONE else View.VISIBLE
        val ans = Engine.answers[v.id]?.entries?.joinToString(",") { "${it.key}:${it.value.busy}:${it.value.time}" } ?: ""
        val key = "${v.state}|${v.verdict}|$armedNow|$waitingRelease|$signed|${FeedWatch.following(v.url)}|${Engine.looks[v.id] != null}|$ans"
        if (key == r.key) return
        r.key = key
        r.buttons.removeAllViews()
        for ((label, fn) in buttonsFor(v, armedNow)) r.buttons.addView(button(label, fn))
    }

    private fun buttonsFor(v: ItemView, armedNow: Boolean): List<Pair<String, () -> Unit>> {
        val q = Engine.queue
        val id = v.id
        val forget = if (Signins.has(id)) listOf("Forget sign-in" to { Engine.forgetSignIn(id) }) else emptyList()
        return forget + when (v.state) {
            DownloadQueue.WAITING -> listOf("Pause" to { q.pause(id); Unit }, "Up" to { q.move(id, -1); Unit }, "Down" to { q.move(id, 1); Unit }, "Cancel" to { q.cancel(id); Unit })
            DownloadQueue.FETCHING -> listOf("Pause" to { q.pause(id); Unit }, "Cancel" to { q.cancel(id); Unit })
            DownloadQueue.PAUSED -> listOf("Resume" to { q.resume(id); Unit }, "Cancel" to { q.cancel(id); Unit })
            DownloadQueue.READY -> {
                val label = when {
                    waitingRelease == id -> "Saving…"
                    v.verdict == Quarantine.CLEAN -> "Release"
                    armedNow -> "Release now"
                    v.verdict == Quarantine.PROGRAM -> "Release program"
                    else -> "Release anyway"
                }
                val extra = mutableListOf<Pair<String, () -> Unit>>()
                if (v.verdict != Quarantine.CLEAN) {
                    val look = Engine.looks[id]
                    if (look == null) extra += "Look inside" to { background { Engine.lookInside(id) } }
                    if (look != null && look.kind != null && look.regions.isNotEmpty()) extra += "Make clean copy" to { background { Engine.cleanCopy(id) } }
                    extra += "Analyze…" to { analyzeDialog(id) }
                }
                extra += "Verify SHA-256…" to { verifyDialog(id) }
                if (Engine.answers[id]?.values?.any { !it.busy } == true) extra += "Answers" to { answersDialog(id) }
                listOf(label to { release(v) }) + extra + listOf("Discard" to { q.cancel(id); Unit })
            }
            DownloadQueue.RELEASED -> (if (v.verdict == Quarantine.CLEAN) listOf("Open" to { open(id) }) else emptyList()) + listOf("Remove" to { q.remove(id); Unit })
            DownloadQueue.LOGIN -> listOf("Add sign-in…" to { signIn(id) }, "Open in browser" to { browse(v.url) }, "Retry" to { q.resume(id); Unit }, "Remove" to { q.remove(id); Unit })
            DownloadQueue.FEED -> {
                val eps = q.get(id)?.feed?.episodes ?: emptyList()
                (if (eps.isNotEmpty()) listOf("Choose episodes" to { chooseEpisodes(id) }) else emptyList()) +
                    (if (FeedWatch.following(v.url)) listOf("Unfollow" to { Engine.say(FeedWatch.unfollow(this, v.url)) }) else listOf("Follow" to { Engine.follow(id); Unit })) +
                    listOf("Download the feed itself" to { q.asFile(id); Unit }, "Remove" to { q.remove(id); Unit })
            }
            DownloadQueue.PAGE -> {
                val files = q.get(id)?.page?.files ?: emptyList()
                (if (files.isNotEmpty()) listOf("Choose files" to { choose(id) }) else emptyList()) +
                    listOf("Download the page itself" to { q.asFile(id); Unit }, "Open in browser" to { browse(v.url) }, "Remove" to { q.remove(id); Unit })
            }
            DownloadQueue.BOOK -> {
                val formats = q.get(id)?.book?.formats ?: emptyList()
                (if (formats.isNotEmpty()) listOf("Choose format" to { chooseBook(id) }) else emptyList()) + listOf("Remove" to { q.remove(id); Unit })
            }
            DownloadQueue.FAILED -> listOf("Retry" to { q.resume(id); Unit }, "Remove" to { q.remove(id); Unit })
            DownloadQueue.CANCELLED -> listOf("Remove" to { q.remove(id); Unit })
            else -> emptyList()
        }
    }

    private fun releaseAll() {
        if (waitingRelease != 0) return
        if (DownloadQueue.releasable(Engine.queue.snapshot()).isEmpty()) {
            Engine.say("Nothing is ready to release without a warning.")
            return
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            requestPermissions(arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), REQ_STORAGE)
            Engine.say("Allow storage, then press Release all again.")
            return
        }
        waitingRelease = -1
        schedule()
        Thread {
            val msg = Engine.releaseAll()
            ui.post {
                waitingRelease = 0
                Engine.say(msg)
            }
        }.start()
    }

    private fun removeAll() {
        val n = Engine.queue.snapshot().size
        if (n == 0) {
            Engine.say("The queue is empty.")
            return
        }
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Remove all $n?")
            .setMessage("Every download is taken off the list in queue order. Ones still running or waiting are cancelled, and files not yet released are deleted from quarantine. Released files in Downloads stay.")
            .setPositiveButton("Remove all") { _, _ -> Engine.say("Removed ${Engine.queue.removeAll()} of $n.") }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun release(v: ItemView) {
        if (waitingRelease != 0) return
        val now = System.currentTimeMillis()
        val confirmed = v.verdict == Quarantine.CLEAN || (armed[v.id] ?: 0L) > now
        if (!confirmed) {
            armed[v.id] = now + CONFIRM_MS
            ui.postDelayed({ schedule() }, CONFIRM_MS + 50)
            schedule()
            return
        }
        if (Build.VERSION.SDK_INT < Build.VERSION_CODES.Q && checkSelfPermission(Manifest.permission.WRITE_EXTERNAL_STORAGE) != PackageManager.PERMISSION_GRANTED) {
            armed[v.id] = now + 60000
            requestPermissions(arrayOf(Manifest.permission.WRITE_EXTERNAL_STORAGE), REQ_STORAGE)
            return
        }
        armed.remove(v.id)
        waitingRelease = v.id
        schedule()
        Thread {
            val msg = Engine.release(v.id, true)
            ui.post {
                waitingRelease = 0
                Engine.say(msg)
            }
        }.start()
    }

    private fun choose(id: Int) {
        val item = Engine.queue.get(id) ?: return
        val files = item.page?.files ?: return
        if (files.isEmpty()) return
        val names = files.map { f -> "${f.name}  (${f.note.ifEmpty { f.host }})" }.toTypedArray()
        val checked = BooleanArray(files.size)
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Files on ${item.host}")
            .setMultiChoiceItems(names, checked) { _, i, on -> checked[i] = on }
            .setPositiveButton("Add ticked") { _, _ ->
                val pick = checked.indices.filter { checked[it] }
                if (pick.isEmpty()) Engine.say("Nothing was ticked.") else {
                    Engine.pick(id, pick)
                    askNotes()
                }
            }
            .setNeutralButton("Add all ${files.size}") { _, _ ->
                Engine.pick(id, files.indices.toList())
                askNotes()
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun chooseEpisodes(id: Int) {
        val item = Engine.queue.get(id) ?: return
        val feed = item.feed ?: return
        val eps = feed.episodes
        if (eps.isEmpty()) return
        val names = eps.map { e ->
            val len = if (e.duration > 0) "  (" + (if (e.duration >= 3600) "${e.duration / 3600}:" + String.format(java.util.Locale.US, "%02d", e.duration / 60 % 60) else "${e.duration / 60}") + ":" + String.format(java.util.Locale.US, "%02d", e.duration % 60) + ")" else ""
            listOf(e.date, e.title).filter { it.isNotEmpty() }.joinToString(" · ") + len
        }.toTypedArray()
        val checked = BooleanArray(eps.size)
        val newest = minOf(10, eps.size)
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle(feed.title)
            .setMultiChoiceItems(names, checked) { _, i, on -> checked[i] = on }
            .setPositiveButton("Add ticked") { _, _ ->
                Engine.pickEpisodes(id, eps.indices.filter { checked[it] }.map { eps[it].key })
                askNotes()
            }
            .setNeutralButton("Add newest $newest") { _, _ ->
                Engine.pickEpisodes(id, eps.take(newest).map { it.key })
                askNotes()
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun chooseBook(id: Int) {
        val item = Engine.queue.get(id) ?: return
        val book = item.book ?: return
        if (book.formats.isEmpty()) return
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(dp(20), dp(8), dp(20), 0)
        val note = TextView(this)
        note.text = "${Books.kind(book)}. Choose a format; it is added right after this row."
        note.textSize = 13f
        box.addView(note)
        val group = RadioGroup(this)
        group.orientation = RadioGroup.VERTICAL
        val keys = HashMap<Int, String>()
        for (f in book.formats) {
            val r = RadioButton(this)
            r.id = View.generateViewId()
            val extra = Books.note(book, f)
            r.text = if (extra.isEmpty()) f.label else "${f.label}  ($extra)"
            keys[r.id] = f.key
            group.addView(r)
        }
        group.check(group.getChildAt(0).id)
        box.addView(group)
        val credit = CheckBox(this)
        credit.text = "Save a credit file (title, author, licence, source)"
        box.addView(credit)
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle(item.name)
            .setView(ScrollView(this).apply { addView(box) })
            .setPositiveButton("Queue") { _, _ ->
                val key = keys[group.checkedRadioButtonId] ?: return@setPositiveButton
                Engine.pickBook(id, key, credit.isChecked)
                askNotes()
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun background(fn: () -> Unit) {
        Thread {
            try {
                fn()
            } catch (e: Exception) {
            }
            ui.post { schedule() }
        }.start()
    }

    private fun mono(textValue: String): ScrollView {
        val t = TextView(this)
        t.text = textValue
        t.typeface = Typeface.MONOSPACE
        t.textSize = 11f
        t.setTextIsSelectable(true)
        t.setPadding(dp(4), dp(4), dp(4), dp(4))
        val sv = ScrollView(this)
        sv.addView(t)
        sv.layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(220))
        return sv
    }

    private fun analyzeDialog(id: Int) {
        val item = Engine.queue.get(id) ?: return
        background {
            val look = Engine.looks[id] ?: Engine.lookInside(id)
            ui.post { if (!isDestroyed && look != null) showAnalyze(item, look) }
        }
    }

    private fun showAnalyze(item: Item, look: Look) {
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(dp(20), dp(8), dp(20), 0)
        val parts = if (look.regions.isEmpty()) "No suspicious part could be pointed to." else look.regions.joinToString("\n") { "• ${it.label}: bytes ${it.start}–${it.end - 1}" }
        val note = TextView(this)
        note.text = "$parts\n\nOnly this extract is sent, not the file: ${look.excerpt.length} characters" + (if (look.cut) " (cut to fit; the file holds more)" else "") + ", with the file's name, size and why it was held. It goes straight to the company you choose, only when you tap Send, and is not saved."
        note.textSize = 13f
        box.addView(note)
        val preview = if (look.excerpt.length > 4000) look.excerpt.take(4000) + "\n… ${look.excerpt.length - 4000} more characters" else look.excerpt
        box.addView(mono(preview))
        if (look.excerpt.isNotEmpty()) {
            val copy = Button(this)
            copy.text = "Copy extract"
            copy.filterTouchesWhenObscured = true
            copy.setOnClickListener {
                val cm = getSystemService(CLIPBOARD_SERVICE) as android.content.ClipboardManager
                cm.setPrimaryClip(android.content.ClipData.newPlainText(ClipWipe.LABEL, look.excerpt))
                ClipWipe.clearSoon(this)
                Toast.makeText(this, "Copied ${look.excerpt.length} characters; cleared in 60 s", Toast.LENGTH_SHORT).show()
            }
            box.addView(copy)
        }
        val keys = TextView(this)
        keys.textSize = 12f
        keys.text = "Keys: Anthropic " + (if (Analyze.hasKey(Analyze.CLAUDE)) "set" else "not set") + ", Gemini " + (if (Analyze.hasKey(Analyze.GEMINI)) "set (${Analyze.geminiModel})" else "not set") + ". Kept in memory only."
        box.addView(keys)
        val d = AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Analyze ${item.name}")
            .setView(box)
            .setPositiveButton("Send to Claude") { _, _ -> send(item.id, Analyze.CLAUDE) }
            .setNeutralButton("Send to Gemini") { _, _ -> send(item.id, Analyze.GEMINI) }
            .setNegativeButton("Keys…") { _, _ -> keysDialog() }
            .create()
        d.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        d.show()
    }

    private fun send(id: Int, provider: String) {
        if (!Analyze.hasKey(provider)) {
            Engine.say("Add the ${if (provider == Analyze.CLAUDE) "Anthropic" else "Gemini"} key first (Analyze… then Keys…).")
            keysDialog()
            return
        }
        background { Engine.analyze(id, provider) }
    }

    private fun keysDialog() {
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(dp(20), dp(8), dp(20), 0)
        val note = TextView(this)
        note.text = "Paste an API key for either or both. Keys are kept in memory only, never saved, and forgotten when the app closes or you tap Forget."
        note.textSize = 13f
        box.addView(note)
        fun field(hint: String): EditText {
            val e = WipeEditText(this)
            e.hint = hint
            e.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_PASSWORD or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
            e.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
            e.isSingleLine = true
            box.addView(e)
            return e
        }
        val claude = field(if (Analyze.hasKey(Analyze.CLAUDE)) "Anthropic key (set; paste to replace)" else "Anthropic API key")
        val gemini = field(if (Analyze.hasKey(Analyze.GEMINI)) "Gemini key (set; paste to replace)" else "Gemini API key")
        val model = WipeEditText(this)
        model.setText(Analyze.geminiModel)
        model.isSingleLine = true
        model.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        box.addView(model)
        val d = AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Analysis keys")
            .setView(box)
            .setPositiveButton("Use") { _, _ ->
                val problems = mutableListOf<String>()
                if (claude.text.isNotBlank()) Analyze.setKey(Analyze.CLAUDE, claude.text.toString()).let { if (it.isNotEmpty()) problems += "Anthropic: $it" }
                if (gemini.text.isNotBlank()) Analyze.setKey(Analyze.GEMINI, gemini.text.toString(), model.text.toString()).let { if (it.isNotEmpty()) problems += "Gemini: $it" }
                else if (Analyze.hasKey(Analyze.GEMINI)) Analyze.geminiModel = Analyze.cleanModel(model.text.toString(), Analyze.GEMINI_MODEL)
                claude.setText("")
                gemini.setText("")
                Engine.say(if (problems.isEmpty()) "Keys are held in memory only, until you forget them or the app closes." else problems.joinToString("\n"))
            }
            .setNeutralButton("Forget keys") { _, _ ->
                Analyze.forgetKeys()
                Engine.say("The analysis keys were forgotten.")
            }
            .setNegativeButton("Cancel") { _, _ ->
                claude.setText("")
                gemini.setText("")
            }
            .create()
        d.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        d.show()
    }

    private fun answersDialog(id: Int) {
        val item = Engine.queue.get(id) ?: return
        val all = Engine.answers[id] ?: return
        val text = listOf(Analyze.CLAUDE to "Claude", Analyze.GEMINI to "Gemini").mapNotNull { (p, who) ->
            val a = all[p] ?: return@mapNotNull null
            when {
                a.busy -> "$who: waiting for an answer…"
                a.ok -> "$who" + (if (a.model.isNotEmpty()) " (${a.model})" else "") + " says:\n\n${a.text}"
                else -> "$who: ${a.text}"
            }
        }.joinToString("\n\n────────\n\n")
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(dp(16), dp(8), dp(16), 0)
        val sv = mono(text)
        sv.layoutParams = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, dp(420))
        box.addView(sv)
        AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("About ${item.name}")
            .setView(box)
            .setPositiveButton("Close", null)
            .show()
    }

    private fun signIn(id: Int) {
        val item = Engine.queue.get(id) ?: return
        val box = LinearLayout(this)
        box.orientation = LinearLayout.VERTICAL
        box.setPadding(dp(20), dp(8), dp(20), 0)
        val note = TextView(this)
        note.text = "Sign in to ${item.host} in your browser, then copy the Cookie (or Authorization) value it sends and paste it here. It is kept in memory only, never saved, sent only to ${item.host}, and forgotten when the file is done or the app closes."
        note.textSize = 13f
        box.addView(note)
        val group = RadioGroup(this)
        group.orientation = RadioGroup.HORIZONTAL
        val cookie = RadioButton(this)
        cookie.text = "Cookie"
        cookie.id = View.generateViewId()
        val auth = RadioButton(this)
        auth.text = "Authorization"
        auth.id = View.generateViewId()
        group.addView(cookie)
        group.addView(auth)
        group.check(cookie.id)
        box.addView(group)
        val value = WipeEditText(this)
        value.hint = "Paste the value"
        value.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_VARIATION_VISIBLE_PASSWORD or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        value.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
        value.isSingleLine = true
        box.addView(value)
        val d = AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Add sign-in for ${item.name}")
            .setView(box)
            .setPositiveButton("Retry with sign-in") { _, _ ->
                val why = Engine.signIn(id, if (group.checkedRadioButtonId == auth.id) "Authorization" else "Cookie", value.text.toString())
                value.setText("")
                if (why.isNotEmpty()) Engine.say(why)
            }
            .setNegativeButton("Cancel") { _, _ -> value.setText("") }
            .create()
        d.window?.addFlags(WindowManager.LayoutParams.FLAG_SECURE)
        d.show()
    }

    private fun verifyDialog(id: Int) {
        val item = Engine.queue.get(id) ?: return
        val value = WipeEditText(this)
        value.hint = "Paste the SHA-256 the publisher gives"
        value.inputType = InputType.TYPE_CLASS_TEXT or InputType.TYPE_TEXT_FLAG_MULTI_LINE or InputType.TYPE_TEXT_FLAG_NO_SUGGESTIONS
        value.importantForAutofill = View.IMPORTANT_FOR_AUTOFILL_NO
        val d = AlertDialog.Builder(this, android.R.style.Theme_DeviceDefault_Dialog_Alert)
            .setTitle("Verify ${item.name}")
            .setView(value)
            .setPositiveButton("Check") { _, _ ->
                val text = value.text.toString()
                value.setText("")
                background { Engine.verify(id, text) }
            }
            .setNegativeButton("Cancel") { _, _ -> value.setText("") }
            .create()
        d.show()
    }

    private fun open(id: Int) {
        val item = Engine.queue.get(id) ?: return
        if (item.verdict != Quarantine.CLEAN || item.saved.isEmpty()) {
            Engine.say("Open it from the Downloads folder.")
            return
        }
        val view = Intent(Intent.ACTION_VIEW).setDataAndType(Uri.parse(item.saved), Saver.mimeFor(item)).addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        try {
            startActivity(view)
        } catch (e: ActivityNotFoundException) {
            Engine.say("No app on this phone opens ${item.savedName}.")
        } catch (e: SecurityException) {
            Engine.say("Open it from the Downloads folder.")
        }
    }

    private fun browse(url: String) {
        if (!links.use()) {
            Engine.say("Links are off. Open the menu and tap Links, then tap Open in browser.")
            return
        }
        Engine.say("")
        try {
            startActivity(Intent(Intent.ACTION_VIEW, Uri.parse(url)).addCategory(Intent.CATEGORY_BROWSABLE))
        } catch (e: ActivityNotFoundException) {
            Engine.say("No browser was found to open the sign-in page.")
        }
    }

    override fun onRequestPermissionsResult(requestCode: Int, permissions: Array<out String>, grantResults: IntArray) {
        super.onRequestPermissionsResult(requestCode, permissions, grantResults)
        if (requestCode != REQ_STORAGE) return
        val granted = grantResults.isNotEmpty() && grantResults[0] == PackageManager.PERMISSION_GRANTED
        val id = armed.entries.firstOrNull { it.value > System.currentTimeMillis() }?.key
        if (!granted) {
            armed.clear()
            Engine.say("Saving to Downloads needs storage permission. The file stays in quarantine.")
            return
        }
        val v = Engine.queue.snapshot().firstOrNull { it.id == id } ?: return
        release(v)
    }

    override fun onDestroy() {
        Engine.queue.offChange(listener)
        ui.removeCallbacksAndMessages(null)
        super.onDestroy()
    }
}
