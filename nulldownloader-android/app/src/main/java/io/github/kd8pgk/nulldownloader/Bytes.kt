package io.github.kd8pgk.nulldownloader

import java.security.MessageDigest

fun u8(b: ByteArray, at: Int): Int = b[at].toInt() and 0xff

fun u16be(b: ByteArray, at: Int): Int = (u8(b, at) shl 8) or u8(b, at + 1)

fun u16le(b: ByteArray, at: Int): Int = u8(b, at) or (u8(b, at + 1) shl 8)

fun u32be(b: ByteArray, at: Int): Long = (u16be(b, at).toLong() shl 16) or u16be(b, at + 2).toLong()

fun u32le(b: ByteArray, at: Int): Long = u16le(b, at).toLong() or (u16le(b, at + 2).toLong() shl 16)

fun latin(b: ByteArray, from: Int, to: Int): String = String(b, from, maxOf(0, minOf(to, b.size) - from), Charsets.ISO_8859_1)

fun hexOf(b: ByteArray): String = b.joinToString("") { String.format(java.util.Locale.US, "%02x", it.toInt() and 0xff) }

fun sha256Hex(b: ByteArray): String = hexOf(MessageDigest.getInstance("SHA-256").digest(b))
