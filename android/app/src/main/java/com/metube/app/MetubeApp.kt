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
