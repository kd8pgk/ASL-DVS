package io.github.kd8pgk.nullreader.reflow

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.os.Build
import java.security.MessageDigest

object Signer {
    const val NULL_READER = "io.github.kd8pgk.nullreader"
    const val NULL_READER_CERT = "214b927e28ae4ec47db8e79bebda99b73a86c61a6f9b8200d4e99b2680fff7b7"

    fun hex(b: ByteArray): String = b.joinToString("") { String.format(java.util.Locale.US, "%02x", it) }

    fun digest(sig: ByteArray): String = hex(MessageDigest.getInstance("SHA-256").digest(sig))

    fun allMatch(certs: List<String>, expected: String): Boolean = certs.isNotEmpty() && certs.all { it == expected }

    @SuppressLint("PackageManagerGetSignatures")
    @Suppress("DEPRECATION")
    fun certs(c: Context, pkg: String): List<String> {
        val pm = c.packageManager
        val sigs: Array<Signature> = try {
            if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.P) {
                val info = pm.getPackageInfo(pkg, PackageManager.GET_SIGNING_CERTIFICATES).signingInfo ?: return emptyList()
                info.apkContentsSigners ?: return emptyList()
            } else {
                pm.getPackageInfo(pkg, PackageManager.GET_SIGNATURES).signatures ?: return emptyList()
            }
        } catch (e: PackageManager.NameNotFoundException) {
            return emptyList()
        }
        return sigs.map { digest(it.toByteArray()) }
    }

    fun isOurs(c: Context, pkg: String?, expected: String): Boolean = pkg != null && allMatch(certs(c, pkg), expected)
}
