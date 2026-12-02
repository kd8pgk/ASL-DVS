package io.github.kd8pgk.nullreader

import android.graphics.Bitmap
import android.graphics.Color
import android.graphics.pdf.PdfRenderer
import android.os.ParcelFileDescriptor
import java.io.File
import java.io.FileOutputStream
import java.io.IOException
import java.io.InputStream
import java.security.MessageDigest

class PdfBook private constructor(
    val name: String,
    val size: Long,
    val hash: String,
    private val fd: ParcelFileDescriptor,
    private val renderer: PdfRenderer,
    val widths: IntArray,
    val heights: IntArray,
) {
    val pages: Int get() = widths.size

    private var closed = false

    fun render(page: Int, width: Int): Bitmap? = synchronized(this) {
        if (closed || page !in 0 until pages) return null
        val h = PdfPlace.pageHeight(width, widths[page], heights[page])
        val bmp = try {
            Bitmap.createBitmap(width, h, Bitmap.Config.ARGB_8888)
        } catch (e: OutOfMemoryError) {
            return null
        }
        bmp.eraseColor(Color.WHITE)
        try {
            val p = renderer.openPage(page)
            try {
                p.render(bmp, null, null, PdfRenderer.Page.RENDER_MODE_FOR_DISPLAY)
            } finally {
                p.close()
            }
        } catch (e: Exception) {
            return null
        }
        bmp
    }

    fun copyTo(out: java.io.OutputStream) {
        val channel = java.io.FileInputStream(fd.fileDescriptor).channel
        val buf = java.nio.ByteBuffer.allocate(64 * 1024)
        var pos = 0L
        while (pos < size) {
            buf.clear()
            val n = channel.read(buf, pos)
            if (n <= 0) break
            out.write(buf.array(), 0, n)
            pos += n
        }
    }

    fun close() {
        synchronized(this) {
            if (closed) return
            closed = true
            try {
                renderer.close()
            } catch (_: Exception) {
            }
            try {
                fd.close()
            } catch (_: IOException) {
            }
        }
    }

    class Opened(val book: PdfBook?, val error: String)

    companion object {
        const val DIR = "pdf"

        fun sweep(cache: File) {
            val d = File(cache, DIR)
            d.listFiles()?.forEach { it.delete() }
        }

        fun open(input: InputStream, fileName: String, cache: File): Opened {
            val dir = File(cache, DIR)
            dir.mkdirs()
            val tmp = File.createTempFile("book", ".pdf", dir)
            try {
                val md = MessageDigest.getInstance("SHA-256")
                var total = 0L
                FileOutputStream(tmp).use { out ->
                    val buf = ByteArray(64 * 1024)
                    while (true) {
                        val n = input.read(buf)
                        if (n < 0) break
                        total += n
                        if (total > PdfPlace.MAX_BYTES) return Opened(null, "the file is larger than ${PdfPlace.MAX_BYTES / 1024 / 1024} MB")
                        md.update(buf, 0, n)
                        out.write(buf, 0, n)
                    }
                }
                val hash = md.digest().joinToString("") { String.format("%02x", it.toInt() and 0xff) }
                val fd = ParcelFileDescriptor.open(tmp, ParcelFileDescriptor.MODE_READ_ONLY)
                tmp.delete()
                val renderer = try {
                    PdfRenderer(fd)
                } catch (e: SecurityException) {
                    fd.close()
                    return Opened(null, "this PDF has a password, so it is not opened")
                } catch (e: IOException) {
                    fd.close()
                    return Opened(null, "this PDF could not be read")
                }
                val n = renderer.pageCount
                if (n < 1) {
                    renderer.close()
                    fd.close()
                    return Opened(null, "this PDF has no pages")
                }
                val w = IntArray(n)
                val h = IntArray(n)
                for (i in 0 until n) {
                    val p = renderer.openPage(i)
                    w[i] = p.width
                    h[i] = p.height
                    p.close()
                }
                return Opened(PdfBook(Bookmarks.baseName(fileName), total, hash, fd, renderer, w, h), "")
            } catch (e: Exception) {
                return Opened(null, "this PDF could not be read")
            } finally {
                tmp.delete()
            }
        }
    }
}
