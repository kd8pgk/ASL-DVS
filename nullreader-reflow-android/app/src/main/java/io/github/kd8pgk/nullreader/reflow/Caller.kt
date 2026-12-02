package io.github.kd8pgk.nullreader.reflow

object Caller {
    const val PDF_AUTHORITY = "io.github.kd8pgk.nullreader.pdf"
    const val PDF_PATH = "/book"

    fun dataOk(scheme: String?, authority: String?, path: String?): Boolean =
        scheme == "content" && authority == PDF_AUTHORITY && path == PDF_PATH

    fun packageOk(pkg: String?): Boolean = pkg == Signer.NULL_READER
}
