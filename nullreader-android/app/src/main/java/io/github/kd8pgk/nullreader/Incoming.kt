package io.github.kd8pgk.nullreader

object Incoming {
    const val VIEW = "android.intent.action.VIEW"

    fun accepts(action: String?, scheme: String?): Boolean = action == VIEW && scheme == "content"
}
