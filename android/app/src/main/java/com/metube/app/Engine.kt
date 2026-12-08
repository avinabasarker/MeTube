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

import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import java.io.File

/**
 * Runs yt-dlp for one item. The options mirror `metube/downloader.py`, so a
 * file downloaded on the phone matches the one downloaded on the desktop.
 */
object Engine {

    private val MEDIA_EXTENSIONS = setOf("mp3", "m4a", "mp4")

    /**
     * Download one link into [outDir]. Returns the finished file, or the
     * failure as an exception with a message fit for a card.
     */
    fun download(
        url: String,
        fmt: String,
        quality: String,
        outDir: File,
        processId: String,
        subtitles: Boolean = false,
        subtitleLangs: String = "en",
        onProgress: (Float, Long, String) -> Unit,
    ): Result<File> {
        val request = YoutubeDLRequest(url)
        arguments(fmt, quality, outDir, subtitles, subtitleLangs).forEach { (flag, value) ->
            if (value == null) request.addOption(flag) else request.addOption(flag, value)
        }

        val response = try {
            YoutubeDL.getInstance().execute(
                request = request,
                processId = processId,
                callback = { percent: Float, eta: Long, line: String ->
                    onProgress(percent, eta, line)
                },
            )
        } catch (e: Exception) {
            return Result.failure(Exception(e.message ?: e.javaClass.simpleName))
        }
        val file = resolveOutput(response.out, outDir)
            ?: return Result.failure(Exception("yt-dlp finished but wrote no file"))
        return Result.success(file)
    }

    fun cancel(processId: String) {
        try {
            YoutubeDL.getInstance().destroyProcessById(processId)
        } catch (_: Exception) {
            // Nothing was running for that id.
        }
    }

    /**
     * The yt-dlp option list as (flag, value) pairs. A null value is a flag
     * with no value. Kept pure so a unit test can check every branch.
     */
    internal fun arguments(
        fmt: String,
        quality: String,
        outDir: File,
        subtitles: Boolean = false,
        subtitleLangs: String = "en",
    ): List<Pair<String, String?>> {
        val args = mutableListOf(
            "--quiet" to null,
            "--no-warnings" to null,
            "--progress" to null,
            "--newline" to null,
            "--windows-filenames" to null,
            "--trim-filenames" to "100",
            "--no-mtime" to null,
            "--no-playlist" to null,
            "-o" to File(outDir, "%(title)s.%(ext)s").absolutePath,
            // yt-dlp prints the final path, so we do not have to guess the file.
            "--print" to "after_move:%(filepath)s",
        )

        when (fmt) {
            "MP4" -> {
                val height = Formats.QUALITY_HEIGHT[quality]
                val selector = if (height != null) {
                    "bestvideo*[height<=$height]+bestaudio/best[height<=$height]/best"
                } else {
                    "bestvideo*+bestaudio/best"
                }
                args += "-f" to selector
                args += "-S" to "res,codec:h264:m4a"
                args += "--merge-output-format" to "mp4"
                if (subtitles) {
                    args += "--embed-subs" to null
                    args += "--sub-langs" to subtitleLangs
                }
            }
            "MP3" -> {
                args += "-x" to null
                args += "--audio-format" to "mp3"
                args += "--audio-quality" to "320K"
                args += "--embed-thumbnail" to null
                args += "--embed-metadata" to null
                args += "--convert-thumbnails" to "jpg"
            }
            else -> {
                args += "-x" to null
                args += "--audio-format" to "m4a"
                args += "--embed-thumbnail" to null
                args += "--embed-metadata" to null
                args += "--convert-thumbnails" to "jpg"
            }
        }
        return args
    }

    /**
     * The path yt-dlp printed, or the newest media file in [dir] when the
     * print line is missing. Fragments and leftover images are ignored.
     */
    private fun resolveOutput(out: String, dir: File): File? {
        val printed = out.lineSequence().map { it.trim() }.lastOrNull { it.isNotEmpty() }
        if (printed != null) {
            val candidate = File(printed)
            if (candidate.isFile && candidate.length() > 0) return candidate
        }
        return dir.listFiles()
            ?.filter { it.isFile && it.length() > 0 && it.extension.lowercase() in MEDIA_EXTENSIONS }
            ?.maxByOrNull { it.lastModified() }
    }
}
