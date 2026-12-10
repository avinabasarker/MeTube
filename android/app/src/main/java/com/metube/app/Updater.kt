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
import android.util.Log
import com.yausername.youtubedl_android.YoutubeDL
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.withContext
import java.io.File
import java.net.HttpURLConnection
import java.net.URL
import java.text.SimpleDateFormat
import java.util.Date
import java.util.Locale

/**
 * Keeps yt-dlp current. YouTube changes often and an old yt-dlp is the usual
 * reason a download that worked last month stops working.
 *
 * FFmpeg cannot be updated this way: the bundled library has no update call for
 * it, so FFmpeg changes only with a new APK.
 */
object Updater {

    /** Look for a new yt-dlp once a week, unless the user presses the button. */
    const val CHECK_INTERVAL_MS = 7L * 24 * 60 * 60 * 1000

    private const val TAG = "Updater"

    /**
     * The newest yt-dlp, straight from the release page. The library asks the
     * GitHub API first, and some mobile networks answer that call with nothing
     * useful, so this link is the way round it.
     */
    private const val RELEASE_URL =
        "https://github.com/yt-dlp/yt-dlp/releases/latest/download/yt-dlp"

    private val _status = MutableStateFlow("")
    val status: StateFlow<String> = _status

    private val _busy = MutableStateFlow(false)
    val busy: StateFlow<Boolean> = _busy

    /**
     * Downloads the newest stable yt-dlp. True when the file to run is current,
     * so the caller can wait a week before the next check. Safe from any thread.
     */
    suspend fun update(context: Context): Boolean = withContext(Dispatchers.IO) {
        if (_busy.value) return@withContext false
        _busy.value = true
        _status.value = "Updating yt-dlp…"
        try {
            val change = YoutubeDL.getInstance()
                .updateYoutubeDL(context.applicationContext, YoutubeDL.UpdateChannel.STABLE)
            _status.value = if (change == YoutubeDL.UpdateStatus.ALREADY_UP_TO_DATE) {
                "yt-dlp is up to date"
            } else {
                "yt-dlp updated"
            }
            true
        } catch (e: Exception) {
            Log.e(TAG, "yt-dlp update failed", e)
            try {
                _status.value = installFromRelease(context.applicationContext)
                true
            } catch (second: Exception) {
                Log.e(TAG, "direct yt-dlp download failed", second)
                val first = e.message?.takeIf { it.isNotBlank() } ?: e.javaClass.simpleName
                val direct = second.message?.takeIf { it.isNotBlank() }
                    ?: second.javaClass.simpleName
                _status.value = "Update failed: $first. Direct download: $direct"
                false
            }
        } finally {
            _busy.value = false
        }
    }

    /**
     * Puts the newest yt-dlp in the folder the engine runs from and returns a
     * short note for the screen.
     */
    private fun installFromRelease(context: Context): String {
        val dir = File(context.noBackupFilesDir, "youtubedl-android/yt-dlp")
        val temp = File.createTempFile("yt-dlp", null, context.cacheDir)
        try {
            val connection = URL(RELEASE_URL).openConnection() as? HttpURLConnection
                ?: error("no HTTP connection")
            try {
                connection.instanceFollowRedirects = true
                connection.connectTimeout = 20_000
                connection.readTimeout = 60_000
                connection.setRequestProperty("User-Agent", "MeTube-Android")
                val code = connection.responseCode
                if (code != HttpURLConnection.HTTP_OK) error("GitHub answered HTTP $code")
                connection.inputStream.use { input ->
                    temp.outputStream().use { output -> input.copyTo(output) }
                }
            } finally {
                connection.disconnect()
            }
            // A real yt-dlp is a few megabytes; a small file is an error page.
            if (temp.length() < 1_000_000L) error("the downloaded file is too small")
            dir.mkdirs()
            val binary = File(dir, "yt-dlp")
            binary.delete()
            temp.copyTo(binary, overwrite = true)
            binary.setExecutable(true)
            val megabytes = temp.length() / (1024 * 1024)
            MetubeApp.instance?.settings?.ytdlpNote = "updated " + stamp(System.currentTimeMillis())
            return "yt-dlp updated from GitHub (${megabytes} MB)"
        } finally {
            temp.delete()
        }
    }

    /**
     * The yt-dlp line for the screen: the version the library installed when it
     * could do the update, else when this app replaced the file, else the size
     * and date of the file that runs. The last one is a fact about the file, so
     * it stays true for a file this app replaced before it kept a note.
     */
    fun version(context: Context): String {
        val fromLibrary = try {
            YoutubeDL.getInstance().version(context.applicationContext)?.trim().orEmpty()
        } catch (_: Exception) {
            ""
        }
        if (fromLibrary.isNotBlank()) return fromLibrary
        val note = MetubeApp.instance?.settings?.ytdlpNote.orEmpty()
        if (note.isNotBlank()) return note
        val binary = File(File(context.noBackupFilesDir, "youtubedl-android/yt-dlp"), "yt-dlp")
        if (binary.isFile) {
            val megabytes = binary.length().toDouble() / (1024.0 * 1024.0)
            return String.format(Locale.US, "%.1f MB, file dated %s", megabytes, stamp(binary.lastModified()))
        }
        return "bundled with the app"
    }

    private fun stamp(millis: Long): String =
        SimpleDateFormat("yyyy-MM-dd HH:mm", Locale.US).format(Date(millis))
}

/** True when the last check is missing or older than a week. */
internal fun engineUpdateDue(lastCheckMillis: Long, nowMillis: Long): Boolean =
    lastCheckMillis <= 0L || nowMillis - lastCheckMillis > Updater.CHECK_INTERVAL_MS
