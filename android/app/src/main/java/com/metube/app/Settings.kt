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
