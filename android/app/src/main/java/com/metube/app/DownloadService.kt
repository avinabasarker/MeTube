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

import android.app.Notification
import android.app.NotificationChannel
import android.app.NotificationManager
import android.app.PendingIntent
import android.app.Service
import android.content.Context
import android.content.Intent
import android.content.pm.ServiceInfo
import android.os.Build
import android.os.IBinder
import android.os.PowerManager
import android.util.Log
import androidx.core.app.NotificationCompat
import androidx.core.content.ContextCompat
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.cancel
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import java.io.File
import java.util.Collections
import java.util.concurrent.ConcurrentHashMap

/**
 * Keeps downloads alive when the screen goes off. Android only lets a
 * background download continue if a foreground service with a visible
 * notification is running, so this service owns the queue workers.
 */
class DownloadService : Service() {

    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.IO)
    private val running = ConcurrentHashMap<String, String>() // item id -> run token
    // Run tokens that a pause, cancel or remove stopped. A worker whose token is
    // here ends quietly instead of turning into a failure.
    private val aborted = Collections.synchronizedSet(mutableSetOf<String>())
    private val scheduleLock = Any()
    private var runCounter = 0L
    private var wakeLock: PowerManager.WakeLock? = null
    private var lastNotificationProgress = -1

    override fun onBind(intent: Intent?): IBinder? = null

    override fun onCreate() {
        super.onCreate()
        MetubeApp.instance?.let {
            Queue.attach(it)
            History.attach(it)
        }
        createChannel()
        val manager = getSystemService(PowerManager::class.java)
        wakeLock = manager.newWakeLock(PowerManager.PARTIAL_WAKE_LOCK, "MeTube:download")
            .apply { setReferenceCounted(false) }
    }

    override fun onStartCommand(intent: Intent?, flags: Int, startId: Int): Int {
        ensureForeground()

        when (intent?.action) {
            ACTION_ADD -> {
                val url = intent.getStringExtra(EXTRA_URL).orEmpty()
                val fmt = intent.getStringExtra(EXTRA_FMT) ?: "MP3"
                val quality = intent.getStringExtra(EXTRA_QUALITY) ?: "Best Available"
                if (url.isNotBlank()) Queue.add(url, fmt, quality)
                schedule()
            }
            ACTION_START -> {
                Queue.queuePaused()
                schedule()
            }
            ACTION_RESCHEDULE -> schedule()
            ACTION_PAUSE_ALL -> {
                Queue.pauseAll()
                running.values.forEach { abortRun(it) }
            }
            ACTION_PAUSE_ONE -> intent.getStringExtra(EXTRA_ID)?.let { id -> pauseOne(id) }
            ACTION_RESUME_ONE -> intent.getStringExtra(EXTRA_ID)?.let { id ->
                Queue.update(id) { it.copy(status = QueueItem.QUEUED) }
                schedule()
            }
            ACTION_CANCEL_ONE -> intent.getStringExtra(EXTRA_ID)?.let { id ->
                Queue.update(id) { it.copy(status = QueueItem.CANCELLED, message = "") }
                running[id]?.let { abortRun(it) }
            }
            ACTION_RETRY_ONE -> intent.getStringExtra(EXTRA_ID)?.let { id ->
                Queue.update(id) {
                    it.copy(status = QueueItem.QUEUED, message = "", progress = 0f)
                }
                schedule()
            }
            ACTION_REMOVE_ONE -> intent.getStringExtra(EXTRA_ID)?.let { id ->
                running[id]?.let { abortRun(it) }
                Queue.remove(id)
            }
        }

        updateNotification()
        maybeSleep()
        return START_NOT_STICKY
    }

    override fun onDestroy() {
        scope.cancel()
        wakeLock?.takeIf { it.isHeld }?.release()
        super.onDestroy()
    }

    // --- workers ---------------------------------------------------------

    private fun schedule() {
        val limit = MetubeApp.instance?.settings?.parallelDownloads ?: 1
        scope.launch {
            // Two completions can call schedule() at the same time; the lock
            // keeps the number of workers at or below the limit.
            synchronized(scheduleLock) {
                while (true) {
                    val slots = limit - running.size
                    if (slots <= 0) break
                    val next = Queue.nextQueued(running.keys.toSet()) ?: break
                    // One token per run, so an old worker cannot answer for a
                    // newer run of the same item.
                    val token = "metube-${next.id}-${runCounter++}"
                    running[next.id] = token
                    launchItem(next.id, token)
                }
            }
            updateNotification()
            maybeSleep()
        }
    }

    private fun launchItem(id: String, token: String) {
        scope.launch {
            try {
                runItem(id, token)
            } catch (e: Exception) {
                Log.e(TAG, "worker failed", e)
                if (token !in aborted) {
                    Queue.update(id) { it.copy(status = QueueItem.failed(e.message ?: "unknown error")) }
                }
            } finally {
                aborted.remove(token)
                if (running[id] == token) running.remove(id)
                updateNotification()
                maybeSleep()
                schedule()
            }
        }
    }

    private suspend fun runItem(id: String, processId: String) {
        val item = Queue.get(id) ?: return
        // Paused or cancelled before this worker got going: nothing to run.
        if (stopped(id, processId)) return

        Queue.update(id) {
            it.copy(status = QueueItem.STARTING, progress = 0f, speed = "", eta = "", message = "")
        }
        updateNotification()

        awaitEngine()?.let { reason ->
            if (processId in aborted) return
            Queue.update(id) { it.copy(status = QueueItem.failed(reason)) }
            Queue.get(id)?.let { History.append(it, fileName = "", failureReason = reason) }
            return
        }

        // The engine wait can last seconds; a pause during it must still win.
        if (stopped(id, processId)) return

        val workDir = File(cacheDir, "dl/$id").apply {
            deleteRecursively()
            mkdirs()
        }

        val result = Engine.download(
            url = item.url,
            fmt = item.fmt,
            quality = item.quality,
            outDir = workDir,
            processId = processId,
            cookies = MetubeApp.instance?.cookies,
        ) { percent, eta, line ->
            val current = Queue.get(id) ?: return@download
            if (current.status == QueueItem.PAUSED || current.status == QueueItem.CANCELLED) {
                return@download
            }
            if (percent - current.progress < 1f && percent < 100f) return@download
            Queue.update(id) {
                it.copy(
                    progress = percent,
                    eta = QueueItem.formatEta(eta),
                    speed = parseSpeed(line),
                )
            }
            val rounded = percent.toInt()
            if (rounded != lastNotificationProgress) {
                lastNotificationProgress = rounded
                updateNotification()
            }
        }

        // Killed yt-dlp reports an exit code. A pause or cancel caused it, so the
        // half file goes away and the card keeps its Paused / Cancelled text.
        if (stopped(id, processId)) {
            workDir.deleteRecursively()
            return
        }

        val file = result.getOrNull()
        if (file == null) {
            workDir.deleteRecursively()
            val reason = result.exceptionOrNull()?.message ?: "yt-dlp failed"
            Queue.update(id) { it.copy(status = QueueItem.failed(cardFailure(reason)), speed = "") }
            Queue.get(id)?.let { History.append(it, fileName = "", failureReason = reason) }
            return
        }

        try {
            val name = Storage.publish(this, file, Formats.mimeType(item.fmt))
            Queue.update(id) {
                it.copy(
                    status = QueueItem.COMPLETED,
                    progress = 100f,
                    speed = "",
                    eta = "",
                    message = name,
                )
            }
            Queue.get(id)?.let { History.append(it, fileName = name, failureReason = "") }
        } catch (e: Exception) {
            Queue.update(id) {
                it.copy(status = QueueItem.failed("could not copy to Download/: ${e.message}"))
            }
            Queue.get(id)?.let {
                History.append(it, fileName = "", failureReason = e.message.orEmpty())
            }
        } finally {
            workDir.deleteRecursively()
        }
    }

    /**
     * The engine unpacks Python and FFmpeg on first run. No download may start
     * before that ends, so the worker waits here instead of the screen.
     */
    private suspend fun awaitEngine(): String? {
        val app = MetubeApp.instance ?: return "the app is not ready"
        // Long enough for a yt-dlp update that the app started on launch.
        repeat(360) {
            if (app.engineReady) return null
            app.engineError?.let { return "engine failed to start: $it" }
            delay(500)
        }
        return "the engine is still unpacking - press Retry in a minute"
    }

    private fun pauseOne(id: String) {
        Queue.update(id) { it.copy(status = QueueItem.PAUSED, speed = "", eta = "") }
        running[id]?.let { abortRun(it) }
        updateNotification()
    }

    /** Stops the run behind [token] and keeps its end from looking like a failure. */
    private fun abortRun(token: String) {
        aborted.add(token)
        Engine.cancel(token)
    }

    /** True when this run was stopped, or its item is paused, cancelled or gone. */
    private fun stopped(id: String, token: String): Boolean {
        if (token in aborted) return true
        val item = Queue.get(id) ?: return true
        return item.status == QueueItem.PAUSED || item.status == QueueItem.CANCELLED
    }

    // --- notification ----------------------------------------------------

    private fun createChannel() {
        val manager = getSystemService(NotificationManager::class.java)
        val channel = NotificationChannel(
            CHANNEL_ID,
            "Downloads",
            NotificationManager.IMPORTANCE_LOW,
        ).apply { description = "Shows what MeTube is downloading" }
        manager.createNotificationChannel(channel)
    }

    private fun buildNotification(): Notification {
        val items = Queue.all()
        val active = items.count { it.status == QueueItem.STARTING }
        val queued = items.count { it.status == QueueItem.QUEUED }
        val current = items.firstOrNull { it.status == QueueItem.STARTING }

        val text = when {
            current != null -> {
                val pct = current.progress.toInt()
                val tail = listOf(current.speed, current.eta).filter { it.isNotBlank() }.joinToString(" · ")
                "$pct%  ${current.fmt}  ${if (tail.isBlank()) "" else tail}".trim()
            }
            queued > 0 -> "$queued waiting - press Start"
            else -> "Queue idle"
        }

        val open = PendingIntent.getActivity(
            this,
            0,
            Intent(this, MainActivity::class.java),
            PendingIntent.FLAG_IMMUTABLE or PendingIntent.FLAG_UPDATE_CURRENT,
        )

        return NotificationCompat.Builder(this, CHANNEL_ID)
            .setContentTitle("MeTube - $active downloading, $queued queued")
            .setContentText(text)
            .setSmallIcon(android.R.drawable.stat_sys_download)
            .setOngoing(active > 0)
            .setOnlyAlertOnce(true)
            .setContentIntent(open)
            .setProgress(100, current?.progress?.toInt() ?: 0, current == null)
            .build()
    }

    private fun updateNotification() {
        val manager = getSystemService(NotificationManager::class.java)
        manager.notify(NOTIFICATION_ID, buildNotification())
    }

    private fun ensureForeground() {
        val notification = buildNotification()
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.UPSIDE_DOWN_CAKE) {
            startForeground(NOTIFICATION_ID, notification, ServiceInfo.FOREGROUND_SERVICE_TYPE_DATA_SYNC)
        } else {
            startForeground(NOTIFICATION_ID, notification)
        }
        wakeLock?.takeIf { !it.isHeld }?.acquire(2 * 60 * 60 * 1000L)
    }

    /** Stop the service (and the notification) when nothing is left to do. */
    private fun maybeSleep() {
        if (running.isNotEmpty()) return
        if (Queue.all().any { it.status == QueueItem.QUEUED }) return
        wakeLock?.takeIf { it.isHeld }?.release()
        stopForeground(STOP_FOREGROUND_REMOVE)
        stopSelf()
    }

    companion object {
        private const val TAG = "DownloadService"
        private const val CHANNEL_ID = "downloads"
        private const val NOTIFICATION_ID = 1

        const val ACTION_ADD = "com.metube.app.ADD"
        const val ACTION_START = "com.metube.app.START"
        const val ACTION_RESCHEDULE = "com.metube.app.RESCHEDULE"
        const val ACTION_PAUSE_ALL = "com.metube.app.PAUSE_ALL"
        const val ACTION_PAUSE_ONE = "com.metube.app.PAUSE_ONE"
        const val ACTION_RESUME_ONE = "com.metube.app.RESUME_ONE"
        const val ACTION_CANCEL_ONE = "com.metube.app.CANCEL_ONE"
        const val ACTION_RETRY_ONE = "com.metube.app.RETRY_ONE"
        const val ACTION_REMOVE_ONE = "com.metube.app.REMOVE_ONE"

        private const val EXTRA_URL = "url"
        private const val EXTRA_FMT = "fmt"
        private const val EXTRA_QUALITY = "quality"
        private const val EXTRA_ID = "id"

        fun add(context: Context, url: String, fmt: String, quality: String) =
            send(context) { intent ->
                intent.action = ACTION_ADD
                intent.putExtra(EXTRA_URL, url)
                intent.putExtra(EXTRA_FMT, fmt)
                intent.putExtra(EXTRA_QUALITY, quality)
            }

        fun start(context: Context) = send(context) { it.action = ACTION_START }

        fun pauseAll(context: Context) = send(context) { it.action = ACTION_PAUSE_ALL }

        /** Pick up a new parallel-download limit while workers are running. */
        fun reschedule(context: Context) = send(context) { it.action = ACTION_RESCHEDULE }

        fun pause(context: Context, id: String) = send(context) { intent ->
            intent.action = ACTION_PAUSE_ONE
            intent.putExtra(EXTRA_ID, id)
        }

        fun resume(context: Context, id: String) = send(context) { intent ->
            intent.action = ACTION_RESUME_ONE
            intent.putExtra(EXTRA_ID, id)
        }

        fun cancel(context: Context, id: String) = send(context) { intent ->
            intent.action = ACTION_CANCEL_ONE
            intent.putExtra(EXTRA_ID, id)
        }

        fun retry(context: Context, id: String) = send(context) { intent ->
            intent.action = ACTION_RETRY_ONE
            intent.putExtra(EXTRA_ID, id)
        }

        fun remove(context: Context, id: String) = send(context) { intent ->
            intent.action = ACTION_REMOVE_ONE
            intent.putExtra(EXTRA_ID, id)
        }

        private fun send(context: Context, fill: (Intent) -> Unit) {
            val intent = Intent(context, DownloadService::class.java)
            fill(intent)
            ContextCompat.startForegroundService(context, intent)
        }
    }
}

/** "1.23MiB/s" from a yt-dlp progress line, or "". */
internal fun parseSpeed(line: String): String {
    val match = Regex("""at\s+([0-9.]+\s*[KMG]i?B/s)""").find(line)
    return match?.groupValues?.getOrNull(1)?.replace(" ", "") ?: ""
}

/** Card text for a failed download: the cookie hint when that is the fix, else the reason. */
internal fun cardFailure(reason: String): String = cookiesHint(reason) ?: shorten(reason)

/** Keep a failure line short enough for a card. */
internal fun shorten(text: String, limit: Int = 160): String {
    val single = text.lineSequence().firstOrNull { it.isNotBlank() } ?: text
    return if (single.length <= limit) single else single.take(limit - 1) + "…"
}
