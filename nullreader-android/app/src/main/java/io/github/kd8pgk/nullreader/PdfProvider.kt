package io.github.kd8pgk.nullreader

import android.content.ContentProvider
import android.content.ContentValues
import android.database.Cursor
import android.net.Uri
import android.os.ParcelFileDescriptor
import java.io.FileNotFoundException

class PdfProvider : ContentProvider() {
    companion object {
        const val AUTHORITY = "io.github.kd8pgk.nullreader.pdf"
        const val PATH = "/book"
        val URI: Uri = Uri.parse("content://$AUTHORITY$PATH")

        @Volatile
        var source: PdfBook? = null
    }

    override fun onCreate(): Boolean = true

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (mode != "r" || uri.path != PATH) throw FileNotFoundException()
        val book = source ?: throw FileNotFoundException()
        val caller = callingPackage
        if (caller != null && !Signer.isOurs(context!!, caller, Signer.REFLOW_CERT)) throw FileNotFoundException()
        val pipe = ParcelFileDescriptor.createPipe()
        Thread {
            try {
                ParcelFileDescriptor.AutoCloseOutputStream(pipe[1]).use { out -> book.copyTo(out) }
            } catch (_: Exception) {
                try {
                    pipe[1].close()
                } catch (_: Exception) {
                }
            }
        }.start()
        return pipe[0]
    }

    override fun query(uri: Uri, projection: Array<out String>?, selection: String?, selectionArgs: Array<out String>?, sortOrder: String?): Cursor? = null

    override fun getType(uri: Uri): String? = null

    override fun insert(uri: Uri, values: ContentValues?): Uri? = null

    override fun delete(uri: Uri, selection: String?, selectionArgs: Array<out String>?): Int = 0

    override fun update(uri: Uri, values: ContentValues?, selection: String?, selectionArgs: Array<out String>?): Int = 0
}
