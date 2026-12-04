package io.github.kd8pgk.nullbrowser

import android.content.Context
import android.net.Uri

object Flags {
    private val URI: Uri = Uri.parse("content://io.github.kd8pgk.nulldownloader.flags/sites")

    fun fetch(c: Context): List<String> {
        if (!HandOff.installed(c)) return emptyList()
        if (!Signer.isOurs(c, HandOff.PACKAGE, Signer.NULL_DOWNLOADER_CERT)) return emptyList()
        val info = c.packageManager.resolveContentProvider("io.github.kd8pgk.nulldownloader.flags", 0) ?: return emptyList()
        if (info.packageName != HandOff.PACKAGE) return emptyList()
        return try {
            c.contentResolver.query(URI, null, null, null, null)?.use { cur ->
                val out = ArrayList<String>()
                while (cur.moveToNext()) out.add(cur.getString(0) ?: "")
                out.filter { it.isNotEmpty() }.take(20)
            } ?: emptyList()
        } catch (e: Exception) {
            emptyList()
        }
    }
}
