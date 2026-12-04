package io.github.kd8pgk.nulldownloader

import android.content.Context
import android.graphics.Typeface
import android.graphics.drawable.GradientDrawable
import android.util.TypedValue
import android.view.Gravity
import android.view.MotionEvent
import android.view.View
import android.view.ViewGroup
import android.view.accessibility.AccessibilityManager
import android.widget.Button
import android.widget.LinearLayout
import android.widget.PopupWindow
import android.widget.ScrollView
import android.widget.TextView

object Chrome {
    class Item(val label: () -> String, val enabled: () -> Boolean = { true }, val keepOpen: Boolean = false, val deliberate: Boolean = false, val action: () -> Unit)

    fun dp(context: Context, n: Int): Int = (n * context.resources.displayMetrics.density).toInt()

    fun color(context: Context, id: Int): Int = context.resources.getColor(id, context.theme)

    fun text(context: Context, value: String, size: Float, color: Int, bold: Boolean = false): TextView {
        val t = TextView(context)
        t.text = value
        t.textSize = size
        t.setTextColor(color)
        if (bold) t.setTypeface(t.typeface, Typeface.BOLD)
        return t
    }

    fun smallButton(context: Context, label: String, onClick: () -> Unit): Button {
        val b = Button(context, null, android.R.attr.buttonStyleSmall)
        b.text = label
        b.isAllCaps = false
        b.minWidth = 0
        b.setOnClickListener { onClick() }
        return b
    }

    @Suppress("DEPRECATION")
    private fun versionOf(context: Context): String = try {
        context.packageManager.getPackageInfo(context.packageName, 0).versionName ?: ""
    } catch (e: Exception) {
        ""
    }

    fun titleLine(context: Context, name: String): View {
        val row = LinearLayout(context)
        row.orientation = LinearLayout.HORIZONTAL
        row.gravity = Gravity.CENTER_VERTICAL
        row.setBackgroundColor(color(context, R.color.bar))
        row.setPadding(dp(context, 12), dp(context, 6), dp(context, 12), dp(context, 2))
        val title = TextView(context)
        title.text = name
        title.textSize = 18f
        title.maxLines = 1
        title.setTextColor(color(context, R.color.amber))
        title.setTypeface(title.typeface, Typeface.BOLD)
        row.addView(title, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        val version = TextView(context)
        version.text = versionOf(context)
        version.textSize = 11f
        version.maxLines = 1
        version.setTextColor(color(context, R.color.muted))
        val lp = LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT)
        lp.marginStart = dp(context, 8)
        row.addView(version, lp)
        return row
    }

    fun menuButton(context: Context): TextView {
        val b = TextView(context)
        b.text = "⋮"
        b.textSize = 24f
        b.gravity = Gravity.CENTER
        b.contentDescription = "Menu"
        b.setTextColor(color(context, R.color.text))
        val tv = TypedValue()
        if (context.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true)) b.setBackgroundResource(tv.resourceId)
        b.filterTouchesWhenObscured = true
        b.layoutParams = LinearLayout.LayoutParams(dp(context, 40), dp(context, 40))
        return b
    }

    private var open: PopupWindow? = null

    fun touchOk(deliberate: Boolean, touched: Boolean, exploring: Boolean): Boolean = !deliberate || touched || exploring

    private fun exploring(context: Context): Boolean =
        runCatching { (context.getSystemService(Context.ACCESSIBILITY_SERVICE) as AccessibilityManager).isTouchExplorationEnabled }.getOrDefault(false)

    fun closeMenu() {
        open?.dismiss()
    }

    fun showMenu(anchor: View, items: List<Item>, color: (Int) -> Int = { anchor.resources.getColor(it, anchor.context.theme) }) {
        if (open?.isShowing == true) {
            closeMenu()
            return
        }
        val context = anchor.context
        val box = LinearLayout(context)
        box.orientation = LinearLayout.VERTICAL
        val views = ArrayList<TextView>()
        lateinit var popup: PopupWindow
        fun refresh() {
            items.forEachIndexed { i, item ->
                val v = views[i]
                v.text = item.label()
                val on = item.enabled()
                v.isEnabled = on
                v.alpha = if (on) 1f else 0.4f
            }
        }
        items.forEach { item ->
            val v = TextView(context)
            v.textSize = 16f
            v.minWidth = dp(context, 200)
            v.setTextColor(color(R.color.text))
            v.setPadding(dp(context, 16), dp(context, 12), dp(context, 16), dp(context, 12))
            v.filterTouchesWhenObscured = true
            var touched = false
            v.setOnTouchListener { _, e ->
                if (e.actionMasked == MotionEvent.ACTION_DOWN) touched = true
                false
            }
            v.setOnClickListener {
                val real = touched
                touched = false
                if (!v.isEnabled) return@setOnClickListener
                if (!touchOk(item.deliberate, real, exploring(context))) return@setOnClickListener
                if (item.keepOpen) {
                    item.action()
                    refresh()
                    v.postDelayed({ if (popup.isShowing) refresh() }, 250)
                } else {
                    popup.dismiss()
                    item.action()
                }
            }
            views.add(v)
            box.addView(v, LinearLayout.LayoutParams(ViewGroup.LayoutParams.MATCH_PARENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        }
        refresh()
        val scroll = ScrollView(context)
        scroll.filterTouchesWhenObscured = true
        scroll.addView(box)
        popup = PopupWindow(scroll, ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT, true)
        val bg = GradientDrawable()
        bg.setColor(color(R.color.card))
        bg.setStroke(dp(context, 1), color(R.color.line))
        popup.setBackgroundDrawable(bg)
        popup.isOutsideTouchable = false
        popup.elevation = dp(context, 8).toFloat()
        popup.setOnDismissListener { if (open === popup) open = null }
        open = popup
        popup.showAsDropDown(anchor, 0, 0, Gravity.END)
    }
}
