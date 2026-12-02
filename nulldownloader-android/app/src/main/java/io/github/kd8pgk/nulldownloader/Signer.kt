package io.github.kd8pgk.nulldownloader

import android.annotation.SuppressLint
import android.content.Context
import android.content.pm.PackageManager
import android.content.pm.Signature
import android.os.Build
import java.security.MessageDigest

object Signer {
    const val NULL_BROWSER = "io.github.kd8pgk.nullbrowser"
    const val NULL_DOWNLOADER = "io.github.kd8pgk.nulldownloader"
    const val NULL_BROWSER_CERT = "063558329c61e5e2fcf986045ec2c5f028a21b9d09d945ff86cd9fec7563897e"
    const val NULL_DOWNLOADER_CERT = "4d97018e3bac3ba14e2d279315d4391223c6ee97b40f8dfbc6dffced72011169"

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
