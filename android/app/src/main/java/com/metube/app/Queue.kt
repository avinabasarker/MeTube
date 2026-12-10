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
import java.util.UUID

/**
 * The queue. Lives in memory and is written to `queue.json` so it survives the
 * process being killed in the background.
 */
object Queue {

    private val _items = MutableStateFlow<List<QueueItem>>(emptyList())
    val items: StateFlow<List<QueueItem>> = _items

    private var file: File? = null
    private var lastSaved: String? = null

    fun attach(context: Context) {
        synchronized(this) {
            if (file != null) return
            file = File(context.filesDir, "queue.json")
            load()
        }
    }

    fun all(): List<QueueItem> = _items.value

    fun get(id: String): QueueItem? = _items.value.firstOrNull { it.id == id }

    fun add(url: String, fmt: String, quality: String): QueueItem {
        val item = QueueItem(
            id = UUID.randomUUID().toString(),
            url = url,
            fmt = fmt,
            quality = quality,
        )
        synchronized(this) { _items.value = _items.value + item }
        persist()
        return item
    }

    fun update(id: String, patch: (QueueItem) -> QueueItem) {
        synchronized(this) {
            _items.value = _items.value.map { if (it.id == id) patch(it) else it }
        }
        persist()
    }

    fun remove(id: String) {
        synchronized(this) { _items.value = _items.value.filterNot { it.id == id } }
        persist()
    }

    /** First queued item that no worker holds yet. */
    fun nextQueued(held: Set<String>): QueueItem? =
        _items.value.firstOrNull { it.status == QueueItem.QUEUED && it.id !in held }

    fun queuePaused() {
        _items.value.filter { it.status == QueueItem.PAUSED }.forEach { item ->
            update(item.id) { it.copy(status = QueueItem.QUEUED) }
        }
    }

    fun pauseAll() {
        _items.value
            .filter { it.status == QueueItem.QUEUED || it.status == QueueItem.STARTING }
            .forEach { item -> update(item.id) { it.copy(status = QueueItem.PAUSED) } }
    }

    // --- persistence -----------------------------------------------------

    private fun persist() {
        val target = file ?: return
        synchronized(this) {
            val text = queueJson(_items.value)
            // Progress ticks build the same text as the last save, so they stop
            // here and never touch the disk.
            if (text == lastSaved) return
            try {
                target.writeText(text)
                lastSaved = text
            } catch (_: Exception) {
                // A full disk must not stop a download.
            }
        }
    }

    private fun load() {
        val target = file ?: return
        if (!target.exists()) return
        try {
            val array = JSONArray(target.readText())
            val items = mutableListOf<QueueItem>()
            for (index in 0 until array.length()) {
                val entry = array.getJSONObject(index)
                val status = entry.optString("status", QueueItem.QUEUED)
                items += QueueItem(
                    id = entry.getString("id"),
                    url = entry.getString("url"),
                    fmt = entry.optString("fmt", "MP3"),
                    quality = entry.optString("quality", "Best Available"),
                    title = entry.optString("title", ""),
                    // Nothing is running after a restart.
                    status = when (status) {
                        QueueItem.STARTING -> QueueItem.QUEUED
                        else -> status
                    },
                    message = entry.optString("message", ""),
                )
            }
            _items.value = items
        } catch (_: Exception) {
            _items.value = emptyList()
        }
    }
}

/** The part of a queue item that must survive a restart. */
internal fun queueJson(items: List<QueueItem>): String {
    val array = JSONArray()
    items.forEach { item ->
        array.put(
            JSONObject().apply {
                put("id", item.id)
                put("url", item.url)
                put("fmt", item.fmt)
                put("quality", item.quality)
                put("title", item.title)
                put("status", item.status)
                put("message", item.message)
            },
        )
    }
    return array.toString()
}
