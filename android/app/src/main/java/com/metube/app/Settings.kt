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

import android.content.Context
import org.json.JSONObject
import java.io.File

/** Small settings store. Starts with the same defaults as the desktop app. */
class Settings(private val context: Context) {

    private val file = File(context.filesDir, "settings.json")
    private val values = mutableMapOf<String, Any>()

    var parallelDownloads: Int
        get() = (values["parallel_downloads"] as? Int ?: 1).coerceIn(1, 4)
        set(value) {
            values["parallel_downloads"] = value.coerceIn(1, 4)
            save()
        }

    /** The format and quality the user picked last, used for shared links. */
    var lastFormat: String
        get() = (values["last_format"] as? String)?.takeIf { it in Formats.ALL } ?: "MP3"
        set(value) {
            values["last_format"] = value
            save()
        }

    var lastQuality: String
        get() = (values["last_quality"] as? String)?.takeIf { it in Formats.QUALITIES }
            ?: "Best Available"
        set(value) {
            values["last_quality"] = value
            save()
        }

    /** "updated 2026-12-09 16:07" after a direct yt-dlp download. */
    var ytdlpNote: String
        get() = values["ytdlp_note"] as? String ?: ""
        set(value) {
            values["ytdlp_note"] = value
            save()
        }

    /** When the app last finished a yt-dlp update check. */
    var engineCheckedAt: Long
        get() = (values["engine_checked_at"] as? Number)?.toLong() ?: 0L
        set(value) {
            values["engine_checked_at"] = value
            save()
        }

    fun load() {
        if (!file.exists()) return
        try {
            val json = JSONObject(file.readText())
            json.keys().forEach { key ->
                when (val value = json.get(key)) {
                    is Int -> values[key] = value
                    is String -> values[key] = value
                    is Boolean -> values[key] = value
                    is Number -> values[key] = value.toLong()
                }
            }
        } catch (_: Exception) {
            // A broken file must not stop the app from starting.
        }
    }

    private fun save() {
        try {
            file.writeText(JSONObject(values as Map<*, *>).toString())
        } catch (_: Exception) {
            // Ignore: settings are not worth crashing over.
        }
    }
}
