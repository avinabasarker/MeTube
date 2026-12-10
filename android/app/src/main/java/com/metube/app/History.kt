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
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import org.json.JSONArray
import org.json.JSONObject
import java.io.File
import java.time.LocalDateTime
import java.time.format.DateTimeFormatter
import java.util.UUID

/** One finished download. The fields match the desktop app's history rows. */
data class HistoryRow(
    val id: String,
    val timestamp: String,
    val title: String,
    val url: String,
    val fmt: String,
    val quality: String,
    val status: String,
    val fileName: String,
    val failureReason: String,
) {
    companion object {
        /** Same cap as the desktop app. */
        const val LIMIT = 100
    }
}

/**
 * Download history. Oldest row first, like the desktop app; the screen shows it
 * newest first. Kept in `history.json` so it survives the process being killed.
 */
object History {

    private val _rows = MutableStateFlow<List<HistoryRow>>(emptyList())
    val rows: StateFlow<List<HistoryRow>> = _rows

    private var file: File? = null
    private val stamp = DateTimeFormatter.ofPattern("yyyy-MM-dd HH:mm")

    fun attach(context: Context) {
        synchronized(this) {
            if (file != null) return
            file = File(context.filesDir, "history.json")
            load()
        }
    }

    fun append(item: QueueItem, fileName: String, failureReason: String) {
        val row = HistoryRow(
            id = UUID.randomUUID().toString(),
            timestamp = LocalDateTime.now().format(stamp),
            title = item.title,
            url = item.url,
            fmt = item.fmt,
            quality = item.quality,
            status = item.status,
            fileName = fileName,
            failureReason = failureReason,
        )
        synchronized(this) { _rows.value = (_rows.value + row).takeLast(HistoryRow.LIMIT) }
        persist()
    }

    fun clear() {
        synchronized(this) { _rows.value = emptyList() }
        persist()
    }

    private fun persist() {
        val target = file ?: return
        val array = JSONArray()
        _rows.value.forEach { row ->
            array.put(
                JSONObject().apply {
                    put("id", row.id)
                    put("timestamp", row.timestamp)
                    put("title", row.title)
                    put("url", row.url)
                    put("fmt", row.fmt)
                    put("quality", row.quality)
                    put("status", row.status)
                    put("file_name", row.fileName)
                    put("failure_reason", row.failureReason)
                },
            )
        }
        try {
            target.writeText(array.toString())
        } catch (_: Exception) {
            // A full disk must not stop a download.
        }
    }

    private fun load() {
        val target = file ?: return
        if (!target.exists()) return
        try {
            val array = JSONArray(target.readText())
            val rows = mutableListOf<HistoryRow>()
            for (index in 0 until array.length()) {
                val entry = array.getJSONObject(index)
                rows += HistoryRow(
                    id = entry.optString("id", UUID.randomUUID().toString()),
                    timestamp = entry.optString("timestamp", ""),
                    title = entry.optString("title", ""),
                    url = entry.optString("url", ""),
                    fmt = entry.optString("fmt", ""),
                    quality = entry.optString("quality", ""),
                    status = entry.optString("status", ""),
                    fileName = entry.optString("file_name", ""),
                    failureReason = entry.optString("failure_reason", ""),
                )
            }
            _rows.value = rows.takeLast(HistoryRow.LIMIT)
        } catch (_: Exception) {
            _rows.value = emptyList()
        }
    }
}
