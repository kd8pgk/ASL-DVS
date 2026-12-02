package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test
import java.nio.file.Files

class GitHubTest {
    private fun dl(repo: String, tag: String, name: String) =
        """{"name":"$name","size":6291456,"browser_download_url":"https://github.com/kd8pgk/$repo/releases/download/$tag/$name"}"""

    private val releases = """[
        {"tag_name":"android-v0.10.38","published_at":"2026-11-10T00:00:00Z","assets":[${dl("ASL-DVS", "android-v0.10.38", "NodeTalker-0.10.38.apk")}]},
        {"tag_name":"android-v0.10.39","published_at":"2026-11-11T00:00:00Z","prerelease":true,"assets":[${dl("ASL-DVS", "android-v0.10.39", "NodeTalker-0.10.39.apk")}]},
        {"tag_name":"android-v0.10.40","published_at":"2026-11-12T00:00:00Z","prerelease":true,"assets":[${dl("ASL-DVS", "android-v0.10.40", "NodeTalker-0.10.40.apk")}]},
        {"tag_name":"desktop-v0.12.1","published_at":"2026-11-20T00:00:00Z","assets":[${dl("ASL-DVS", "desktop-v0.12.1", "NodeController-0.12.1.AppImage")},${dl("ASL-DVS", "desktop-v0.12.1", "install.sh")},${dl("ASL-DVS", "desktop-v0.12.1", "User_Manual.pdf")},${dl("ASL-DVS", "desktop-v0.12.1", "Quick-Guide-1.2.zip")},${dl("ASL-DVS", "desktop-v0.12.1", "tool.py")}]},
        {"tag_name":"draft","draft":true,"assets":[${dl("ASL-DVS", "draft", "Secret-1.0.apk")}]},
        {"tag_name":"evil","published_at":"2026-11-30T00:00:00Z","assets":[{"name":"x.apk","browser_download_url":"https://evil.example/x.apk"},{"name":"y.apk","browser_download_url":"https://github.com/other/repo/releases/download/v1/y.apk"}]}
    ]"""

    @Test
    fun shortFormsAndRepoLinksAreUnderstood() {
        assertEquals("https://github.com/kd8pgk", GitHub.shorthand("github/kd8pgk"))
        assertEquals("https://github.com/KD8PGK", GitHub.shorthand("GitHub/KD8PGK"))
        assertEquals("https://github.com/kd8pgk/ASL-DVS", GitHub.shorthand("github.com/kd8pgk/ASL-DVS/"))
        assertEquals("", GitHub.shorthand("github/kd8pgk/ASL-DVS/releases"))
        assertEquals("", GitHub.shorthand("github/features"))
        assertEquals("", GitHub.shorthand("github/-bad"))
        assertEquals("kd8pgk", GitHub.match("https://github.com/kd8pgk")!!.owner)
        assertEquals("ASL-DVS", GitHub.match("https://github.com/kd8pgk/ASL-DVS.git")!!.repo)
        for (u in listOf("http://github.com/kd8pgk", "https://github.com/kd8pgk/ASL-DVS/releases", "https://github.com/kd8pgk?tab=repos", "https://gist.github.com/kd8pgk", "https://github.com/", "https://github.com/login")) assertNull(u, GitHub.match(u))
        assertEquals("https://api.github.com/users/kd8pgk/repos?per_page=100&sort=pushed&type=owner", GitHub.reposUrl(GitHub.API, "kd8pgk"))
    }

    @Test
    fun newestOfEachAppFirstAndManualsAndScriptsLeftOut() {
        val assets = GitHub.assetsFrom(releases, "kd8pgk", "ASL-DVS")!!
        assertEquals(8, assets.size)
        val list = GitHub.build(assets)
        assertEquals(listOf("NodeController-0.12.1.AppImage", "NodeTalker-0.10.38.apk", "NodeTalker-0.10.40.apk", "NodeTalker-0.10.39.apk"), list.page.files.map { it.name })
        assertEquals(3, list.latest)
        assertEquals(4, list.page.total)
        assertEquals(4, list.page.others)
        assertEquals("ASL-DVS · android-v0.10.38 · Stable · latest · 6.0 MB", list.page.files[1].note)
        assertEquals("ASL-DVS · android-v0.10.40 · Testing · latest · 6.0 MB", list.page.files[2].note)
        assertTrue(list.page.files[3].note.contains(" Testing · older "))
        for (n in listOf("a.PDF", "b.sh", "c.ps1", "Install Guide.zip", "README.txt", "run.js")) assertTrue(n, GitHub.excluded(n))
        for (n in listOf("NodeTalker-0.10.39.apk", "NullBrowser-0.24.0.AppImage", "image.img.xz", "guidelines-tool.deb")) assertFalse(n, GitHub.excluded(n))
    }

    @Test
    fun anOwnerIsLookedUpRepoByRepo() {
        val repos = """[{"name":"ASL-DVS","owner":{"login":"kd8pgk"}},{"name":"fork","fork":true,"owner":{"login":"kd8pgk"}},{"name":"gone","owner":{"login":"kd8pgk"}},{"name":"theirs","owner":{"login":"x"}}]"""
        val asked = mutableListOf<String>()
        val r = GitHub.lookup(GitHub.match("https://github.com/kd8pgk")!!, "http://api.test") { url ->
            asked += url
            when {
                url.endsWith("/users/kd8pgk/repos?per_page=100&sort=pushed&type=owner") -> GitHubAnswer(200, repos)
                url.contains("/repos/kd8pgk/ASL-DVS/releases") -> GitHubAnswer(200, releases)
                else -> GitHubAnswer(500, null)
            }
        }
        assertEquals(DownloadQueue.PAGE, r.state)
        assertEquals(3, asked.size)
        assertEquals(4, r.page!!.files.size)
        assertEquals("GitHub kd8pgk (2 repositories): 4 release downloads, 3 latest; 4 manuals and scripts left out; 1 repository could not be read", r.reason)
        val limited = GitHub.lookup(GitHub.match("https://github.com/kd8pgk")!!, "http://api.test") { GitHubAnswer(403, null) }
        assertEquals(DownloadQueue.FAILED, limited.state)
        assertTrue(limited.reason.contains("60 anonymous lookups"))
        val missing = GitHub.lookup(GitHub.match("https://github.com/kd8pgk/nope")!!, "http://api.test") { GitHubAnswer(404, null) }
        assertEquals("GitHub has no repository named kd8pgk/nope", missing.reason)
    }

    @Test
    fun theDownloaderListsARepoInsteadOfFetchingTheGitHubPage() {
        val dir = Files.createTempDirectory("ndm-gh").toFile()
        try {
            val d = Downloader(dir, Meter(), { false }, { true }, {}, {}, gitHubApi = "http://api.test", gitHubGet = { GitHubAnswer(200, releases) })
            val r = d.run(Item(1, "https://github.com/kd8pgk/ASL-DVS", "github.com", "ASL-DVS"))!!
            assertEquals(DownloadQueue.PAGE, r.state)
            assertTrue(r.reason.startsWith("GitHub kd8pgk/ASL-DVS: 4 release downloads"))
            assertEquals("https://github.com/kd8pgk/ASL-DVS/releases/download/desktop-v0.12.1/NodeController-0.12.1.AppImage", r.page!!.files[0].href)
        } finally {
            dir.deleteRecursively()
        }
    }

    @Test
    fun theRealGetterReadsOnlyAPlainAnswer() {
        val server = HttpServer.create(java.net.InetSocketAddress("127.0.0.1", 0), 0)
        val agents = mutableListOf<String>()
        server.createContext("/") { ex ->
            agents += ex.requestHeaders.getFirst("User-Agent") ?: ""
            when (ex.requestURI.path) {
                "/ok" -> {
                    val b = "[]".toByteArray()
                    ex.sendResponseHeaders(200, b.size.toLong())
                    ex.responseBody.write(b)
                }
                "/move" -> {
                    ex.responseHeaders.add("Location", "/ok")
                    ex.sendResponseHeaders(302, -1)
                }
                else -> ex.sendResponseHeaders(403, -1)
            }
            ex.close()
        }
        server.start()
        try {
            val base = "http://127.0.0.1:${server.address.port}"
            assertEquals("[]", GitHub.get("$base/ok", "UA").body)
            assertEquals(302, GitHub.get("$base/move", "UA").code)
            assertEquals(403, GitHub.get("$base/limit", "UA").code)
            assertEquals("UA", agents.first())
        } finally {
            server.stop(0)
        }
    }
}
