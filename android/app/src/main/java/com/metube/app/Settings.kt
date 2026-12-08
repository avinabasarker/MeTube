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

    fun load() {
        if (!file.exists()) return
        try {
            val json = JSONObject(file.readText())
            json.keys().forEach { key ->
                when (val value = json.get(key)) {
                    is Int -> values[key] = value
                    is String -> values[key] = value
                    is Boolean -> values[key] = value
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
