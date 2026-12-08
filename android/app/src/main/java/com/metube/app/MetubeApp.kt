package com.metube.app

import android.app.Application
import android.util.Log
import com.yausername.ffmpeg.FFmpeg
import com.yausername.youtubedl_android.YoutubeDL

/**
 * Starts the bundled engine once and keeps the shared objects in one place.
 * yt-dlp and FFmpeg unpack their native payloads on first run, so this runs
 * off the main thread.
 */
class MetubeApp : Application() {

    val settings: Settings by lazy { Settings(this).also { it.load() } }

    @Volatile
    var engineReady: Boolean = false
        private set

    @Volatile
    var engineError: String? = null
        private set

    override fun onCreate() {
        super.onCreate()
        instance = this
        Queue.attach(this)
        Thread {
            try {
                YoutubeDL.getInstance().init(this)
                FFmpeg.getInstance().init(this)
                engineReady = true
                Log.i(TAG, "engine ready")
            } catch (e: Exception) {
                engineError = e.message ?: e.javaClass.simpleName
                Log.e(TAG, "engine init failed", e)
            }
        }.start()
    }

    companion object {
        private const val TAG = "MetubeApp"

        @Volatile
        var instance: MetubeApp? = null
            private set
    }
}
