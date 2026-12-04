package io.github.kd8pgk.nulldownloader

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.os.Handler
import android.os.Looper
import android.util.AttributeSet
import android.widget.EditText

object ClipWipe {
    const val LABEL = "extract"
    const val HOLD_MS = 60000L
    private val main = Handler(Looper.getMainLooper())

    fun clear(context: Context) {
        runCatching {
            val cm = context.getSystemService(ClipboardManager::class.java) ?: return
            if (Build.VERSION.SDK_INT >= 28) cm.clearPrimaryClip() else cm.setPrimaryClip(ClipData.newPlainText("", ""))
        }
    }

    fun clearOurs(context: Context) {
        runCatching {
            val cm = context.getSystemService(ClipboardManager::class.java) ?: return
            if (cm.primaryClipDescription?.label?.toString() == LABEL) clear(context)
        }
    }

    fun clearSoon(context: Context) {
        val app = context.applicationContext
        main.postDelayed({ clearOurs(app) }, HOLD_MS)
    }
}

class WipeEditText(context: Context) : EditText(context) {
    constructor(context: Context, attrs: AttributeSet?) : this(context)

    override fun onTextContextMenuItem(id: Int): Boolean {
        val r = super.onTextContextMenuItem(id)
        if (id == android.R.id.paste || id == android.R.id.pasteAsPlainText) ClipWipe.clear(context)
        return r
    }
}
