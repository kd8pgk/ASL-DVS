package io.github.kd8pgk.nullbrowser

import android.content.ClipData
import android.content.ClipboardManager
import android.content.Context
import android.os.Build
import android.util.AttributeSet
import android.view.ActionMode
import android.view.DragEvent
import android.view.KeyEvent
import android.view.Menu
import android.view.MenuItem
import android.view.inputmethod.EditorInfo
import android.view.inputmethod.InputConnection
import android.view.inputmethod.InputConnectionWrapper
import android.webkit.WebView
import android.widget.EditText

object NoClip {
    val MENU_IDS = setOf(
        android.R.id.cut,
        android.R.id.copy,
        android.R.id.paste,
        android.R.id.pasteAsPlainText,
        android.R.id.shareText,
    )

    @Volatile
    var armed: () -> Boolean = { false }

    @Volatile
    var used: (String) -> Unit = {}

    val NAME: String = "__nb" + ByteArray(6).also { java.security.SecureRandom().nextBytes(it) }.joinToString("") { "%02x".format(it) }

    fun js(on: Boolean): String {
        val flag = if (on) "true" else "false"
        return """(function(){try{var N='$NAME';if(window[N]){window[N]($flag);return}var st={a:$flag};Object.defineProperty(window,N,{value:function(v){st.a=!!v},configurable:false,enumerable:false,writable:false});var lock=function(o,n,v){try{Object.defineProperty(o,n,{value:v,writable:false,configurable:false})}catch(e){}};var re=/^(copy|cut|paste)${'$'}/i;var ex=Document.prototype.execCommand;lock(Document.prototype,'execCommand',function execCommand(c){if(re.test(String(c)))return false;return ex.apply(this,arguments)});var q=Document.prototype.queryCommandSupported;lock(Document.prototype,'queryCommandSupported',function queryCommandSupported(c){if(re.test(String(c)))return false;return q.apply(this,arguments)});if(typeof Clipboard==='function'){['read','readText','write','writeText'].forEach(function(m){lock(Clipboard.prototype,m,function(){return Promise.reject(new DOMException('The clipboard is off in Null Browser.','NotAllowedError'))})})}['copy','cut','paste'].forEach(function(t){window.addEventListener(t,function(e){if(st.a&&e.isTrusted)return;e.preventDefault();e.stopImmediatePropagation()},true)})}catch(e){}})();"""
    }

    val JS: String = js(false)

    fun kindOf(code: Int, ctrl: Boolean, shift: Boolean): String? {
        if (code == KeyEvent.KEYCODE_PASTE) return "paste"
        if (code == KeyEvent.KEYCODE_COPY) return "copy"
        if (code == KeyEvent.KEYCODE_CUT) return "cut"
        if (ctrl) {
            if (code == KeyEvent.KEYCODE_V) return "paste"
            if (code == KeyEvent.KEYCODE_C || code == KeyEvent.KEYCODE_INSERT) return "copy"
            if (code == KeyEvent.KEYCODE_X) return "cut"
        }
        if (shift) {
            if (code == KeyEvent.KEYCODE_INSERT) return "paste"
            if (code == KeyEvent.KEYCODE_FORWARD_DEL) return "cut"
        }
        return null
    }

    fun isClipKey(code: Int, ctrl: Boolean, shift: Boolean): Boolean = kindOf(code, ctrl, shift) != null

    fun kindOf(event: KeyEvent): String? = kindOf(event.keyCode, event.isCtrlPressed || event.isMetaPressed, event.isShiftPressed)

    fun isClipKey(event: KeyEvent): Boolean = kindOf(event) != null

    fun menuKind(id: Int): String = when (id) {
        android.R.id.cut -> "cut"
        android.R.id.copy -> "copy"
        android.R.id.paste, android.R.id.pasteAsPlainText -> "paste"
        else -> ""
    }

    fun menuAllowed(id: Int): Boolean = id != android.R.id.shareText && armed()

    fun looksLikePaste(title: CharSequence?, name: String): Boolean =
        (title?.toString() ?: "").contains("paste", ignoreCase = true) || name.contains("paste", ignoreCase = true)

    fun watch(callback: ActionMode.Callback, resources: android.content.res.Resources): ActionMode.Callback {
        val seen = fun(item: MenuItem) {
            val name = runCatching { resources.getResourceEntryName(item.itemId) }.getOrDefault("")
            if (looksLikePaste(item.title, name)) used("paste")
        }
        return if (callback is ActionMode.Callback2) {
            object : ActionMode.Callback2() {
                override fun onCreateActionMode(mode: ActionMode, menu: Menu): Boolean = callback.onCreateActionMode(mode, menu)
                override fun onPrepareActionMode(mode: ActionMode, menu: Menu): Boolean = callback.onPrepareActionMode(mode, menu)
                override fun onActionItemClicked(mode: ActionMode, item: MenuItem): Boolean {
                    val r = callback.onActionItemClicked(mode, item)
                    seen(item)
                    return r
                }
                override fun onDestroyActionMode(mode: ActionMode) = callback.onDestroyActionMode(mode)
                override fun onGetContentRect(mode: ActionMode, view: android.view.View, outRect: android.graphics.Rect) = callback.onGetContentRect(mode, view, outRect)
            }
        } else {
            object : ActionMode.Callback {
                override fun onCreateActionMode(mode: ActionMode, menu: Menu): Boolean = callback.onCreateActionMode(mode, menu)
                override fun onPrepareActionMode(mode: ActionMode, menu: Menu): Boolean = callback.onPrepareActionMode(mode, menu)
                override fun onActionItemClicked(mode: ActionMode, item: MenuItem): Boolean {
                    val r = callback.onActionItemClicked(mode, item)
                    seen(item)
                    return r
                }
                override fun onDestroyActionMode(mode: ActionMode) = callback.onDestroyActionMode(mode)
            }
        }
    }

    fun clear(clipboard: ClipboardManager) {
        if (Build.VERSION.SDK_INT >= 28) clipboard.clearPrimaryClip() else clipboard.setPrimaryClip(ClipData.newPlainText("", ""))
    }
}

object NoMenu : ActionMode.Callback {
    override fun onCreateActionMode(mode: ActionMode, menu: Menu): Boolean = NoClip.armed()
    override fun onPrepareActionMode(mode: ActionMode, menu: Menu): Boolean = false
    override fun onActionItemClicked(mode: ActionMode, item: MenuItem): Boolean = false
    override fun onDestroyActionMode(mode: ActionMode) {}
}

class NoClipConnection(target: InputConnection) : InputConnectionWrapper(target, false) {
    override fun performContextMenuAction(id: Int): Boolean {
        if (id !in NoClip.MENU_IDS) return super.performContextMenuAction(id)
        if (!NoClip.menuAllowed(id)) return true
        val r = super.performContextMenuAction(id)
        if (NoClip.menuKind(id) == "paste") NoClip.used("paste")
        return r
    }
    override fun commitContent(inputContentInfo: android.view.inputmethod.InputContentInfo, flags: Int, opts: android.os.Bundle?): Boolean = false
}

class NoClipEditText(context: Context, attrs: AttributeSet?) : EditText(context, attrs) {
    init {
        isLongClickable = false
        customSelectionActionModeCallback = NoMenu
        customInsertionActionModeCallback = NoMenu
    }

    override fun onTextContextMenuItem(id: Int): Boolean {
        if (id !in NoClip.MENU_IDS) return super.onTextContextMenuItem(id)
        if (!NoClip.menuAllowed(id)) return true
        val r = super.onTextContextMenuItem(id)
        if (NoClip.menuKind(id) == "paste") NoClip.used("paste")
        return r
    }

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val kind = NoClip.kindOf(event) ?: return super.dispatchKeyEvent(event)
        if (!NoClip.armed()) return true
        val r = super.dispatchKeyEvent(event)
        if (kind == "paste" && event.action == KeyEvent.ACTION_DOWN) NoClip.used("paste")
        return r
    }

    override fun onCreateInputConnection(outAttrs: EditorInfo): InputConnection? = super.onCreateInputConnection(outAttrs)?.let { NoClipConnection(it) }

    override fun onDragEvent(event: DragEvent): Boolean = false
}

class NoClipWebView(context: Context, attrs: AttributeSet?) : WebView(context, attrs) {
    override fun startActionMode(callback: ActionMode.Callback?): ActionMode? =
        if (callback != null && NoClip.armed()) super.startActionMode(NoClip.watch(callback, resources)) else null

    override fun startActionMode(callback: ActionMode.Callback?, type: Int): ActionMode? =
        if (callback != null && NoClip.armed()) super.startActionMode(NoClip.watch(callback, resources), type) else null

    override fun dispatchKeyEvent(event: KeyEvent): Boolean {
        val kind = NoClip.kindOf(event) ?: return super.dispatchKeyEvent(event)
        if (!NoClip.armed()) return true
        val r = super.dispatchKeyEvent(event)
        if (kind == "paste" && event.action == KeyEvent.ACTION_DOWN) NoClip.used("paste")
        return r
    }

    override fun onCreateInputConnection(outAttrs: EditorInfo): InputConnection? = super.onCreateInputConnection(outAttrs)?.let { NoClipConnection(it) }

    override fun onDragEvent(event: DragEvent): Boolean = false
}
