package io.github.kd8pgk.nulldownloader

import android.content.ContentValues
import android.content.Context
import android.media.MediaScannerConnection
import android.net.Uri
import android.os.Build
import android.os.Environment
import android.provider.MediaStore
import android.webkit.MimeTypeMap
import java.io.File
import java.io.FileInputStream
import java.io.FileOutputStream
import java.util.concurrent.CountDownLatch
import java.util.concurrent.TimeUnit

object Saver {
    fun mimeFor(item: Item): String {
        if (item.verdict != Quarantine.CLEAN) return "application/octet-stream"
        val ext = item.name.substringAfterLast('.', "").lowercase()
        val byExt = if (ext.isEmpty()) null else MimeTypeMap.getSingleton().getMimeTypeFromExtension(ext)
        val typed = item.job.type.substringBefore(';').trim().lowercase()
        return byExt ?: typed.ifEmpty { "application/octet-stream" }.takeIf { Regex("^[a-z0-9.+-]+/[a-z0-9.+-]+$").matches(it) } ?: "application/octet-stream"
    }

    fun save(c: Context, held: File, name: String, mime: String, sha: String): Pair<String, String>? {
        if (sha.isEmpty() || Quarantine.sha256(held) != sha) return null
        return if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.Q) saveStore(c, held, name, mime, sha) else saveOld(c, held, name, mime, sha)
    }

    @android.annotation.TargetApi(29)
    private fun saveStore(c: Context, held: File, name: String, mime: String, sha: String): Pair<String, String>? {
        val r = c.contentResolver
        val values = ContentValues().apply {
            put(MediaStore.Downloads.DISPLAY_NAME, name)
            put(MediaStore.Downloads.MIME_TYPE, mime)
            put(MediaStore.Downloads.RELATIVE_PATH, Environment.DIRECTORY_DOWNLOADS)
            put(MediaStore.Downloads.IS_PENDING, 1)
        }
        val uri = r.insert(MediaStore.Downloads.EXTERNAL_CONTENT_URI, values) ?: return null
        try {
            val wrote = FileInputStream(held).use { input -> (r.openOutputStream(uri, "w") ?: throw IllegalStateException("no output")).use { Downloader.copyHashed(input, it) } }
            val back = (r.openInputStream(uri) ?: throw IllegalStateException("no input")).use { Downloader.hashOf(it) }
            if (wrote != sha || back != sha) throw IllegalStateException("hash changed")
            r.update(uri, ContentValues().apply { put(MediaStore.Downloads.IS_PENDING, 0) }, null, null)
        } catch (e: Exception) {
            try {
                r.delete(uri, null, null)
            } catch (x: Exception) {
            }
            return null
        }
        var shown = name
        r.query(uri, arrayOf(MediaStore.Downloads.DISPLAY_NAME), null, null, null)?.use { if (it.moveToFirst()) shown = it.getString(0) ?: name }
        return uri.toString() to shown
    }

    @Suppress("DEPRECATION")
    private fun saveOld(c: Context, held: File, name: String, mime: String, sha: String): Pair<String, String>? {
        val dir = Environment.getExternalStoragePublicDirectory(Environment.DIRECTORY_DOWNLOADS)
        if (!dir.exists() && !dir.mkdirs()) return null
        val unique = Names.unique(name) { File(dir, it).exists() } ?: return null
        val tmp = File(dir, ".nd-partial-" + System.nanoTime())
        try {
            val wrote = FileInputStream(held).use { input -> FileOutputStream(tmp).use { out -> Downloader.copyHashed(input, out).also { out.fd.sync() } } }
            val back = FileInputStream(tmp).use { Downloader.hashOf(it) }
            if (wrote != sha || back != sha) throw IllegalStateException("hash changed")
            val dest = File(dir, unique)
            if (dest.exists() || !tmp.renameTo(dest)) throw IllegalStateException("not moved")
        } catch (e: Exception) {
            tmp.delete()
            return null
        }
        val dest = File(dir, unique)
        val latch = CountDownLatch(1)
        var found: Uri? = null
        MediaScannerConnection.scanFile(c, arrayOf(dest.path), arrayOf(mime)) { _, uri ->
            found = uri
            latch.countDown()
        }
        latch.await(5, TimeUnit.SECONDS)
        return (found?.toString() ?: "") to unique
    }
}
