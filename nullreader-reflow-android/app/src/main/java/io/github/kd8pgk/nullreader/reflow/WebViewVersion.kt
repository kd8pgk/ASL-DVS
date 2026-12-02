package io.github.kd8pgk.nullreader.reflow

object WebViewVersion {
    const val MIN_MAJOR = 120

    fun major(versionName: String?): Int = versionName?.substringBefore('.')?.toIntOrNull() ?: 0

    fun ok(versionName: String?): Boolean = major(versionName) >= MIN_MAJOR
}
