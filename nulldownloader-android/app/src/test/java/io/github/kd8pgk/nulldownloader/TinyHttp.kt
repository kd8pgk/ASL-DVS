package io.github.kd8pgk.nulldownloader

import java.io.BufferedInputStream
import java.io.BufferedOutputStream
import java.io.ByteArrayOutputStream
import java.io.InputStream
import java.io.OutputStream
import java.net.InetSocketAddress
import java.net.ServerSocket
import java.net.Socket
import java.net.URI

class Headers {
    private val map = LinkedHashMap<String, MutableList<String>>()

    fun add(name: String, value: String) {
        map.getOrPut(name.lowercase()) { mutableListOf() } += value
    }

    fun getFirst(name: String): String? = map[name.lowercase()]?.firstOrNull()

    fun all(): List<Pair<String, String>> = map.flatMap { (k, v) -> v.map { k to it } }
}

class HttpExchange(private val socket: Socket, val requestURI: URI, val requestHeaders: Headers, val requestBody: ByteArray = ByteArray(0)) {
    val responseHeaders = Headers()
    private val out = BufferedOutputStream(socket.getOutputStream())
    private var sent = false
    val responseBody: OutputStream = object : OutputStream() {
        override fun write(b: Int) = out.write(b)
        override fun write(b: ByteArray, off: Int, len: Int) = out.write(b, off, len)
        override fun flush() = out.flush()
    }

    fun sendResponseHeaders(code: Int, length: Long) {
        if (sent) return
        sent = true
        val sb = StringBuilder("HTTP/1.1 $code X\r\n")
        for ((k, v) in responseHeaders.all()) sb.append(k).append(": ").append(v).append("\r\n")
        sb.append("Content-Length: ").append(if (length > 0) length else 0).append("\r\n")
        sb.append("Connection: close\r\n\r\n")
        out.write(sb.toString().toByteArray(Charsets.ISO_8859_1))
    }

    fun close() {
        try {
            if (!sent) sendResponseHeaders(500, -1)
            out.flush()
        } catch (e: Exception) {
        }
        try {
            socket.close()
        } catch (e: Exception) {
        }
    }
}

class HttpServer private constructor(bind: InetSocketAddress) {
    private val server = ServerSocket()
    private var handler: (HttpExchange) -> Unit = { it.sendResponseHeaders(404, -1) }
    @Volatile private var running = true

    init {
        server.bind(bind)
    }

    val address: InetSocketAddress get() = server.localSocketAddress as InetSocketAddress

    fun createContext(path: String, fn: (HttpExchange) -> Unit) {
        handler = fn
    }

    fun start() {
        Thread {
            while (running) {
                val s = try {
                    server.accept()
                } catch (e: Exception) {
                    break
                }
                Thread { serve(s) }.apply { isDaemon = true }.start()
            }
        }.apply { isDaemon = true }.start()
    }

    private fun line(input: InputStream): String? {
        val buf = ByteArrayOutputStream()
        while (true) {
            val c = input.read()
            if (c < 0) return if (buf.size() == 0) null else buf.toString("ISO-8859-1")
            if (c == '\n'.code) return buf.toString("ISO-8859-1").trimEnd('\r')
            buf.write(c)
        }
    }

    private fun serve(s: Socket) {
        try {
            val input = BufferedInputStream(s.getInputStream())
            val first = line(input) ?: return s.close()
            val target = first.split(" ").getOrNull(1) ?: "/"
            val headers = Headers()
            while (true) {
                val l = line(input) ?: break
                if (l.isEmpty()) break
                val i = l.indexOf(':')
                if (i > 0) headers.add(l.substring(0, i).trim(), l.substring(i + 1).trim())
            }
            val n = headers.getFirst("Content-Length")?.toIntOrNull() ?: 0
            val body = ByteArray(maxOf(0, minOf(n, 10 * 1024 * 1024)))
            var got = 0
            while (got < body.size) {
                val r = input.read(body, got, body.size - got)
                if (r < 0) break
                got += r
            }
            handler(HttpExchange(s, URI(target), headers, body))
        } catch (e: Exception) {
            try {
                s.close()
            } catch (x: Exception) {
            }
        }
    }

    fun stop(delay: Int) {
        running = false
        server.close()
    }

    companion object {
        fun create(bind: InetSocketAddress, backlog: Int): HttpServer = HttpServer(bind)
    }
}
