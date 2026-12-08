package com.metube.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class FormatsTest {

    @Test
    fun mimeTypesMatchTheFormat() {
        assertEquals("audio/mpeg", Formats.mimeType("MP3"))
        assertEquals("audio/mp4", Formats.mimeType("M4A"))
        assertEquals("video/mp4", Formats.mimeType("MP4"))
    }

    @Test
    fun heightsMatchTheDesktopApp() {
        assertEquals(360, Formats.QUALITY_HEIGHT.getValue("360p"))
        assertEquals(480, Formats.QUALITY_HEIGHT.getValue("480p"))
        assertEquals(720, Formats.QUALITY_HEIGHT.getValue("720p"))
        assertEquals(1080, Formats.QUALITY_HEIGHT.getValue("1080p"))
        assertEquals(1440, Formats.QUALITY_HEIGHT.getValue("1440p"))
        assertEquals(2160, Formats.QUALITY_HEIGHT.getValue("2160p"))
        assertEquals(6, Formats.QUALITY_HEIGHT.size)
        assertFalse(Formats.QUALITY_HEIGHT.containsKey("Best Available"))
    }

    @Test
    fun presetsAreTheSameThreeAsDesktop() {
        assertEquals(3, Formats.PRESETS.size)
        assertEquals("MP3 Music", Formats.PRESETS[0].first)
        assertEquals("MP3", Formats.PRESETS[0].second)
        assertEquals("Best Available", Formats.PRESETS[0].third)
        assertEquals("1080p MP4", Formats.PRESETS[1].first)
        assertEquals("1080p", Formats.PRESETS[1].third)
        assertEquals("Best MP4", Formats.PRESETS[2].first)
    }

    @Test
    fun qualityListStartsWithBestAvailable() {
        assertEquals("Best Available", Formats.QUALITIES.first())
        assertEquals(7, Formats.QUALITIES.size)
        assertTrue(Formats.ALL.containsAll(listOf("MP3", "M4A", "MP4")))
    }
}
