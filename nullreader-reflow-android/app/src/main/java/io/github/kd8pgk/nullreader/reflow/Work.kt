package io.github.kd8pgk.nullreader.reflow

import java.io.File

object Work {
    const val DIR = "reflow"
    const val DOC = "doc.pdf"
    const val OUT = "out.jsonl"

    fun dir(cache: File): File = File(cache, DIR).also { it.mkdirs() }

    fun sweep(cache: File) {
        File(cache, DIR).listFiles()?.forEach { it.delete() }
    }
}
