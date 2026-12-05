package io.github.kd8pgk.nullreader.reflow

import android.net.Uri
import android.os.ParcelFileDescriptor
import java.io.File
import java.io.FileInputStream
import java.io.FileNotFoundException

class ResultProvider : ClosedProvider() {
    companion object {
        const val AUTHORITY = "io.github.kd8pgk.nullreader.reflow.result"
        const val PATH = "/out"
        val URI: Uri = Uri.parse("content://$AUTHORITY$PATH")
    }

    override fun openFile(uri: Uri, mode: String): ParcelFileDescriptor {
        if (mode != "r" || uri.path != PATH) throw FileNotFoundException()
        val file = File(File(context!!.cacheDir, Work.DIR), Work.OUT)
        if (!file.isFile) throw FileNotFoundException()
        val pipe = ParcelFileDescriptor.createPipe()
        Thread {
            try {
                FileInputStream(file).use { input ->
                    ParcelFileDescriptor.AutoCloseOutputStream(pipe[1]).use { out -> input.copyTo(out) }
                }
            } catch (_: Exception) {
            } finally {
                file.delete()
            }
        }.start()
        return pipe[0]
    }
}
