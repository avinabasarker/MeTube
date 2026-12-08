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
        val request = buildRequest(url, fmt, quality, outDir, subtitles, subtitleLangs)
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

    private fun buildRequest(
        url: String,
        fmt: String,
        quality: String,
        outDir: File,
        subtitles: Boolean,
        subtitleLangs: String,
    ): YoutubeDLRequest {
        val request = YoutubeDLRequest(url)
        request.addOption("--quiet")
        request.addOption("--no-warnings")
        request.addOption("--progress")
        request.addOption("--newline")
        request.addOption("--windows-filenames")
        request.addOption("--trim-filenames", "100")
        request.addOption("--no-mtime")
        request.addOption("--no-playlist")
        request.addOption("-o", File(outDir, "%(title)s.%(ext)s").absolutePath)
        // yt-dlp prints the final path, so we do not have to guess the file.
        request.addOption("--print", "after_move:%(filepath)s")

        when (fmt) {
            "MP4" -> {
                val height = Formats.QUALITY_HEIGHT[quality]
                val selector = if (height != null) {
                    "bestvideo*[height<=$height]+bestaudio/best[height<=$height]/best"
                } else {
                    "bestvideo*+bestaudio/best"
                }
                request.addOption("-f", selector)
                request.addOption("-S", "res,codec:h264:m4a")
                request.addOption("--merge-output-format", "mp4")
                if (subtitles) {
                    request.addOption("--embed-subs")
                    request.addOption("--sub-langs", subtitleLangs)
                }
            }
            "MP3" -> {
                request.addOption("-x")
                request.addOption("--audio-format", "mp3")
                request.addOption("--audio-quality", "320K")
                request.addOption("--embed-thumbnail")
                request.addOption("--embed-metadata")
                request.addOption("--convert-thumbnails", "jpg")
            }
            else -> {
                request.addOption("-x")
                request.addOption("--audio-format", "m4a")
                request.addOption("--embed-thumbnail")
                request.addOption("--embed-metadata")
                request.addOption("--convert-thumbnails", "jpg")
            }
        }
        return request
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
