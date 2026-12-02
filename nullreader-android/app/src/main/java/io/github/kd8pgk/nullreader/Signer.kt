package io.github.kd8pgk.nullreader

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.os.Build
import java.security.MessageDigest

object Signer {
    const val REFLOW = "io.github.kd8pgk.nullreader.reflow"
    const val REFLOW_CERT = "35ced60c8dd290806b71e01dacdc93ff27a1d9c452a092c26892e9dd7913bd2c"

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
