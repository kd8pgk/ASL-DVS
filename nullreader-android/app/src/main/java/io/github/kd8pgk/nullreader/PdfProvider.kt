package io.github.kd8pgk.nullreader

import android.net.Uri
import android.os.ParcelFileDescriptor
import java.io.FileNotFoundException

class PdfProvider : ClosedProvider() {
    companion object {
        const val AUTHORITY = "io.github.kd8pgk.nullreader.pdf"
        const val PATH = "/book"
        val URI: Uri = Uri.parse("content://$AUTHORITY$PATH")

        @Volatile
        var source: PdfBook? = null
    }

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
}
