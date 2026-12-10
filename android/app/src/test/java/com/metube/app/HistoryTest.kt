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

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class HistoryTest {

    private fun item(id: String, title: String = "Song") = QueueItem(
        id = id,
        url = "https://youtu.be/$id",
        fmt = "MP3",
        quality = "Best Available",
        title = title,
    )

    @Before
    fun emptyTheHistory() = History.clear()

    @After
    fun tidyUp() = History.clear()

    @Test
    fun aFinishedDownloadKeepsItsFileName() {
        History.append(
            item("a").copy(status = QueueItem.COMPLETED),
            fileName = "Song.mp3",
            failureReason = "",
        )

        val row = History.rows.value.single()
        assertEquals("Song.mp3", row.fileName)
        assertEquals(QueueItem.COMPLETED, row.status)
        assertEquals("MP3", row.fmt)
        assertEquals("Song", row.title)
        assertTrue(row.timestamp.isNotBlank())
    }

    @Test
    fun newerRowsComeLast() {
        History.append(item("a"), "first.mp3", "")
        History.append(item("b"), "second.mp3", "")

        assertEquals(listOf("first.mp3", "second.mp3"), History.rows.value.map { it.fileName })
    }

    @Test
    fun aFailureKeepsTheReasonAndNoFileName() {
        History.append(
            item("c").copy(status = QueueItem.failed("Private video")),
            fileName = "",
            failureReason = "Private video",
        )

        val row = History.rows.value.single()
        assertEquals("", row.fileName)
        assertEquals("Private video", row.failureReason)
        assertTrue(QueueItem.isFailed(row.status))
    }

    @Test
    fun historyStopsAtOneHundredRows() {
        val extra = 5
        repeat(HistoryRow.LIMIT + extra) { index ->
            History.append(item("$index"), "$index.mp3", "")
        }

        // The oldest rows fall off the front of the list.
        assertEquals(HistoryRow.LIMIT, History.rows.value.size)
        assertEquals("$extra.mp3", History.rows.value.first().fileName)
        assertEquals("${HistoryRow.LIMIT + extra - 1}.mp3", History.rows.value.last().fileName)
    }

    @Test
    fun clearEmptiesTheHistory() {
        History.append(item("a"), "a.mp3", "")
        History.clear()
        assertTrue(History.rows.value.isEmpty())
    }
}
