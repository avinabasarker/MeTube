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

import org.json.JSONArray
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotEquals
import org.junit.Test

class QueueJsonTest {

    private val item = QueueItem(
        id = "a",
        url = "https://youtu.be/a",
        fmt = "MP3",
        quality = "Best Available",
        title = "Song",
        status = QueueItem.STARTING,
    )

    @Test
    fun progressTicksDoNotChangeTheSavedText() {
        val first = queueJson(listOf(item.copy(progress = 1f, speed = "1.2MiB/s", eta = "1:20")))
        val later = queueJson(listOf(item.copy(progress = 67f, speed = "3.4MiB/s", eta = "0:04")))

        assertEquals(first, later)
    }

    @Test
    fun aRealStateChangeDoesChangeTheSavedText() {
        assertNotEquals(queueJson(listOf(item)), queueJson(listOf(item.copy(status = QueueItem.PAUSED))))
        assertNotEquals(queueJson(listOf(item)), queueJson(listOf(item.copy(title = "Other"))))
        assertNotEquals(queueJson(listOf(item)), queueJson(listOf(item.copy(message = "Song.mp3"))))
    }

    @Test
    fun theSavedTextKeepsWhatARestartNeeds() {
        val text = queueJson(
            listOf(item.copy(status = QueueItem.QUEUED, message = "Song.mp3")),
        )
        val entry = JSONArray(text).getJSONObject(0)

        assertEquals("a", entry.getString("id"))
        assertEquals("https://youtu.be/a", entry.getString("url"))
        assertEquals("MP3", entry.getString("fmt"))
        assertEquals("Best Available", entry.getString("quality"))
        assertEquals("Song", entry.getString("title"))
        assertEquals(QueueItem.QUEUED, entry.getString("status"))
        assertEquals("Song.mp3", entry.getString("message"))
    }

    @Test
    fun removingAnItemChangesTheSavedText() {
        assertNotEquals(queueJson(listOf(item)), queueJson(emptyList()))
    }
}
