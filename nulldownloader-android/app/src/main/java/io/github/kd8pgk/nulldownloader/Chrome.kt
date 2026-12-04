package io.github.kd8pgk.nulldownloader

import android.content.Context
import android.graphics.Typeface
import android.util.TypedValue
import android.view.Gravity
import android.view.View
import android.view.ViewGroup
import android.widget.LinearLayout
import android.widget.PopupMenu
import android.widget.TextView

object Chrome {
    class Item(val label: () -> String, val enabled: () -> Boolean = { true }, val action: () -> Unit)

    private fun dp(context: Context, n: Int): Int = (n * context.resources.displayMetrics.density).toInt()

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
        row.setBackgroundColor(context.resources.getColor(R.color.bar, context.theme))
        row.setPadding(dp(context, 12), dp(context, 6), dp(context, 12), dp(context, 2))
        val title = TextView(context)
        title.text = name
        title.textSize = 18f
        title.maxLines = 1
        title.setTextColor(context.resources.getColor(R.color.amber, context.theme))
        title.setTypeface(title.typeface, Typeface.BOLD)
        row.addView(title, LinearLayout.LayoutParams(ViewGroup.LayoutParams.WRAP_CONTENT, ViewGroup.LayoutParams.WRAP_CONTENT))
        val version = TextView(context)
        version.text = versionOf(context)
        version.textSize = 11f
        version.maxLines = 1
        version.setTextColor(context.resources.getColor(R.color.muted, context.theme))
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
        b.setTextColor(context.resources.getColor(R.color.text, context.theme))
        val tv = TypedValue()
        if (context.theme.resolveAttribute(android.R.attr.selectableItemBackgroundBorderless, tv, true)) b.setBackgroundResource(tv.resourceId)
        b.layoutParams = LinearLayout.LayoutParams(dp(context, 40), dp(context, 40))
        return b
    }

    fun showMenu(anchor: View, items: List<Item>) {
        val menu = PopupMenu(anchor.context, anchor, Gravity.END)
        items.forEachIndexed { i, item -> menu.menu.add(0, i, i, item.label()).isEnabled = item.enabled() }
        menu.setOnMenuItemClickListener {
            items[it.itemId].action()
            true
        }
        menu.show()
    }
}
