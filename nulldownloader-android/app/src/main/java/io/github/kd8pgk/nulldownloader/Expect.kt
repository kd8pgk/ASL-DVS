package io.github.kd8pgk.nulldownloader

object Expect {
    private val HEX = Regex("(?<![0-9A-Fa-f])[0-9A-Fa-f]{64}(?![0-9A-Fa-f])")
    private val PLAIN = Regex("^[0-9a-f]{64}$")

    fun valid(s: String): Boolean = PLAIN.matches(s)

    fun parse(text: String?): String {
        if (text == null || text.length > 2000) return ""
        val found = HEX.findAll(text).map { it.value.lowercase() }.toSet()
        return if (found.size == 1) found.first() else ""
    }

    fun fromGitHub(digest: Any?): String {
        val s = (digest as? String ?: return "").trim()
        if (!s.startsWith("sha256:", ignoreCase = true)) return ""
        return s.substring(7).lowercase().takeIf { valid(it) } ?: ""
    }

    fun judge(v: Verdict, sha: String, expect: String): Verdict {
        if (expect.isEmpty() || sha.isEmpty()) return v
        if (sha == expect) return Verdict(v.verdict, v.label, (if (v.reason.isEmpty()) "" else v.reason + "; ") + "SHA-256 matches the digest it was checked against")
        return Verdict(Quarantine.HELD, v.label, "SHA-256 does not match the digest it was checked against (wanted ${expect.take(12)}…, got ${sha.take(12)}…); it stays held")
    }
}
