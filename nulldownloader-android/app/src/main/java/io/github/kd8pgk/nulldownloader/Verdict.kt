package io.github.kd8pgk.nulldownloader

import java.io.File
import java.io.RandomAccessFile
import java.security.MessageDigest

class Verdict(val verdict: String, val label: String, val reason: String)

object Quarantine {
    const val PEEK_BYTES = 64 * 1024
    const val FULL_CHECK_BYTES = 100L * 1024 * 1024
    const val CLEAN = "clean"
    const val PROGRAM = "program"
    const val HELD = "held"

    private val EICAR = "X5O!P%@AP[4\\PZX54(P^)7CC)7}\$EICAR-STANDARD-ANTIVIRUS-TEST-FILE!\$H+H*".toByteArray(Charsets.ISO_8859_1)

    private val DOC_EXTS = setOf(
        ".epub", ".mobi", ".azw", ".azw3", ".txt", ".html", ".htm", ".pdf", ".zip", ".mp3", ".m4a", ".m4b", ".ogg", ".opus",
        ".flac", ".wav", ".mp4", ".m4v", ".webm", ".mkv", ".jpg", ".jpeg", ".png", ".gif", ".webp", ".doc", ".docx", ".odt",
        ".rtf", ".csv", ".json", ".xml",
    )

    private val OTHER = listOf(
        intArrayOf(0x1f, 0x8b) to "gzip",
        intArrayOf(0xfd, 0x37, 0x7a, 0x58, 0x5a, 0x00) to "xz",
        intArrayOf(0x37, 0x7a, 0xbc, 0xaf, 0x27, 0x1c) to "7z",
        intArrayOf(0x42, 0x5a, 0x68) to "bzip2",
        intArrayOf(0x28, 0xb5, 0x2f, 0xfd) to "zstd",
        intArrayOf(0x4f, 0x67, 0x67, 0x53) to "Ogg",
        intArrayOf(0x66, 0x4c, 0x61, 0x43) to "FLAC",
    )

    private fun starts(b: ByteArray, at: Int, vararg v: Int): Boolean {
        if (b.size < at + v.size) return false
        for (i in v.indices) if ((b[at + i].toInt() and 0xff) != v[i]) return false
        return true
    }

    private fun text(b: ByteArray, from: Int, to: Int): String =
        if (b.size < to) "" else String(b, from, to - from, Charsets.ISO_8859_1)

    private fun extOf(name: String): String {
        val dot = name.lastIndexOf('.')
        return if (dot > 0) name.substring(dot).lowercase() else ""
    }

    private fun isZip(head: ByteArray) = starts(head, 0, 0x50, 0x4b, 0x03, 0x04)

    fun programOf(head: ByteArray, name: String): String {
        if (head.size < 2) return ""
        if (starts(head, 0, 0x7f, 0x45, 0x4c, 0x46)) return "a Linux or Android program"
        if (starts(head, 0, 0xfe, 0xed, 0xfa, 0xce) || starts(head, 0, 0xfe, 0xed, 0xfa, 0xcf) || starts(head, 0, 0xce, 0xfa, 0xed, 0xfe) || starts(head, 0, 0xcf, 0xfa, 0xed, 0xfe)) return "a Mac program"
        if (starts(head, 0, 0xca, 0xfe, 0xba, 0xbe) && head.size >= 8 && (head[7].toInt() and 0xff) < 40 && head[4].toInt() == 0 && head[5].toInt() == 0 && head[6].toInt() == 0) return "a Mac program"
        if (starts(head, 0, 0x4d, 0x5a)) return "a Windows program"
        if (starts(head, 0, 0x23, 0x21)) return "a script"
        if (starts(head, 0, 0x64, 0x65, 0x78, 0x0a)) return "an Android program"
        if (isZip(head) && (extOf(name) == ".apk" || extOf(name) == ".apks" || extOf(name) == ".xapk" || DlChecks.indexOf(head, "AndroidManifest.xml".toByteArray()) >= 0 || DlChecks.indexOf(head, "classes.dex".toByteArray()) >= 0)) return "an Android app (APK)"
        val start = String(head, 0, minOf(head.size, 256), Charsets.ISO_8859_1).removePrefix("ï»¿").trimStart()
        if (start.startsWith("[Desktop Entry]")) return "a desktop launcher"
        return ""
    }

    fun otherLabel(head: ByteArray): String {
        if (isZip(head) && text(head, 30, 58) == "mimetypeapplication/epub+zip") return "EPUB"
        if (text(head, 60, 68) == "BOOKMOBI") return "Kindle"
        if (isZip(head)) return "ZIP"
        for ((bytes, label) in OTHER) if (starts(head, 0, *bytes)) return label
        if (head.size >= 0x8006 && text(head, 0x8001, 0x8006) == "CD001") return "disk image"
        val sample = head.copyOfRange(0, minOf(head.size, 4096))
        if (sample.isNotEmpty() && sample.none { it.toInt() == 0 }) return "text"
        return "other"
    }

    fun check(name: String, type: String?, buf: ByteArray, whole: Boolean): Verdict {
        if (buf.isEmpty()) return Verdict(HELD, "empty", "the file is empty")
        val head = if (buf.size > PEEK_BYTES) buf.copyOfRange(0, PEEK_BYTES) else buf
        val named = DlChecks.kindOfPath(name) ?: DlChecks.kindOfMime(type)
        val real = DlChecks.kindOfHead(head)
        if (DlChecks.indexOf(buf, EICAR) >= 0) return Verdict(HELD, "test file", "it is the EICAR antivirus test file")
        val prog = programOf(head, name)
        if (prog.isNotEmpty()) {
            if (named != null) return Verdict(HELD, named.label, "it is named like a ${named.label} but it is $prog")
            val ext = extOf(name)
            if (ext in DOC_EXTS) return Verdict(HELD, "program", "it is named as a $ext file but it is $prog")
            return Verdict(PROGRAM, "program", "it is $prog")
        }
        if (named != null) {
            val label = named.label
            if (real != named) return Verdict(HELD, label, "it is named like a $label but its first bytes ${if (real != null) "are a ${real.label}" else "are not"}")
            if (!whole) return Verdict(CLEAN, label, "too big for a full check: only its start was checked")
            val hidden = DlChecks.hiddenCodeReason(named, buf)
            if (hidden.isNotEmpty()) return Verdict(HELD, label, hidden)
            val shape = DlChecks.structureOk(named, buf)
            if (!shape.ok) return Verdict(HELD, label, "not really a $label: ${shape.reason}")
            return Verdict(CLEAN, label, "")
        }
        if (real != null) return Verdict(CLEAN, real.label, "")
        return Verdict(CLEAN, otherLabel(head), "")
    }

    fun checkFile(file: File, name: String, type: String?): Pair<Verdict, Long> {
        val size = file.length()
        val whole = size <= FULL_CHECK_BYTES
        val buf = if (whole) file.readBytes() else RandomAccessFile(file, "r").use { r ->
            val b = ByteArray(PEEK_BYTES)
            r.readFully(b)
            b
        }
        return check(name, type, buf, whole) to size
    }

    fun sha256(file: File): String {
        val md = MessageDigest.getInstance("SHA-256")
        file.inputStream().use { input ->
            val buf = ByteArray(64 * 1024)
            while (true) {
                val n = input.read(buf)
                if (n < 0) break
                md.update(buf, 0, n)
            }
        }
        return md.digest().joinToString("") { String.format("%02x", it) }
    }
}
