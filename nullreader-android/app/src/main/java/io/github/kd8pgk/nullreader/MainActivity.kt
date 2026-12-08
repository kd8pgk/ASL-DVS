package io.github.kd8pgk.nullreader

import android.app.Activity
import android.app.AlertDialog
import android.content.Intent
import android.graphics.Bitmap
import android.graphics.BitmapFactory
import android.graphics.Typeface
import android.net.Uri
import android.os.Bundle
import android.os.Handler
import android.os.Looper
import android.provider.OpenableColumns
import android.text.InputType
import android.text.SpannableStringBuilder
import android.text.Spanned
import android.text.style.ForegroundColorSpan
import android.text.style.StyleSpan
import android.text.style.TypefaceSpan
import android.text.style.UnderlineSpan
import android.util.LruCache
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.view.WindowManager
import android.widget.AbsListView
import android.widget.BaseAdapter
import android.widget.Button
import android.widget.EditText
import android.widget.FrameLayout
import android.widget.HorizontalScrollView
import android.widget.ImageView
import android.widget.LinearLayout
import android.widget.ListView
import android.widget.TextView
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.util.concurrent.Executors

class MainActivity : Activity() {
    companion object {
        const val REQ_OPEN = 1
        const val REQ_REFLOW = 2
        const val MAX_READ = 64L * 1024 * 1024
        const val MIN_SP = 12
        const val MAX_SP = 34
    }

    private val ui = Handler(Looper.getMainLooper())
    private lateinit var store: BookmarkFile
    private var marks: List<Bookmark> = emptyList()
    private var book: Book? = null
    private var written = false
    private var blocks: List<Block> = emptyList()
    private var sizeSp = 18
    private lateinit var list: ListView
    private lateinit var info: TextView
    private lateinit var placeView: TextView
    private lateinit var notice: TextView
    private var modeOn = false
    private var markOn = false
    private var listOn = false
    private var modeLabel = "As written"
    private lateinit var titleView: LinearLayout
    private lateinit var menuView: TextView
    private lateinit var light: Typeface
    private val adapter = BlockAdapter()
    private var pdf: PdfBook? = null
    private var reflowOn = false
    private var reflowBlocks: List<Block>? = null
    private var pageBlocks: List<Block> = emptyList()
    private var reflowBusy = false
    private var zoom = PdfPlace.MIN_ZOOM
    private val pageWork = Executors.newSingleThreadExecutor()
    private val pagePending = HashSet<Int>()
    private val pageCache = object : LruCache<Int, Bitmap>(maxOf(16, (Runtime.getRuntime().maxMemory() / 6).coerceAtMost(96L * 1024 * 1024).toInt())) {
        override fun sizeOf(key: Int, value: Bitmap): Int = value.byteCount
    }
    private val pictures = object : LruCache<Block, Bitmap>(24 * 1024 * 1024) {
        override fun sizeOf(key: Block, value: Bitmap): Int = value.byteCount
    }

    private fun dp(n: Int): Int = Chrome.dp(this, n)

    private var lightTheme = false
    private var awake = false
    private val buttons = ArrayList<Button>()
    private lateinit var rootView: LinearLayout
    private lateinit var barView: LinearLayout

    private fun color(id: Int): Int {
        val c = resources.getColor(id, theme)
        if (!lightTheme) return c
        return when (id) {
            R.color.bg -> 0xfffdfaf3.toInt()
            R.color.bar -> 0xffe6e0d2.toInt()
            R.color.card -> 0xffd8d0bd.toInt()
            R.color.text -> 0xff1b1b1b.toInt()
            R.color.muted -> 0xff5a5a5a.toInt()
            R.color.amber -> 0xff8a5a00.toInt()
            R.color.blue -> 0xff0b5cad.toInt()
            else -> c
        }
    }

    private fun applyTheme() {
        rootView.setBackgroundColor(color(R.color.bg))
        barView.setBackgroundColor(color(R.color.bar))
        list.setBackgroundColor(color(R.color.bg))
        info.setTextColor(color(R.color.muted))
        notice.setTextColor(color(R.color.amber))
        placeView.setTextColor(color(R.color.muted))
        placeView.setBackgroundColor(color(R.color.bar))
        for (b in buttons) {
            b.setTextColor(color(R.color.text))
            b.setBackgroundColor(color(R.color.card))
        }
        window.statusBarColor = color(R.color.bar)
        window.navigationBarColor = color(R.color.bar)
        titleView.setBackgroundColor(color(R.color.bar))
        (titleView.getChildAt(0) as TextView).setTextColor(color(R.color.amber))
        (titleView.getChildAt(1) as TextView).setTextColor(color(R.color.muted))
        menuView.setTextColor(color(R.color.text))
        adapter.notifyDataSetChanged()
    }

    private fun toggleTheme() {
        lightTheme = !lightTheme
        applyTheme()
    }

    private fun toggleAwake() {
        awake = !awake
        if (awake) window.addFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON) else window.clearFlags(WindowManager.LayoutParams.FLAG_KEEP_SCREEN_ON)
    }

    private fun turn(direction: Int) {
        if (blocks.isEmpty()) return
        list.smoothScrollBy(direction * (list.height * 9 / 10), 250)
    }

    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        try {
            start(savedInstanceState)
        } catch (e: Throwable) {
            failed(e)
        }
    }

    private fun start(savedInstanceState: Bundle?) {
        light = try {
            resources.getFont(R.font.readex_pro_light)
        } catch (e: Exception) {
            Typeface.SERIF
        }
        store = BookmarkFile(noBackupFilesDir)
        try {
            PdfBook.sweep(cacheDir)
        } catch (e: Exception) {
        }
        val read = try {
            store.read()
        } catch (e: Exception) {
            emptyList<Bookmark>() to "The bookmarks could not be read."
        }
        marks = read.first
        build()
        if (read.second.isNotEmpty()) say(read.second)
        showEmpty()
        if (savedInstanceState == null) openIncoming(intent)
    }

    private fun failed(e: Throwable) {
        val t = TextView(this)
        t.setTextColor(0xffffffff.toInt())
        t.setBackgroundColor(0xff0d1117.toInt())
        t.textSize = 12f
        t.setTextIsSelectable(true)
        t.setPadding(dp(12), dp(24), dp(12), dp(12))
        t.text = "Null Reader could not start.\n\n" + android.util.Log.getStackTraceString(e).take(3000)
        val s = android.widget.ScrollView(this)
        s.addView(t)
        setContentView(s)
    }

    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        openIncoming(intent)
    }

    private fun openIncoming(i: Intent?) {
        val uri = i?.data ?: return
        if (!Incoming.accepts(i.action, uri.scheme)) return
        i.data = null
        load(uri)
    }

    private fun button(label: String, click: () -> Unit): Button {
        val b = Button(this)
        b.text = label
        b.isAllCaps = false
        b.setTextColor(color(R.color.text))
        b.setBackgroundColor(color(R.color.card))
        b.setPadding(dp(10), 0, dp(10), 0)
        b.minWidth = 0
        b.minimumWidth = 0
        b.setOnClickListener { click() }
        buttons.add(b)
        val lp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, dp(44))
        lp.setMargins(dp(3), dp(3), dp(3), dp(3))
        b.layoutParams = lp
        return b
    }

    private fun build() {
        val root = LinearLayout(this)
        rootView = root
        root.orientation = LinearLayout.VERTICAL
        root.setBackgroundColor(color(R.color.bg))
        root.fitsSystemWindows = true

        titleView = Chrome.titleLine(this, getString(R.string.app_name)) as LinearLayout
        root.addView(titleView)

        val bar = LinearLayout(this)
        barView = bar
        bar.orientation = LinearLayout.HORIZONTAL
        bar.setBackgroundColor(color(R.color.bar))
        bar.gravity = Gravity.CENTER_VERTICAL
        bar.setPadding(dp(4), 0, dp(4), dp(2))
        bar.addView(button("Open") { pick() })
        info = TextView(this)
        info.setTextColor(color(R.color.muted))
        info.textSize = 12f
        info.setPadding(dp(8), 0, dp(8), 0)
        info.maxLines = 1
        info.ellipsize = android.text.TextUtils.TruncateAt.END
        bar.addView(info, LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        bar.addView(button("Prev") { turn(-1) })
        bar.addView(button("Next") { turn(1) })
        menuView = Chrome.menuButton(this)
        menuView.setOnClickListener { showMenu(it) }
        bar.addView(menuView)
        root.addView(bar, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))

        notice = TextView(this)
        notice.setTextColor(color(R.color.amber))
        notice.textSize = 13f
        notice.setPadding(dp(12), dp(2), dp(12), dp(4))
        notice.visibility = View.GONE
        root.addView(notice)

        list = ListView(this)
        list.divider = null
        list.setBackgroundColor(color(R.color.bg))
        list.adapter = adapter
        root.addView(list, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))

        placeView = TextView(this)
        placeView.setTextColor(color(R.color.muted))
        placeView.textSize = 12f
        placeView.setBackgroundColor(color(R.color.bar))
        placeView.setPadding(dp(12), dp(6), dp(12), dp(6))
        root.addView(placeView, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        list.setOnScrollListener(object : AbsListView.OnScrollListener {
            override fun onScrollStateChanged(view: AbsListView?, scrollState: Int) {}
            override fun onScroll(view: AbsListView?, first: Int, visible: Int, total: Int) {
                showWhere(first, visible, total)
            }
        })
        setContentView(root)
    }

    private fun showMenu(anchor: View) {
        Chrome.showMenu(anchor, listOf(
            Chrome.Item({ "Bookmark" }, { markOn }) { addMark() },
            Chrome.Item({ "Contents" }, { listOn }) { showContents() },
            Chrome.Item({ "Find" }, { listOn }) { showFind() },
            Chrome.Item({ "Bookmarks" }, { listOn }) { showMarks() },
            Chrome.Item({ modeLabel }, { modeOn }, true) { toggleMode() },
            Chrome.Item({ "Text smaller" }, keepOpen = true) { resize(-2) },
            Chrome.Item({ "Text larger" }, keepOpen = true) { resize(2) },
            Chrome.Item({ if (lightTheme) "Theme: Light" else "Theme: Dark" }) { toggleTheme() },
            Chrome.Item({ if (awake) "Awake: on" else "Awake: off" }, keepOpen = true) { toggleAwake() },
        ), ::color)
    }

    private fun say(text: String) {
        notice.text = text
        notice.visibility = if (text.isEmpty()) View.GONE else View.VISIBLE
    }

    private fun showEmpty() {
        info.text = "No file open"
        placeView.text = "Nothing is kept: no history, no recent files. Only your bookmarks are saved."
        markOn = false
        listOn = false
        modeOn = false
    }

    @Suppress("DEPRECATION")
    private fun pick() {
        val i = Intent(Intent.ACTION_OPEN_DOCUMENT)
        i.addCategory(Intent.CATEGORY_OPENABLE)
        i.type = "*/*"
        startActivityForResult(i, REQ_OPEN)
    }

    @Deprecated("Deprecated in Java")
    override fun onActivityResult(requestCode: Int, resultCode: Int, data: Intent?) {
        super.onActivityResult(requestCode, resultCode, data)
        val uri = data?.data
        if (requestCode == REQ_OPEN && resultCode == RESULT_OK && uri != null) load(uri)
        if (requestCode == REQ_REFLOW) finishReflow(resultCode, data)
    }

    private fun nameOf(uri: Uri): String {
        try {
            contentResolver.query(uri, arrayOf(OpenableColumns.DISPLAY_NAME), null, null, null)?.use {
                if (it.moveToFirst()) return it.getString(0) ?: ""
            }
        } catch (_: Exception) {
        }
        return uri.lastPathSegment ?: ""
    }

    private fun readCapped(input: InputStream): ByteArray? {
        val out = ByteArrayOutputStream()
        val buf = ByteArray(64 * 1024)
        var total = 0L
        while (true) {
            val n = input.read(buf)
            if (n < 0) break
            total += n
            if (total > MAX_READ) return null
            out.write(buf, 0, n)
        }
        return out.toByteArray()
    }

    private fun load(uri: Uri) {
        say("Opening…")
        val name = nameOf(uri)
        Thread {
            var result: Opened
            try {
                val head = contentResolver.openInputStream(uri)?.use { s ->
                    val b = ByteArray(1024)
                    var n = 0
                    while (n < b.size) {
                        val r = s.read(b, n, b.size - n)
                        if (r < 0) break
                        n += r
                    }
                    b.copyOf(n)
                }
                if (head != null && PdfPlace.isPdf(head)) {
                    val p = contentResolver.openInputStream(uri)?.use { PdfBook.open(it, name, cacheDir) }
                        ?: PdfBook.Opened(null, "the file could not be read")
                    ui.post { showPdf(p) }
                    return@Thread
                }
                val data = contentResolver.openInputStream(uri)?.use { readCapped(it) }
                result = when {
                    data == null -> Opened(null, "the file could not be read, or is larger than ${MAX_READ / 1024 / 1024} MB")
                    else -> Loader.fromBytes(data, name)
                }
            } catch (e: OutOfMemoryError) {
                result = Opened(null, "the file is too large for this phone's memory")
            } catch (e: Exception) {
                result = Opened(null, "the file could not be read")
            }
            ui.post { show(result) }
        }.start()
    }

    private fun show(r: Opened) {
        val b = r.book
        if (b == null) {
            say(r.error.replaceFirstChar { it.uppercase() } + ".")
            return
        }
        say("")
        closePdf()
        book = b
        written = false
        layout(0)
        val mine = marks.count { it.hash == b.hash }
        info.text = "${b.name} · ${if (b.title.isNotEmpty()) b.title + " · " else ""}${b.encoding} · ${Loader.sizeText(b.size)}${if (b.kind == "markdown") " · Markdown" else ""}${if (mine > 0) " · $mine bookmark${if (mine == 1) "" else "s"}" else ""}"
        markOn = true
        listOn = true
        modeOn = b.kind != "mono" && !b.comic
        modeLabel = "As written"
    }

    private fun pagesShown(): Boolean = pdf != null && !reflowOn

    private fun closePdf() {
        reflowOn = false
        reflowBlocks = null
        pageBlocks = emptyList()
        reflowBusy = false
        PdfProvider.source = null
        val p = pdf ?: return
        pdf = null
        pagePending.clear()
        pageCache.evictAll()
        pageWork.execute { p.close() }
    }

    private fun showPdf(r: PdfBook.Opened) {
        val p = r.book
        if (p == null) {
            say(r.error.replaceFirstChar { it.uppercase() } + ".")
            return
        }
        say("")
        closePdf()
        pdf = p
        zoom = PdfPlace.MIN_ZOOM
        book = Book(p.name, "pdf", "PDF", p.size, p.hash, "")
        written = false
        blocks = (0 until p.pages).map { Block("page", PdfPlace.at(it, 0.0)) }
        pageBlocks = blocks
        adapter.notifyDataSetChanged()
        list.setSelectionFromTop(0, 0)
        val mine = marks.count { it.hash == p.hash }
        info.text = "${p.name} · PDF · ${Loader.sizeText(p.size)} · ${p.pages} page${if (p.pages == 1) "" else "s"}${if (mine > 0) " · $mine bookmark${if (mine == 1) "" else "s"}" else ""}"
        placeView.text = "0% read"
        markOn = true
        listOn = true
        modeOn = true
        modeLabel = "Reflow"
    }

    override fun onDestroy() {
        closePdf()
        super.onDestroy()
    }

    private fun pageWidth(): Int = minOf(2400, resources.displayMetrics.widthPixels * zoom / 100)

    private fun pageHeightPx(i: Int): Int {
        val p = pdf ?: return 0
        return PdfPlace.pageHeight(pageWidth(), p.widths[i], p.heights[i])
    }

    private fun layout(at: Int) {
        val b = book ?: return
        pictures.evictAll()
        blocks = Loader.layout(b, written).blocks
        adapter.notifyDataSetChanged()
        goTo(at)
    }

    private fun goTo(at: Int) {
        if (blocks.isEmpty()) return
        if (pagesShown()) {
            val idx = PdfPlace.page(at).coerceIn(0, blocks.size - 1)
            list.setSelectionFromTop(idx, -(PdfPlace.into(at) * pageHeightPx(idx)).toInt())
            return
        }
        list.setSelectionFromTop(if (at <= 0) 0 else Loader.indexAt(blocks, at.toLong()), 0)
    }

    private fun currentAt(): Int {
        if (blocks.isEmpty()) return 0
        if (pagesShown()) {
            val v = list.getChildAt(0)
            val into = if (v != null && v.height > 0) -v.top.toDouble() / v.height else 0.0
            return PdfPlace.at(list.firstVisiblePosition.coerceIn(0, blocks.size - 1), into)
        }
        return blocks[list.firstVisiblePosition.coerceIn(0, blocks.size - 1)].at
    }

    private fun lengthOf(): Int = pdf?.let { PdfPlace.length(it.pages) } ?: (book?.text?.length ?: 0)

    private fun pctOf(at: Int): Int {
        val n = lengthOf()
        return if (n == 0) 0 else Math.round(at.toDouble() * 100 / n).toInt().coerceIn(0, 100)
    }

    private fun showWhere(first: Int, visible: Int, total: Int) {
        if (blocks.isEmpty() || total == 0) {
            placeView.text = ""
            return
        }
        val end = first + visible >= total
        val at = if (pagesShown()) currentAt() else blocks[first.coerceIn(0, blocks.size - 1)].at
        placeView.text = "${if (end) 100 else pctOf(at)}% read"
    }

    private fun toggleMode() {
        if (book == null) return
        if (pdf != null) {
            toggleReflow()
            return
        }
        val at = currentAt()
        written = !written
        modeLabel = if (written) "Formatted" else "As written"
        layout(at)
    }

    private fun toggleReflow() {
        val doc = pdf ?: return
        if (reflowBusy) return
        val at = currentAt()
        if (reflowOn) {
            reflowOn = false
            blocks = pageBlocks
            modeLabel = "Reflow"
            adapter.notifyDataSetChanged()
            goTo(at)
            return
        }
        val ready = reflowBlocks
        if (ready != null) {
            showReflow(ready, at)
            return
        }
        if (!Reflow.installed(this)) {
            AlertDialog.Builder(this)
                .setTitle("Reflow needs a helper app")
                .setMessage("Reflow turns a PDF's pages into text that fits the screen. It is done by a small separate app, Null Reader Reflow, so that Null Reader itself needs no extra permissions. Install it from ${Reflow.RELEASES} (the file NullReaderReflow-….apk), then tap Reflow again. Until then PDFs are shown as pages.")
                .setPositiveButton("OK", null)
                .show()
            return
        }
        PdfProvider.source = doc
        reflowBusy = true
        say("Reflowing…")
        val i = Intent()
        i.setClassName(Reflow.PACKAGE, Reflow.ACTIVITY)
        i.data = PdfProvider.URI
        i.addFlags(Intent.FLAG_GRANT_READ_URI_PERMISSION)
        try {
            @Suppress("DEPRECATION")
            startActivityForResult(i, REQ_REFLOW)
        } catch (e: Exception) {
            reflowBusy = false
            PdfProvider.source = null
            say("Reflow could not be started.")
        }
    }

    private fun showReflow(list: List<Block>, at: Int) {
        reflowOn = true
        blocks = list
        modeLabel = "Pages"
        adapter.notifyDataSetChanged()
        goTo(at)
    }

    private fun finishReflow(resultCode: Int, data: Intent?) {
        PdfProvider.source = null
        val doc = pdf
        if (resultCode != RESULT_OK || doc == null || !Reflow.isResult(data?.data)) {
            reflowBusy = false
            val m = Reflow.message(data?.getStringExtra(Reflow.EXTRA_ERROR))
            say(if (m == null) "" else m.replaceFirstChar { it.uppercase() } + ".")
            return
        }
        val uri = data!!.data!!
        Thread {
            val list = try {
                contentResolver.openInputStream(uri)?.bufferedReader(Charsets.UTF_8)?.use { Reflow.parseAll(it) } ?: emptyList()
            } catch (e: Exception) {
                emptyList()
            }
            ui.post {
                reflowBusy = false
                if (pdf !== doc) return@post
                if (list.isEmpty()) {
                    say("Reflow could not read this PDF.")
                } else {
                    say("")
                    reflowBlocks = list
                    showReflow(list, currentAt())
                }
            }
        }.start()
    }

    private fun resize(step: Int) {
        val at = currentAt()
        if (pagesShown()) {
            zoom = PdfPlace.zoomStep(zoom, if (step > 0) 1 else -1)
            pagePending.clear()
            adapter.notifyDataSetChanged()
            goTo(at)
            return
        }
        sizeSp = (sizeSp + step).coerceIn(MIN_SP, MAX_SP)
        adapter.notifyDataSetChanged()
        goTo(at)
    }

    private fun headingBefore(i: Int): String {
        for (j in i downTo 0) {
            if (blocks[j].t == "h") return Blocks.plain(blocks[j]).trim().take(80)
        }
        return ""
    }

    private fun addMark() {
        val b = book ?: return
        if (blocks.isEmpty()) return
        val at = currentAt()
        val idx = Loader.indexAt(blocks, at.toLong())
        val input = WipeEditText(this)
        input.inputType = InputType.TYPE_CLASS_TEXT
        input.setText(if (pdf != null) "Page ${PdfPlace.page(at) + 1}" else headingBefore(idx).ifEmpty { "${pctOf(at)}%" })
        input.setSelection(input.text.length)
        AlertDialog.Builder(this)
            .setTitle("Add bookmark")
            .setView(input)
            .setPositiveButton("Add") { _, _ ->
                val r = Bookmarks.add(marks, b.hash, b.name, b.size, at.toLong(), pctOf(at).toDouble(), input.text.toString())
                if (r.entry == null) {
                    say(r.error.replaceFirstChar { it.uppercase() } + ".")
                } else {
                    saveMarks(r.list)
                    say("")
                }
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun needText(): Boolean {
        if (blocks.isEmpty()) return false
        if (pagesShown()) {
            say("Pages shows the PDF as printed. Switch to Reflow to list its headings or find words.")
            return false
        }
        say("")
        return true
    }

    private fun showContents() {
        if (!needText()) return
        val rows = Outline.contents(blocks)
        if (rows.isEmpty()) {
            AlertDialog.Builder(this).setTitle("Contents").setMessage("This book has no headings to list.").setPositiveButton("OK", null).show()
            return
        }
        val labels = rows.map { "    ".repeat(it.level - 1) + it.text + " \u00b7 " + pctOf(it.at) + "%" }.toTypedArray()
        AlertDialog.Builder(this)
            .setTitle("Contents")
            .setItems(labels) { _, which -> goTo(rows[which].at) }
            .setNegativeButton("Close", null)
            .show()
    }

    private fun showFind() {
        if (!needText()) return
        val input = WipeEditText(this)
        input.inputType = InputType.TYPE_CLASS_TEXT
        input.hint = "Find in this book"
        AlertDialog.Builder(this)
            .setTitle("Find")
            .setView(input)
            .setPositiveButton("Find") { _, _ -> showFound(Outline.search(blocks, input.text.toString())) }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun showFound(r: Found) {
        if (r.hits.isEmpty()) {
            AlertDialog.Builder(this).setTitle("Find").setMessage("Not found. Type at least two letters.").setPositiveButton("OK", null).show()
            return
        }
        val labels = r.hits.map { it.text + " \u00b7 " + pctOf(it.at) + "%" }.toTypedArray()
        val n = r.hits.size
        AlertDialog.Builder(this)
            .setTitle(if (r.more) "First $n matches" else "$n match" + if (n == 1) "" else "es")
            .setItems(labels) { _, which -> goTo(r.hits[which].at) }
            .setNegativeButton("Close", null)
            .show()
    }

    private fun saveMarks(list: List<Bookmark>) {
        marks = list
        if (!store.write(list)) say("The bookmarks could not be saved.")
    }

    private fun mineNow(): List<Bookmark> {
        val b = book ?: return emptyList()
        return marks.filter { it.hash == b.hash }.sortedBy { it.at }
    }

    private fun showMarks() {
        val mine = mineNow()
        if (mine.isEmpty()) {
            AlertDialog.Builder(this).setTitle("Bookmarks").setMessage("This book has no bookmarks yet.").setPositiveButton("OK", null).show()
            return
        }
        val labels = mine.map { "${it.label.ifEmpty { "Bookmark" }} · ${it.pct}%" }.toTypedArray()
        val dialog = AlertDialog.Builder(this)
            .setTitle("Bookmarks (hold to rename or remove)")
            .setItems(labels) { _, which -> goTo(mine[which].at.toInt()) }
            .setNegativeButton("Close", null)
            .create()
        dialog.show()
        dialog.listView.setOnItemLongClickListener { _, _, position, _ ->
            dialog.dismiss()
            manage(mine[position])
            true
        }
    }

    private fun manage(m: Bookmark) {
        AlertDialog.Builder(this)
            .setTitle(m.label.ifEmpty { "Bookmark" })
            .setItems(arrayOf("Rename", "Remove")) { _, which ->
                if (which == 0) rename(m) else saveMarks(Bookmarks.remove(marks, m.id))
            }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun rename(m: Bookmark) {
        val input = WipeEditText(this)
        input.inputType = InputType.TYPE_CLASS_TEXT
        input.setText(m.label)
        input.setSelection(input.text.length)
        AlertDialog.Builder(this)
            .setTitle("Rename bookmark")
            .setView(input)
            .setPositiveButton("Save") { _, _ -> saveMarks(Bookmarks.rename(marks, m.id, input.text.toString())) }
            .setNegativeButton("Cancel", null)
            .show()
    }

    private fun spans(runs: List<Run>?, mono: Boolean): CharSequence {
        val sb = SpannableStringBuilder()
        for (r in runs ?: emptyList()) {
            val from = sb.length
            sb.append(r.text)
            val to = sb.length
            if (r.b && r.i) sb.setSpan(StyleSpan(Typeface.BOLD_ITALIC), from, to, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            else if (r.b) sb.setSpan(StyleSpan(Typeface.BOLD), from, to, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            else if (r.i) sb.setSpan(StyleSpan(Typeface.ITALIC), from, to, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (r.code || mono) sb.setSpan(TypefaceSpan("monospace"), from, to, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            if (r.link.isNotEmpty()) {
                sb.setSpan(UnderlineSpan(), from, to, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
                sb.setSpan(ForegroundColorSpan(color(R.color.blue)), from, to, Spanned.SPAN_EXCLUSIVE_EXCLUSIVE)
            }
        }
        return sb
    }

    private inner class BlockAdapter : BaseAdapter() {
        override fun getCount(): Int = blocks.size

        override fun getItem(position: Int): Any = blocks[position]

        override fun getItemId(position: Int): Long = position.toLong()

        override fun getViewTypeCount(): Int = 3

        override fun getItemViewType(position: Int): Int = when (blocks[position].t) {
            "img" -> 1
            "page" -> 2
            else -> 0
        }

        override fun getView(position: Int, convertView: View?, parent: ViewGroup?): View {
            val b = blocks[position]
            if (b.t == "page") {
                val v = convertView as? HorizontalScrollView ?: HorizontalScrollView(this@MainActivity).also {
                    it.isHorizontalScrollBarEnabled = false
                    it.layoutParams = AbsListView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                    it.setPadding(0, 0, 0, dp(8))
                    val image = ImageView(this@MainActivity)
                    image.scaleType = ImageView.ScaleType.FIT_XY
                    image.setBackgroundColor(android.graphics.Color.WHITE)
                    it.addView(image)
                }
                bindPage(v, position)
                return v
            }
            if (b.t == "img") {
                val v = (convertView as? ImageView) ?: ImageView(this@MainActivity).also {
                    it.adjustViewBounds = true
                    it.scaleType = ImageView.ScaleType.FIT_CENTER
                    it.layoutParams = AbsListView.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
                }
                bindPicture(v, b)
                return v
            }
            val v = (convertView as? TextView) ?: TextView(this@MainActivity)
            bind(v, b)
            return v
        }
    }

    private fun bindPage(v: HorizontalScrollView, position: Int) {
        val doc = pdf ?: return
        val image = v.getChildAt(0) as ImageView
        val width = pageWidth()
        image.layoutParams = FrameLayout.LayoutParams(width, pageHeightPx(position))
        image.contentDescription = "Page ${position + 1}"
        val key = position * 1000 + zoom
        val cached = pageCache.get(key)
        if (cached != null) {
            image.setImageBitmap(cached)
            return
        }
        image.setImageDrawable(null)
        if (!pagePending.add(key)) return
        pageWork.execute {
            val bmp = doc.render(position, width)
            ui.post {
                pagePending.remove(key)
                if (pdf === doc && bmp != null) {
                    pageCache.put(key, bmp)
                    adapter.notifyDataSetChanged()
                }
            }
        }
    }

    private fun picture(b: Block): Bitmap? {
        pictures.get(b)?.let { return it }
        val data = b.image ?: return null
        val bounds = BitmapFactory.Options()
        bounds.inJustDecodeBounds = true
        BitmapFactory.decodeByteArray(data, 0, data.size, bounds)
        if (bounds.outWidth <= 0 || bounds.outHeight <= 0) return null
        val target = resources.displayMetrics.widthPixels
        var sample = 1
        while (bounds.outWidth / (sample * 2) >= target && bounds.outHeight / (sample * 2) >= 64) sample *= 2
        val opts = BitmapFactory.Options()
        opts.inSampleSize = sample
        val bmp = try {
            BitmapFactory.decodeByteArray(data, 0, data.size, opts)
        } catch (e: OutOfMemoryError) {
            null
        }
        if (bmp != null) pictures.put(b, bmp)
        return bmp
    }

    private fun bindPicture(v: ImageView, b: Block) {
        val bmp = picture(b)
        v.contentDescription = b.alt
        v.setPadding(dp(8), dp(4), dp(8), dp(10))
        if (bmp != null) v.setImageBitmap(bmp) else v.setImageDrawable(null)
    }

    private fun bind(v: TextView, b: Block) {
        var size = sizeSp.toFloat()
        var face = light
        var gravity = Gravity.START
        var textColor = color(R.color.text)
        var left = 0
        var top = 0
        var bottom = 10
        var content: CharSequence
        when (b.t) {
            "h" -> {
                size = sizeSp * (if (b.level in 1..2 || b.level == 0) 1.35f else 1.15f)
                face = Typeface.create(light, Typeface.BOLD)
                top = 14
                content = if (b.runs != null) spans(b.runs, false) else b.text
            }
            "c" -> {
                gravity = Gravity.CENTER_HORIZONTAL
                content = b.text
            }
            "hr" -> {
                gravity = Gravity.CENTER_HORIZONTAL
                textColor = color(R.color.muted)
                content = "* * *"
            }
            "v" -> {
                left = 16
                content = b.lines.joinToString("\n") { it.text }
            }
            "l" -> {
                face = Typeface.MONOSPACE
                size = sizeSp * 0.85f
                bottom = 0
                content = b.text
            }
            "pre" -> {
                face = Typeface.MONOSPACE
                size = sizeSp * 0.85f
                textColor = color(R.color.blue)
                content = b.text
            }
            "row" -> {
                face = Typeface.MONOSPACE
                size = sizeSp * 0.85f
                bottom = 2
                content = b.cells.joinToString(" | ") { c -> c.joinToString("") { it.text } }
            }
            "q" -> {
                left = 16
                textColor = color(R.color.muted)
                content = spans(b.runs, false)
            }
            "li" -> {
                left = 8 + b.depth * 18
                bottom = 4
                val sb = SpannableStringBuilder("${b.mark} ")
                sb.append(spans(b.runs, false))
                content = sb
            }
            else -> content = if (b.runs != null) spans(b.runs, false) else b.text
        }
        v.setTextSize(TypedValue.COMPLEX_UNIT_SP, size)
        v.typeface = face
        v.gravity = gravity
        v.setTextColor(textColor)
        v.setLineSpacing(0f, 1.25f)
        v.setPadding(dp(14 + left), dp(top), dp(14), dp(bottom))
        v.text = content
    }
}
