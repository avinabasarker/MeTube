package com.metube.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test
import java.io.File

class EngineArgumentsTest {

    private val dir = File("/tmp/metube-test")

    private fun args(
        fmt: String,
        quality: String = "Best Available",
        subtitles: Boolean = false,
        langs: String = "en",
    ) = Engine.arguments(fmt, quality, dir, subtitles, langs)

    private fun List<Pair<String, String?>>.value(flag: String): String? =
        firstOrNull { it.first == flag }?.second

    private fun List<Pair<String, String?>>.has(flag: String): Boolean =
        any { it.first == flag }

    @Test
    fun commonOptionsAreAlwaysThere() {
        val a = args("MP3")
        assertTrue(a.has("--no-playlist"))
        assertTrue(a.has("--no-mtime"))
        assertTrue(a.has("--windows-filenames"))
        assertTrue(a.has("--progress"))
        assertTrue(a.has("--newline"))
        assertEquals("100", a.value("--trim-filenames"))
        assertEquals("after_move:%(filepath)s", a.value("--print"))
        assertTrue(a.value("-o")!!.endsWith("%(title)s.%(ext)s"))
        assertTrue(a.value("-o")!!.startsWith(dir.absolutePath))
    }

    @Test
    fun mp4WithAHeightCapUsesTheSameSelectorAsDesktop() {
        val a = args("MP4", "1080p")
        assertEquals(
            "bestvideo*[height<=1080]+bestaudio/best[height<=1080]/best",
            a.value("-f"),
        )
        assertEquals("res,codec:h264:m4a", a.value("-S"))
        assertEquals("mp4", a.value("--merge-output-format"))
        assertFalse(a.has("-x"))
    }

    @Test
    fun mp4WithBestAvailableHasNoHeightCap() {
        assertEquals("bestvideo*+bestaudio/best", args("MP4").value("-f"))
    }

    @Test
    fun mp3IsExtractedAt320K() {
        val a = args("MP3")
        assertTrue(a.has("-x"))
        assertEquals("mp3", a.value("--audio-format"))
        assertEquals("320K", a.value("--audio-quality"))
        assertTrue(a.has("--embed-thumbnail"))
        assertTrue(a.has("--embed-metadata"))
        assertEquals("jpg", a.value("--convert-thumbnails"))
        assertFalse(a.has("-f"))
    }

    @Test
    fun m4aIsExtractedWithoutAQualitySetting() {
        val a = args("M4A")
        assertTrue(a.has("-x"))
        assertEquals("m4a", a.value("--audio-format"))
        assertFalse(a.has("--audio-quality"))
    }

    @Test
    fun subtitlesOnlyForMp4AndOnlyWhenEnabled() {
        assertFalse(args("MP4").has("--embed-subs"))
        assertFalse(args("MP3", subtitles = true).has("--embed-subs"))

        val withSubs = args("MP4", subtitles = true, langs = "en,hi")
        assertTrue(withSubs.has("--embed-subs"))
        assertEquals("en,hi", withSubs.value("--sub-langs"))
    }

    @Test
    fun everyFlagHasAValueOrIsANull() {
        // Guards against a half-filled pair reaching addOption.
        args("MP4").forEach { (flag, value) ->
            assertTrue("blank flag", flag.isNotBlank())
            if (value != null) assertTrue("blank value for $flag", value.isNotBlank())
        }
    }
}
