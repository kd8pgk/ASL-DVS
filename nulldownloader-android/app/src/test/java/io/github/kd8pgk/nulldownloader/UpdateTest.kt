package io.github.kd8pgk.nulldownloader

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdateTest {
    private fun rel(tag: String, day: Int, vararg names: String, pre: Boolean = true): String {
        val assets = names.joinToString(",") { """{"name":"$it","size":2097152,"browser_download_url":"https://github.com/kd8pgk/ASL-DVS/releases/download/$tag/$it"}""" }
        return """{"tag_name":"$tag","published_at":"2026-12-${"%02d".format(day)}T00:00:00Z","prerelease":$pre,"assets":[$assets]}"""
    }

    private val page1 = "[" + listOf(
        rel("nulldownloader-android-v0.17.0", 4, "NullDownloaderMobile-0.17.0.apk"),
        rel("nullbrowser-android-v0.20.0", 4, "NullBrowserMobile-0.20.0.apk"),
        rel("nullbrowser-v0.24.1", 3, "NullBrowser-0.24.1.AppImage"),
        rel("android-v0.10.42", 3, "NodeTalker-0.10.42.apk"),
        rel("nullbrowser-android-v0.19.0", 3, "NullBrowserMobile-0.19.0.apk"),
    ).joinToString(",") + "]"

    private val page2 = "[" + listOf(
        rel("nullreader-android-v0.10.0", 2, "NullReaderMobile-0.10.0.apk"),
        rel("nullreader-reflow-android-v0.2.0", 2, "NullReaderReflow-0.2.0.apk", "notes.pdf"),
        rel("nulldownloader-v0.12.0", 1, "NullDownloader-0.12.0.AppImage"),
        rel("nullreader-v0.6.0", 1, "NullReader-0.6.0.AppImage", pre = false),
        rel("nullreader-v0.6.1", 1, "NullReader-0.6.1.AppImage"),
        rel("desktop-v0.14.0", 1, "NodeController-0.14.0.AppImage"),
        rel("nullbrowser-win-v0.28.0", 1, "NullBrowserWin-0.28.0.exe"),
        rel("nulldownloader-win-v0.20.0", 1, "NullDownloaderWin-0.20.0.exe"),
    ).joinToString(",") + "]"

    private fun fetch(asked: MutableList<String>): (String) -> GitHubAnswer = { url ->
        asked += url
        when {
            url.endsWith("&page=1") -> GitHubAnswer(200, page1)
            url.endsWith("&page=2") -> GitHubAnswer(200, page2)
            else -> GitHubAnswer(200, "[]")
        }
    }

    @Test
    fun onlyTheExactUpdateLinkIsRecognised() {
        assertEquals("android", GitHub.updatePlatform(GitHub.updateUrl("android")))
        assertEquals("desktop", GitHub.updatePlatform(GitHub.updateUrl("desktop")))
        assertEquals("windows", GitHub.updatePlatform(GitHub.updateUrl("windows")))
        for (u in listOf("https://github.com/kd8pgk/ASL-DVS", "https://github.com/kd8pgk/ASL-DVS?update=other", "https://github.com/kd8pgk/ASL-DVS?update=android&x=1", "http://github.com/kd8pgk/ASL-DVS?update=android", "https://github.com/evil/ASL-DVS?update=android", "https://evil.example/kd8pgk/ASL-DVS?update=android")) assertNull(u, GitHub.updatePlatform(u))
        assertNull(GitHub.match(GitHub.updateUrl("android")))
        assertTrue(Links.normalize(GitHub.updateUrl("desktop")).first!!.url.endsWith("?update=desktop"))
    }

    @Test
    fun androidListsTheNewestTestingApkOfEachNullApp() {
        val asked = mutableListOf<String>()
        val r = GitHub.lookupUpdate("android", "http://api.test", fetch = fetch(asked))
        assertEquals(DownloadQueue.PAGE, r.state)
        val files = r.page!!.files
        assertEquals(listOf("NullBrowserMobile-0.20.0.apk", "NullDownloaderMobile-0.17.0.apk", "NullReaderMobile-0.10.0.apk", "NullReaderReflow-0.2.0.apk"), files.map { it.name })
        assertEquals("Null Browser Mobile · 0.20.0 · Testing · not installed · 2.0 MB", files[0].note)
        assertEquals(2, asked.size)
        assertTrue(asked[0].startsWith("http://api.test/repos/kd8pgk/ASL-DVS/releases?per_page=50"))
    }

    @Test
    fun desktopListsTheNewestTestingAppImageAndSkipsStableOnes() {
        val r = GitHub.lookupUpdate("desktop", "http://api.test", fetch = fetch(mutableListOf()))
        assertEquals(DownloadQueue.PAGE, r.state)
        assertEquals(listOf("NodeController-0.14.0.AppImage", "NullBrowser-0.24.1.AppImage", "NullDownloader-0.12.0.AppImage", "NullReader-0.6.1.AppImage"), r.page!!.files.map { it.name })
    }

    @Test
    fun windowsListsTheNewestTestingExeOfEachNullApp() {
        val r = GitHub.lookupUpdate("windows", "http://api.test", fetch = fetch(mutableListOf()))
        assertEquals(DownloadQueue.PAGE, r.state)
        assertEquals(listOf("NullBrowserWin-0.28.0.exe", "NullDownloaderWin-0.20.0.exe"), r.page!!.files.map { it.name })
        assertEquals("Windows", GitHub.platformName("windows"))
        assertEquals(4, GitHub.updateFamilies("windows").size)
    }

    @Test
    fun stopsAskingOnceEveryAppIsFound() {
        val asked = mutableListOf<String>()
        GitHub.lookupUpdate("android", "http://api.test") { url ->
            asked += url
            GitHubAnswer(200, if (url.endsWith("&page=1")) page1 + "" else page2)
        }
        assertEquals(2, asked.size)
        val one = mutableListOf<String>()
        GitHub.lookupUpdate("desktop", "http://api.test", fetch = fetch(one))
        assertEquals(2, one.size)
    }

    @Test
    fun refusalsAndEmptyAnswersAreSaidPlainly() {
        assertTrue(GitHub.lookupUpdate("android", "http://api.test") { GitHubAnswer(403, null) }.reason.contains("refused"))
        assertTrue(GitHub.lookupUpdate("android", "http://api.test") { GitHubAnswer(200, "[]") }.reason.contains("No testing build"))
        assertTrue(GitHub.lookupUpdate("desktop", "http://api.test") { GitHubAnswer(200, "not json") }.reason.contains("could not be read"))
    }

    @Test
    fun currentAppsAreNotOffered() {
        val have = mapOf("nullbrowser-android" to "0.20.0", "nulldownloader-android" to "0.16.0", "nullreader-android" to "0.11.0")
        val r = GitHub.lookupUpdate("android", "http://api.test", { have[it] }, fetch(mutableListOf()))
        assertEquals(DownloadQueue.PAGE, r.state)
        assertEquals(listOf("NullDownloaderMobile-0.17.0.apk", "NullReaderReflow-0.2.0.apk"), r.page!!.files.map { it.name })
        assertTrue(r.page!!.files[0].note.contains("installed 0.16.0"))
        assertTrue(r.page!!.files[1].note.contains("not installed"))
        assertTrue(r.reason.contains("2 up to date"))
    }

    @Test
    fun saysPlainlyWhenEverythingIsCurrent() {
        val have = mapOf("nullbrowser-android" to "0.20.1", "nulldownloader-android" to "0.17.0", "nullreader-android" to "0.10.0", "nullreader-reflow-android" to "0.2.0")
        val r = GitHub.lookupUpdate("android", "http://api.test", { have[it] }, fetch(mutableListOf()))
        assertEquals(DownloadQueue.FAILED, r.state)
        assertTrue(r.reason.startsWith("Everything installed is up to date"))
    }

    @Test
    fun versionsCompareByNumber() {
        assertTrue(GitHub.isNewer("0.10.0", "0.9.9"))
        assertTrue(GitHub.isNewer("0.20.1", "0.20.0"))
        assertTrue(!GitHub.isNewer("0.20.0", "0.20.0"))
        assertTrue(!GitHub.isNewer("0.20.0", "0.20.0.3"))
        assertTrue(!GitHub.isNewer("0.9.0", "0.10.0"))
        assertTrue(GitHub.isNewer("0.20.0", "weird"))
    }
}
