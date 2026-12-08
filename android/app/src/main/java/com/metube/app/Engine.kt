package com.metube.app

import com.yausername.youtubedl_android.YoutubeDL
import com.yausername.youtubedl_android.YoutubeDLRequest
import java.io.File

/**
 * Builds the yt-dlp argument list for one item. The option order and values
 * mirror `metube/downloader.py` so a file downloaded on the phone matches the
 * one downloaded on the desktop.
 */
object Engine {

    data class Result(val file: File?, val message: String)

    fun buildRequest(
        url: String,
        fmt: String,
        quality: String,
        outDir: File,
        subtitles: Boolean = false,
        subtitleLangs: String = "en",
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

    fun execute(
        request: YoutubeDLRequest,
        processId: String,
        onProgress: (Float, Long, String) -> Unit,
    ): YoutubeDLResponseWrapper {
        return try {
            val response = YoutubeDL.getInstance().execute(
                request = request,
                processId = processId,
                callback = { progress: Float, eta: Long, line: String ->
                    onProgress(progress, eta, line)
                },
            )
            YoutubeDLResponseWrapper(true, response.out, "")
        } catch (e: Exception) {
            YoutubeDLResponseWrapper(false, "", e.message ?: e.javaClass.simpleName)
        }
    }

    fun cancel(processId: String) {
        try {
            YoutubeDL.getInstance().destroyProcessById(processId)
        } catch (_: Exception) {
            // Nothing was running for that id.
        }
    }

    /** Newest non-empty file in [dir], or null. */
    fun newestFile(dir: File): File? =
        dir.listFiles()
            ?.filter { it.isFile && it.length() > 0 }
            ?.maxByOrNull { it.lastModified() }

    data class YoutubeDLResponseWrapper(
        val ok: Boolean,
        val out: String,
        val error: String,
    )
}
