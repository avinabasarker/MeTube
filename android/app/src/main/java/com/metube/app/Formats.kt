/*
 * MeTube for Android
 * Copyright (C) 2025-2026 avinabasarker
 *
 * This program is free software: you can redistribute it and/or modify it under
 * the terms of the GNU General Public License as published by the Free Software
 * Foundation, either version 3 of the License, or (at your option) any later
 * version.
 *
 * This program is distributed in the hope that it will be useful, but WITHOUT ANY
 * WARRANTY; without even the implied warranty of MERCHANTABILITY or FITNESS FOR A
 * PARTICULAR PURPOSE. See the GNU General Public License for more details.
 *
 * You should have received a copy of the GNU General Public License along with
 * this program. If not, see <https://www.gnu.org/licenses/>.
 */

package com.metube.app

/**
 * The same format and quality rules as the desktop app
 * (`metube/models.py` and `metube/downloader.py`).
 */
object Formats {
    val ALL = listOf("MP3", "M4A", "MP4")
    val QUALITIES = listOf(
        "Best Available", "360p", "480p", "720p", "1080p", "1440p", "2160p",
    )
    val QUALITY_HEIGHT = mapOf(
        "360p" to 360,
        "480p" to 480,
        "720p" to 720,
        "1080p" to 1080,
        "1440p" to 1440,
        "2160p" to 2160,
    )

    /** Preset chips: label, format, quality. */
    val PRESETS = listOf(
        Triple("MP3 Music", "MP3", "Best Available"),
        Triple("1080p MP4", "MP4", "1080p"),
        Triple("Best MP4", "MP4", "Best Available"),
    )

    fun expectedExt(fmt: String): String = when (fmt) {
        "MP3" -> ".mp3"
        "M4A" -> ".m4a"
        else -> ".mp4"
    }

    fun mimeType(fmt: String): String = when (fmt) {
        "MP3" -> "audio/mpeg"
        "M4A" -> "audio/mp4"
        else -> "video/mp4"
    }
}
