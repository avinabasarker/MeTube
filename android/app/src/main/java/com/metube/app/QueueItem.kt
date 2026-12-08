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

/** One queued download. Status strings match the desktop app. */
data class QueueItem(
    val id: String,
    val url: String,
    val fmt: String,
    val quality: String,
    val title: String = "",
    val status: String = QUEUED,
    val progress: Float = 0f,
    val speed: String = "",
    val eta: String = "",
    val message: String = "",
) {
    val isRunning: Boolean get() = status == STARTING

    companion object {
        const val QUEUED = "Queued"
        const val STARTING = "Starting…"
        const val PAUSED = "Paused"
        const val COMPLETED = "Completed ✓"
        const val CANCELLED = "Cancelled"
        const val FAILED_PREFIX = "Failed: "

        fun failed(reason: String) = FAILED_PREFIX + reason

        fun isTerminal(status: String): Boolean =
            status == COMPLETED || status == CANCELLED || status.startsWith(FAILED_PREFIX)

        fun isFailed(status: String): Boolean = status.startsWith(FAILED_PREFIX)

        /** "1:05" for 65 seconds; empty when unknown. */
        fun formatEta(seconds: Long): String {
            if (seconds <= 0) return ""
            val minutes = seconds / 60
            val rest = seconds % 60
            return if (minutes > 0) "%d:%02d".format(minutes, rest) else "${rest}s"
        }
    }
}
