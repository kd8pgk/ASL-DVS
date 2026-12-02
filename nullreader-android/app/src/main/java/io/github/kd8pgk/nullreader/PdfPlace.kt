package io.github.kd8pgk.nullreader

object PdfPlace {
    const val UNIT = 10000
    const val MAX_BYTES = 128L * 1024 * 1024
    const val MIN_ZOOM = 100
    const val MAX_ZOOM = 200
    const val STEP = 25

    fun at(page: Int, into: Double): Int = page * UNIT + (into.coerceIn(0.0, 0.9999) * UNIT).toInt()

    fun page(at: Int): Int = if (at < 0) 0 else at / UNIT

    fun into(at: Int): Double = if (at < 0) 0.0 else (at % UNIT).toDouble() / UNIT

    fun length(pages: Int): Int = pages * UNIT

    fun pageHeight(width: Int, pw: Int, ph: Int): Int {
        if (pw <= 0 || ph <= 0) return width
        return maxOf(1, Math.round(width.toDouble() * ph / pw).toInt())
    }

    fun zoomStep(current: Int, direction: Int): Int = (current + direction * STEP).coerceIn(MIN_ZOOM, MAX_ZOOM)

    fun isPdf(head: ByteArray): Boolean {
        val n = minOf(head.size, 1024)
        return String(head, 0, n, Charsets.ISO_8859_1).contains("%PDF-")
    }
}
