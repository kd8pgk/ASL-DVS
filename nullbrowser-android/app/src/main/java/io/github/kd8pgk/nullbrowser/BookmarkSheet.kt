package io.github.kd8pgk.nullbrowser

import android.app.Activity
import android.app.Dialog
import android.graphics.Color
import android.graphics.Typeface
import android.view.Gravity
import android.view.ViewGroup
import android.widget.Button
import android.widget.HorizontalScrollView
import android.widget.LinearLayout
import android.widget.ScrollView
import android.widget.TextView

class BookmarkSheet(
    private val activity: Activity,
    private val list: BookmarkList,
    private val onOpen: (String) -> Unit,
    private val onImport: () -> Unit,
) {
    private val dialog = Dialog(activity, R.style.Theme_NullBrowser)
    private val box = LinearLayout(activity)
    private val note = TextView(activity)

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

    init {
        val root = LinearLayout(activity)
        root.orientation = LinearLayout.VERTICAL
        root.setBackgroundColor(color(R.color.bg))
        val head = LinearLayout(activity)
        head.orientation = LinearLayout.HORIZONTAL
        head.gravity = Gravity.CENTER_VERTICAL
        head.setBackgroundColor(color(R.color.bar))
        head.setPadding(dp(12), dp(8), dp(8), dp(8))
        head.addView(text("Bookmarks", 18f, R.color.amber, true), LinearLayout.LayoutParams(0, ViewGroup.LayoutParams.WRAP_CONTENT, 1f))
        head.addView(button("Import…") { onImport() })
        head.addView(button("Close") { dialog.dismiss() })
        root.addView(head)
        val scroll = ScrollView(activity)
        val content = LinearLayout(activity)
        content.orientation = LinearLayout.VERTICAL
        content.setPadding(dp(12), dp(8), dp(12), dp(24))
        note.textSize = 13f
        note.setTextColor(color(R.color.muted))
        note.setPadding(0, 0, 0, dp(8))
        content.addView(note)
        box.orientation = LinearLayout.VERTICAL
        content.addView(box)
        scroll.addView(content)
        root.addView(scroll, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, 0, 1f))
        dialog.setContentView(root)
        dialog.window?.setBackgroundDrawable(android.graphics.drawable.ColorDrawable(Color.BLACK))
    }

    fun show() {
        render()
        dialog.show()
    }

    fun refresh() {
        if (dialog.isShowing) render()
    }

    fun dismiss() {
        if (dialog.isShowing) dialog.dismiss()
    }

    private fun render() {
        box.removeAllViews()
        val all = list.all()
        note.text = if (all.isEmpty()) "No bookmarks yet. Import another browser's exported bookmarks file; they are kept only until Null Browser closes." else "${all.size} bookmark${if (all.size == 1) "" else "s"}, kept only until Null Browser closes."
        for (b in all) {
            val card = LinearLayout(activity)
            card.orientation = LinearLayout.VERTICAL
            card.setBackgroundColor(color(R.color.card))
            card.setPadding(dp(10), dp(8), dp(10), dp(8))
            val lp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT)
            lp.bottomMargin = dp(6)
            card.layoutParams = lp
            card.addView(text(b.title, 14f, R.color.text))
            card.addView(text(b.url, 12f, R.color.muted))
            val scroll = HorizontalScrollView(activity)
            val line = LinearLayout(activity)
            line.orientation = LinearLayout.HORIZONTAL
            line.addView(button("Open") {
                dialog.dismiss()
                onOpen(b.url)
            })
            line.addView(button("Remove") {
                list.remove(b.id)
                render()
            })
            scroll.addView(line)
            card.addView(scroll)
            box.addView(card)
        }
    }
}
