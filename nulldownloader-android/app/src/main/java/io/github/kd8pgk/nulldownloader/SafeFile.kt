package io.github.kd8pgk.nulldownloader

import java.io.File
import java.io.FileOutputStream

class SafeFile(private val dir: File, private val name: String) {
    val file get() = File(dir, name)
    val damaged get() = File(dir, "$name.damaged")

    @Synchronized
    fun write(text: String): Boolean {
        dir.mkdirs()
        val tmp = File(dir, "$name.tmp")
        return try {
            FileOutputStream(tmp).use {
                it.write(text.toByteArray(Charsets.UTF_8))
                it.fd.sync()
            }
            if (!tmp.renameTo(file)) throw IllegalStateException("not moved")
            true
        } catch (e: Exception) {
            tmp.delete()
            false
        }
    }

    fun setAside() {
        damaged.delete()
        if (!file.renameTo(damaged)) file.delete()
    }
}
