package io.github.kd8pgk.nulldownloader

import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URI
import java.net.URL
import java.net.URLEncoder
import java.time.Instant
import java.util.Locale

class GitHubMatch(val owner: String, val repo: String)

class GitHubAsset(val repo: String, val tag: String, val time: Long, val name: String, val url: String, val size: Long, val channel: String = "stable", val digest: String = "")

class GitHubList(val page: PageFiles, val latest: Int)

class GitHubAnswer(val code: Int, val body: String?)

object GitHub {
    const val API = "https://api.github.com"
    const val MAX_JSON_BYTES = 2 * 1024 * 1024
    const val MAX_REPOS = 20
    const val MAX_FILES = 200
    private const val OWNER = "[A-Za-z0-9](?:[A-Za-z0-9-]{0,38})"
    private const val REPO = "[A-Za-z0-9._-]{1,100}"
    private val OWNER_RE = Regex("^$OWNER$")
    private val REPO_RE = Regex("^$REPO$")
    private val SHORT_RE = Regex("^(?:https?://)?(?:www\\.)?github(?:\\.com)?/($OWNER)(?:/($REPO))?/?$", RegexOption.IGNORE_CASE)
    private val RESERVED = setOf(
        "about", "apps", "blog", "collections", "contact", "customer-stories", "enterprise", "events", "explore", "features", "join", "login",
        "logout", "marketplace", "new", "notifications", "orgs", "organizations", "pricing", "pulls", "issues", "search", "settings",
        "sponsors", "topics", "trending", "security", "site", "readme", "codespaces",
    )
    private val MANUAL_EXTS = setOf("pdf", "epub", "doc", "docx", "odt", "rtf", "md", "txt", "htm", "html", "chm")
    private val SCRIPT_EXTS = setOf("py", "pyc", "sh", "bash", "zsh", "js", "mjs", "cjs", "ts", "ps1", "psm1", "bat", "cmd", "vbs", "pl", "rb", "lua", "php", "tcl", "awk")
    private val MANUAL_WORDS = Regex("(^|[^a-z])(manual|guide|handbook|readme)([^a-z]|$)", RegexOption.IGNORE_CASE)

    private fun parse(path: String): GitHubMatch? {
        val parts = path.split('/').filter { it.isNotEmpty() }
        if (parts.isEmpty() || parts.size > 2) return null
        val owner = parts[0]
        val repo = parts.getOrNull(1)?.replace(Regex("\\.git$", RegexOption.IGNORE_CASE), "") ?: ""
        if (!OWNER_RE.matches(owner) || owner.lowercase() in RESERVED) return null
        if (repo.isNotEmpty() && !REPO_RE.matches(repo)) return null
        return GitHubMatch(owner, repo)
    }

    fun shorthand(text: String?): String {
        val m = SHORT_RE.find((text ?: "").trim()) ?: return ""
        val r = parse("/" + m.groupValues[1] + (if (m.groupValues[2].isNotEmpty()) "/" + m.groupValues[2] else "")) ?: return ""
        return "https://github.com/${r.owner}" + if (r.repo.isNotEmpty()) "/${r.repo}" else ""
    }

    fun match(url: String): GitHubMatch? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        if ((u.scheme ?: "").lowercase() != "https" || (u.host ?: "").lowercase() != "github.com" || u.rawQuery != null || u.port != -1) return null
        return parse(u.rawPath ?: "")
    }

    private fun enc(s: String) = URLEncoder.encode(s, "UTF-8")

    fun reposUrl(api: String, owner: String) = "$api/users/${enc(owner)}/repos?per_page=100&sort=pushed&type=owner"

    fun releasesUrl(api: String, owner: String, repo: String) = "$api/repos/${enc(owner)}/${enc(repo)}/releases?per_page=100"

    fun extOf(name: String): String = Regex("\\.([A-Za-z0-9]{1,9})$").find(name)?.groupValues?.get(1)?.lowercase() ?: ""

    fun excluded(name: String): Boolean {
        val ext = extOf(name)
        return ext in MANUAL_EXTS || ext in SCRIPT_EXTS || MANUAL_WORDS.containsMatchIn(name)
    }

    fun reposFrom(body: String?, owner: String): List<String>? {
        val list = MiniJson.list(MiniJson.parse(body)) ?: return null
        val out = mutableListOf<String>()
        for (raw in list) {
            val r = MiniJson.map(raw) ?: continue
            if (r["fork"] == true) continue
            val name = r["name"] as? String ?: continue
            if (!REPO_RE.matches(name)) continue
            val login = MiniJson.map(r["owner"])?.get("login") as? String ?: owner
            if (!login.equals(owner, ignoreCase = true)) continue
            out += name
            if (out.size >= MAX_REPOS) break
        }
        return out
    }

    private fun time(v: Any?): Long = try {
        Instant.parse(v as? String ?: "").toEpochMilli()
    } catch (e: Exception) {
        0L
    }

    fun assetsFrom(body: String?, owner: String, repo: String): List<GitHubAsset>? {
        val list = MiniJson.list(MiniJson.parse(body)) ?: return null
        val prefix = "https://github.com/$owner/$repo/releases/download/".lowercase()
        val out = mutableListOf<GitHubAsset>()
        for (raw in list) {
            val rel = MiniJson.map(raw) ?: continue
            if (rel["draft"] == true) continue
            val assets = MiniJson.list(rel["assets"]) ?: continue
            val t = time(rel["published_at"]).takeIf { it > 0 } ?: time(rel["created_at"])
            val tag = (rel["tag_name"] as? String ?: "").take(100)
            val channel = if (rel["prerelease"] == true) "testing" else "stable"
            for (a in assets) {
                val m = MiniJson.map(a) ?: continue
                val name = m["name"] as? String ?: continue
                val link = Links.normalize(m["browser_download_url"] as? String).first ?: continue
                if (!link.url.lowercase().startsWith(prefix)) continue
                val size = MiniJson.number(m["size"]).let { if (it.isNaN() || it < 0 || it > 1e15) 0L else it.toLong() }
                out += GitHubAsset(repo, tag, t, Names.safe(name.take(200)), link.url, size, channel, Expect.fromGitHub(m["digest"]))
            }
        }
        return out
    }

    fun appKey(a: GitHubAsset): String = (a.repo + "/" + a.channel + "/" + a.name.replace(Regex("\\d+(?:\\.\\d+)*"), "#")).lowercase()

    fun sizeText(n: Long): String = when {
        n <= 0 -> ""
        n >= 1024L * 1024 * 1024 -> String.format(Locale.US, "%.2f GB", n / (1024.0 * 1024 * 1024))
        n >= 1024L * 1024 -> String.format(Locale.US, "%.1f MB", n / (1024.0 * 1024))
        else -> "${maxOf(1L, Math.round(n / 1024.0))} KB"
    }

    fun build(assets: List<GitHubAsset>): GitHubList {
        val sorted = assets.sortedWith(compareByDescending<GitHubAsset> { it.time }.thenBy { it.name })
        val seen = HashSet<String>()
        val keys = HashSet<String>()
        val latest = mutableListOf<GitHubAsset>()
        val older = mutableListOf<GitHubAsset>()
        var left = 0
        for (a in sorted) {
            if (!seen.add(a.url)) continue
            if (excluded(a.name)) {
                left += 1
                continue
            }
            if (keys.add(appKey(a))) latest += a else older += a
        }
        latest.sortWith(compareBy<GitHubAsset> { it.repo }.thenBy { if (it.channel == "stable") 0 else 1 }.thenBy { it.name })
        val newest = latest.toHashSet()
        val all = latest + older
        val files = all.take(MAX_FILES).map { a ->
            PageFile(a.url, a.name, "github.com", extOf(a.name), false, listOf(a.repo, a.tag, if (a.channel == "testing") "Testing" else "Stable", if (a in newest) "latest" else "older", sizeText(a.size), if (a.digest.isNotEmpty()) "SHA-256 published" else "").filter { it.isNotEmpty() }.joinToString(" · "), a.digest)
        }
        return GitHubList(PageFiles(files, left, all.size), latest.size)
    }

    fun get(url: String, userAgent: String): GitHubAnswer {
        val c = URL(url).openConnection() as HttpURLConnection
        try {
            c.instanceFollowRedirects = false
            c.connectTimeout = 30000
            c.readTimeout = 30000
            c.useCaches = false
            c.setRequestProperty("Accept", "application/vnd.github+json")
            c.setRequestProperty("User-Agent", userAgent)
            val code = c.responseCode
            if (code != 200) return GitHubAnswer(code, null)
            val out = ByteArrayOutputStream()
            c.inputStream.use { s ->
                val buf = ByteArray(16384)
                while (true) {
                    val n = s.read(buf)
                    if (n < 0) break
                    out.write(buf, 0, n)
                    if (out.size() > MAX_JSON_BYTES) return GitHubAnswer(-2, null)
                }
            }
            return GitHubAnswer(200, out.toString("UTF-8"))
        } finally {
            c.disconnect()
        }
    }

    fun refused(code: Int, m: GitHubMatch): String = when (code) {
        403, 429 -> "GitHub refused the lookup (it allows 60 anonymous lookups an hour; try again later)"
        404 -> "GitHub has no " + if (m.repo.isNotEmpty()) "repository named ${m.owner}/${m.repo}" else "user or organization named ${m.owner}"
        -2 -> "GitHub's answer was too big"
        else -> "GitHub did not answer (HTTP $code)"
    }

    fun lookup(m: GitHubMatch, api: String = API, fetch: (String) -> GitHubAnswer): ItemResult {
        val repos = if (m.repo.isNotEmpty()) listOf(m.repo) else {
            val r = try {
                fetch(reposUrl(api, m.owner))
            } catch (e: Exception) {
                return ItemResult(DownloadQueue.FAILED, "GitHub did not answer (${e.javaClass.simpleName})")
            }
            if (r.code != 200) return ItemResult(DownloadQueue.FAILED, refused(r.code, m))
            reposFrom(r.body, m.owner) ?: return ItemResult(DownloadQueue.FAILED, "GitHub sent a list that could not be read")
        }
        val assets = mutableListOf<GitHubAsset>()
        var skipped = 0
        for (repo in repos) {
            val r = try {
                fetch(releasesUrl(api, m.owner, repo))
            } catch (e: Exception) {
                GitHubAnswer(-1, null)
            }
            if (r.code != 200) {
                if (m.repo.isNotEmpty()) return ItemResult(DownloadQueue.FAILED, if (r.code == -1) "GitHub did not answer" else refused(r.code, m))
                skipped += 1
                continue
            }
            assetsFrom(r.body, m.owner, repo)?.let { assets += it }
        }
        val list = build(assets)
        val p = list.page
        val where = if (m.repo.isNotEmpty()) "${m.owner}/${m.repo}" else "${m.owner} (${repos.size} repositor${if (repos.size == 1) "y" else "ies"})"
        val parts = mutableListOf("GitHub $where: ${p.total} release download${if (p.total == 1) "" else "s"}, ${list.latest} latest")
        if (p.others > 0) parts += "${p.others} manual${if (p.others == 1) "" else "s"} and scripts left out"
        if (skipped > 0) parts += "$skipped repositor${if (skipped == 1) "y" else "ies"} could not be read"
        return ItemResult(DownloadQueue.PAGE, parts.joinToString("; "), page = p)
    }

    const val UPDATE_OWNER = "kd8pgk"
    const val UPDATE_REPO = "ASL-DVS"
    const val UPDATE_PAGES = 6
    const val UPDATE_PER_PAGE = 50
    val UPDATE_ANDROID = listOf("nullbrowser-android" to "Null Browser Mobile", "nulldownloader-android" to "Null Downloader Mobile", "nullreader-android" to "Null Reader Mobile", "nullreader-reflow-android" to "Null Reader Reflow")
    val UPDATE_DESKTOP = listOf("desktop" to "Node Controller Desktop", "nullbrowser" to "Null Browser", "nulldownloader" to "Null Downloader", "nullreader" to "Null Reader")
    val UPDATE_WINDOWS = listOf("desktop-win" to "Node Controller Desktop Win", "nullbrowser-win" to "Null Browser Win", "nulldownloader-win" to "Null Downloader Win", "nullreader-win" to "Null Reader Win")
    private val FAMILY_RE = Regex("^(.+)-v\\d+(?:\\.\\d+){1,3}$")

    fun updateUrl(platform: String) = "https://github.com/$UPDATE_OWNER/$UPDATE_REPO?update=$platform"

    fun updatePlatform(url: String): String? {
        val u = try {
            URI(url)
        } catch (e: Exception) {
            return null
        }
        if ((u.scheme ?: "").lowercase() != "https" || (u.host ?: "").lowercase() != "github.com" || u.port != -1) return null
        if (u.rawPath != "/$UPDATE_OWNER/$UPDATE_REPO") return null
        return when (u.rawQuery) {
            "update=android" -> "android"
            "update=desktop" -> "desktop"
            "update=windows" -> "windows"
            else -> null
        }
    }

    fun updateFamilies(platform: String) = when (platform) {
        "android" -> UPDATE_ANDROID
        "windows" -> UPDATE_WINDOWS
        else -> UPDATE_DESKTOP
    }

    fun platformName(platform: String) = when (platform) {
        "android" -> "Android"
        "windows" -> "Windows"
        else -> "desktop"
    }

    fun updateExt(platform: String) = when (platform) {
        "android" -> "apk"
        "windows" -> "exe"
        else -> "appimage"
    }

    fun updatesFrom(assets: List<GitHubAsset>, platform: String): List<Pair<String, GitHubAsset>> {
        val families = updateFamilies(platform)
        val ext = updateExt(platform)
        val out = mutableListOf<Pair<String, GitHubAsset>>()
        for ((family, label) in families) {
            val best = assets
                .filter { it.channel == "testing" && extOf(it.name) == ext && FAMILY_RE.find(it.tag)?.groupValues?.get(1) == family }
                .maxWithOrNull(compareBy<GitHubAsset> { it.time }.thenBy { it.tag })
            if (best != null) out += label to best
        }
        return out
    }

    fun updatePageUrl(api: String, page: Int) = releasesUrl(api, UPDATE_OWNER, UPDATE_REPO).replace("per_page=100", "per_page=$UPDATE_PER_PAGE") + "&page=$page"

    val UPDATE_PACKAGES = mapOf("nullbrowser-android" to "io.github.kd8pgk.nullbrowser", "nulldownloader-android" to "io.github.kd8pgk.nulldownloader", "nullreader-android" to "io.github.kd8pgk.nullreader", "nullreader-reflow-android" to "io.github.kd8pgk.nullreader.reflow")

    fun versionParts(v: String): List<Int>? {
        val parts = v.trim().removePrefix("v").split(".")
        if (parts.size !in 2..4) return null
        return parts.map { it.toIntOrNull() ?: return null }
    }

    fun isNewer(available: String, installed: String): Boolean {
        val a = versionParts(available) ?: return true
        val i = versionParts(installed) ?: return true
        for (k in 0 until 4) {
            val x = a.getOrElse(k) { 0 }
            val y = i.getOrElse(k) { 0 }
            if (x != y) return x > y
        }
        return false
    }

    fun lookupUpdate(platform: String, api: String = API, installed: (String) -> String? = { null }, fetch: (String) -> GitHubAnswer): ItemResult {
        val families = updateFamilies(platform)
        val assets = mutableListOf<GitHubAsset>()
        for (page in 1..UPDATE_PAGES) {
            val r = try {
                fetch(updatePageUrl(api, page))
            } catch (e: Exception) {
                GitHubAnswer(-1, null)
            }
            if (r.code != 200) {
                if (page > 1 && assets.isNotEmpty()) break
                return ItemResult(DownloadQueue.FAILED, if (r.code == -1) "GitHub did not answer" else refused(r.code, GitHubMatch(UPDATE_OWNER, UPDATE_REPO)))
            }
            val got = assetsFrom(r.body, UPDATE_OWNER, UPDATE_REPO) ?: return ItemResult(DownloadQueue.FAILED, "GitHub sent a list that could not be read")
            if (got.isEmpty() && MiniJson.list(MiniJson.parse(r.body)).isNullOrEmpty()) break
            assets += got
            if (updatesFrom(assets, platform).size == families.size) break
        }
        val found = updatesFrom(assets, platform)
        val name = platformName(platform)
        if (found.isEmpty()) return ItemResult(DownloadQueue.FAILED, "No testing build of the Null $name apps was found on GitHub")
        val current = mutableListOf<String>()
        val files = mutableListOf<PageFile>()
        for ((label, a) in found) {
            val version = Regex("-v(\\d+(?:\\.\\d+){1,3})$").find(a.tag)?.groupValues?.get(1) ?: a.tag
            val family = FAMILY_RE.find(a.tag)?.groupValues?.get(1) ?: ""
            val have = if (platform == "android") installed(family) else null
            if (have != null && !isNewer(version, have)) {
                current += "$label $have"
                continue
            }
            val state = if (platform != "android") "" else if (have == null) "not installed" else "installed $have"
            files += PageFile(a.url, a.name, "github.com", extOf(a.name), false, listOf(label, version, "Testing", state, sizeText(a.size), if (a.digest.isNotEmpty()) "SHA-256 published" else "").filter { it.isNotEmpty() }.joinToString(" · "), a.digest)
        }
        if (files.isEmpty()) return ItemResult(DownloadQueue.FAILED, "Everything installed is up to date: " + current.joinToString(", "))
        val missing = families.size - found.size
        val head = "Newer testing builds of the Null $name apps: ${files.size}" + (if (current.isNotEmpty()) ", ${current.size} up to date" else "") + if (missing > 0) ", $missing not found" else ""
        return ItemResult(DownloadQueue.PAGE, head, page = PageFiles(files, 0, files.size))
    }
}
