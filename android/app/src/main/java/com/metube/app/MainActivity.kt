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

import android.Manifest
import android.content.Intent
import android.content.pm.PackageManager
import android.content.Context
import android.net.Uri
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.horizontalScroll
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.rememberScrollState
import androidx.compose.foundation.verticalScroll
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Surface
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableIntStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.saveable.rememberSaveable
import androidx.compose.runtime.rememberCoroutineScope
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat
import java.io.File
import kotlinx.coroutines.launch

private val Ember = darkColorScheme(
    primary = Color(0xFFE8A33D),
    background = Color(0xFF0B0B0D),
    surface = Color(0xFF141417),
    onBackground = Color(0xFFEDEDF0),
    onSurface = Color(0xFFEDEDF0),
)

private const val SCREEN_QUEUE = "queue"
private const val SCREEN_HISTORY = "history"
private const val SCREEN_SETTINGS = "settings"

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Queue.attach(applicationContext)
        History.attach(applicationContext)
        // A rotation must not add the shared link a second time.
        if (savedInstanceState == null) addSharedLink(intent)
        setContent {
            MaterialTheme(colorScheme = Ember) {
                // Without a Surface the text colour falls back to black, which is
                // invisible on the dark background.
                Surface(
                    color = MaterialTheme.colorScheme.background,
                    contentColor = MaterialTheme.colorScheme.onBackground,
                    modifier = Modifier.fillMaxSize(),
                ) {
                    var screen by rememberSaveable { mutableStateOf(SCREEN_QUEUE) }
                    when (screen) {
                        SCREEN_HISTORY -> HistoryScreen(onBack = { screen = SCREEN_QUEUE })
                        SCREEN_SETTINGS -> SettingsScreen(onBack = { screen = SCREEN_QUEUE })
                        else -> QueueScreen(
                            onOpenHistory = { screen = SCREEN_HISTORY },
                            onOpenSettings = { screen = SCREEN_SETTINGS },
                        )
                    }
                }
            }
        }
    }

    /** A second share while the app is open comes in here. */
    override fun onNewIntent(intent: Intent) {
        super.onNewIntent(intent)
        setIntent(intent)
        addSharedLink(intent)
    }

    private fun addSharedLink(intent: Intent?) {
        val url = sharedUrl(intent?.getStringExtra(Intent.EXTRA_TEXT)) ?: return
        val settings = (applicationContext as MetubeApp).settings
        DownloadService.add(this, url, settings.lastFormat, settings.lastQuality)
    }
}

@Composable
private fun QueueScreen(onOpenHistory: () -> Unit, onOpenSettings: () -> Unit) {
    val context = LocalContext.current
    val items by Queue.items.collectAsState()

    val permission = rememberLauncherForActivityResult(
        ActivityResultContracts.RequestPermission(),
    ) { /* The download still works without the notification. */ }

    LaunchedEffect(Unit) {
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.TIRAMISU &&
            ContextCompat.checkSelfPermission(context, Manifest.permission.POST_NOTIFICATIONS) !=
            PackageManager.PERMISSION_GRANTED
        ) {
            permission.launch(Manifest.permission.POST_NOTIFICATIONS)
        }
    }

    val settings = (context.applicationContext as? MetubeApp)?.settings
    var url by remember { mutableStateOf("") }
    // Remembered so a link shared from another app gets the same output.
    var fmt by remember { mutableStateOf(settings?.lastFormat ?: "MP3") }
    var quality by remember { mutableStateOf(settings?.lastQuality ?: "Best Available") }

    fun choose(newFmt: String, newQuality: String) {
        fmt = newFmt
        quality = newQuality
        settings?.lastFormat = newFmt
        settings?.lastQuality = newQuality
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(
            verticalAlignment = Alignment.CenterVertically,
            modifier = Modifier.fillMaxWidth(),
        ) {
            Text(
                "MeTube",
                style = MaterialTheme.typography.headlineSmall,
                modifier = Modifier.weight(1f),
            )
            TextButton(onClick = onOpenHistory) { Text("History") }
            TextButton(onClick = onOpenSettings) { Text("Settings") }
        }
        Text(
            "Downloads keep running when the screen goes off. Files go to Download/.",
            style = MaterialTheme.typography.bodySmall,
        )

        OutlinedTextField(
            value = url,
            onValueChange = { url = it },
            label = { Text("YouTube link") },
            singleLine = true,
            modifier = Modifier.fillMaxWidth(),
        )

        Row(
            horizontalArrangement = Arrangement.spacedBy(6.dp),
            modifier = Modifier.horizontalScroll(rememberScrollState()),
        ) {
            Formats.PRESETS.forEach { (label, presetFmt, presetQuality) ->
                FilterChip(
                    selected = fmt == presetFmt && quality == presetQuality,
                    onClick = { choose(presetFmt, presetQuality) },
                    label = { Text(label) },
                )
            }
        }

        ChipRow(Formats.ALL, fmt) { option ->
            choose(option, if (option == "MP4") quality else "Best Available")
        }

        if (fmt == "MP4") {
            ChipRow(Formats.QUALITIES, quality) { choose(fmt, it) }
        }

        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            Button(
                enabled = url.isNotBlank(),
                onClick = {
                    DownloadService.add(context, url.trim(), fmt, quality)
                    url = ""
                },
            ) { Text("Add to queue") }

            TextButton(
                enabled = items.any { it.status == QueueItem.QUEUED || it.status == QueueItem.PAUSED },
                onClick = { DownloadService.start(context) },
            ) { Text("Start") }

            TextButton(
                enabled = items.any { it.status == QueueItem.STARTING || it.status == QueueItem.QUEUED },
                onClick = { DownloadService.pauseAll(context) },
            ) { Text("Pause all") }
        }

        val active = items.count { it.status == QueueItem.STARTING }
        val queued = items.count { it.status == QueueItem.QUEUED }
        Text(
            "$active downloading, $queued queued, ${MetubeApp.instance?.settings?.parallelDownloads ?: 1} at a time",
            style = MaterialTheme.typography.labelSmall,
        )

        if (items.isEmpty()) {
            Text(
                "Nothing in the queue yet. Paste a link above.",
                style = MaterialTheme.typography.bodyMedium,
            )
        }

        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(items, key = { it.id }) { item ->
                QueueCard(item)
            }
        }
    }
}

@Composable
private fun QueueCard(item: QueueItem) {
    val context = LocalContext.current

    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(
                item.title.ifBlank { item.url },
                style = MaterialTheme.typography.bodyMedium,
            )
            Text(
                listOf(item.fmt, item.quality, item.status)
                    .filter { it.isNotBlank() }
                    .joinToString(" · "),
                style = MaterialTheme.typography.labelSmall,
            )

            if (item.status == QueueItem.STARTING) {
                LinearProgressIndicator(
                    progress = { item.progress / 100f },
                    modifier = Modifier.fillMaxWidth(),
                )
                val tail = listOf(item.speed, item.eta)
                    .filter { it.isNotBlank() }
                    .joinToString(" · ")
                Text(
                    "${item.progress.toInt()}% ${if (tail.isBlank()) "" else "· $tail"}",
                    style = MaterialTheme.typography.labelSmall,
                )
            }

            if (item.message.isNotBlank()) {
                Text(item.message, style = MaterialTheme.typography.labelSmall)
            }

            Row(
                horizontalArrangement = Arrangement.spacedBy(4.dp),
                verticalAlignment = Alignment.CenterVertically,
            ) {
                when {
                    item.status == QueueItem.STARTING || item.status == QueueItem.QUEUED -> {
                        TextButton(onClick = { DownloadService.pause(context, item.id) }) {
                            Text("Pause")
                        }
                        TextButton(onClick = { DownloadService.cancel(context, item.id) }) {
                            Text("Cancel")
                        }
                    }
                    item.status == QueueItem.PAUSED -> {
                        TextButton(onClick = { DownloadService.resume(context, item.id) }) {
                            Text("Resume")
                        }
                        TextButton(onClick = { DownloadService.remove(context, item.id) }) {
                            Text("Remove")
                        }
                    }
                    QueueItem.isFailed(item.status) || item.status == QueueItem.CANCELLED -> {
                        TextButton(onClick = { DownloadService.retry(context, item.id) }) {
                            Text("Retry")
                        }
                        TextButton(onClick = { DownloadService.remove(context, item.id) }) {
                            Text("Remove")
                        }
                    }
                    else -> {
                        TextButton(onClick = { DownloadService.remove(context, item.id) }) {
                            Text("Remove")
                        }
                    }
                }
            }
        }
    }
}

/** One scrolling row of chips, so a long list never needs two rows. */
@Composable
private fun ChipRow(options: List<String>, selected: String, onSelect: (String) -> Unit) {
    Row(
        horizontalArrangement = Arrangement.spacedBy(6.dp),
        modifier = Modifier.horizontalScroll(rememberScrollState()),
    ) {
        options.forEach { option ->
            FilterChip(
                selected = option == selected,
                onClick = { onSelect(option) },
                label = { Text(option) },
            )
        }
    }
}

@Composable
private fun SettingsScreen(onBack: () -> Unit) {
    val context = LocalContext.current
    val app = context.applicationContext as? MetubeApp
    val settings = app?.settings
    val scope = rememberCoroutineScope()
    var parallel by remember { mutableIntStateOf(settings?.parallelDownloads ?: 1) }
    var cookies by remember { mutableStateOf(app?.cookies) }
    var cookiesNote by remember { mutableStateOf("") }
    val updateStatus by Updater.status.collectAsState()
    val updating by Updater.busy.collectAsState()
    // Re-read after an update, so the line shows the file that now runs.
    val version = remember(updateStatus) { app?.let { Updater.version(it) }.orEmpty() }

    val picker = rememberLauncherForActivityResult(
        ActivityResultContracts.OpenDocument(),
    ) { uri: Uri? ->
        if (uri == null) return@rememberLauncherForActivityResult
        val imported = importCookies(context, uri)
        cookies = app?.cookies
        cookiesNote = if (imported) {
            "cookies.txt imported"
        } else {
            "That file could not be read. Pick an exported cookies.txt."
        }
    }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .verticalScroll(rememberScrollState())
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onBack) { Text("Back") }
            Text("Settings", style = MaterialTheme.typography.headlineSmall)
        }

        Text("Downloads at the same time", style = MaterialTheme.typography.bodyMedium)
        ChipRow(listOf("1", "2", "3", "4"), parallel.toString()) { option ->
            parallel = option.toInt()
            settings?.parallelDownloads = parallel
            // A higher number must start more workers now, not after a restart.
            if (Queue.all().any { it.status == QueueItem.STARTING }) {
                DownloadService.reschedule(context)
            }
        }
        Text(
            "More at the same time use more data and battery. Files still go to Download/.",
            style = MaterialTheme.typography.labelSmall,
        )

        Text("yt-dlp", style = MaterialTheme.typography.bodyMedium)
        Text(
            if (version.isBlank()) "version unknown" else version,
            style = MaterialTheme.typography.labelSmall,
        )
        Button(enabled = !updating, onClick = { scope.launch { Updater.update(context) } }) {
            Text(if (updating) "Updating…" else "Update now")
        }
        if (updateStatus.isNotBlank()) {
            Text(updateStatus, style = MaterialTheme.typography.labelSmall)
        }
        Text(
            "The app looks for a new yt-dlp once a week and when you press the button." +
                " FFmpeg is inside the APK, so it changes only with a new app version.",
            style = MaterialTheme.typography.labelSmall,
        )

        Text(
            "Cookies for private and age-restricted links",
            style = MaterialTheme.typography.bodyMedium,
        )
        Text(
            if (cookies != null) "cookies.txt is in use" else "No cookies.txt imported",
            style = MaterialTheme.typography.labelSmall,
        )
        Row(horizontalArrangement = Arrangement.spacedBy(8.dp)) {
            TextButton(onClick = { picker.launch(arrayOf("*/*")) }) {
                Text("Import cookies.txt")
            }
            if (cookies != null) {
                TextButton(
                    onClick = {
                        app?.cookiesFile?.delete()
                        cookies = null
                        cookiesNote = "cookies.txt removed"
                    },
                ) { Text("Remove") }
            }
        }
        if (cookiesNote.isNotBlank()) {
            Text(cookiesNote, style = MaterialTheme.typography.labelSmall)
        }
        Text(
            "Export cookies.txt from your browser with a cookies export add-on, then import" +
                " it here. The file stays on this phone.",
            style = MaterialTheme.typography.labelSmall,
        )
    }
}

/** Copies the picked cookies.txt into the app folder. A failed copy keeps the old one. */
private fun importCookies(context: Context, uri: Uri): Boolean {
    val target = File(context.filesDir, "cookies.txt")
    val temp = File(context.filesDir, "cookies.tmp")
    return try {
        context.contentResolver.openInputStream(uri)?.use { input ->
            temp.outputStream().use { output -> input.copyTo(output) }
        } ?: return false
        if (temp.length() == 0L) return false
        target.delete()
        temp.renameTo(target)
    } catch (_: Exception) {
        false
    } finally {
        temp.delete()
    }
}

@Composable
private fun HistoryScreen(onBack: () -> Unit) {
    val rows by History.rows.collectAsState()

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Row(verticalAlignment = Alignment.CenterVertically) {
            TextButton(onClick = onBack) { Text("Back") }
            Text(
                "History",
                style = MaterialTheme.typography.headlineSmall,
                modifier = Modifier.weight(1f),
            )
            if (rows.isNotEmpty()) {
                TextButton(onClick = { History.clear() }) { Text("Clear") }
            }
        }

        if (rows.isEmpty()) {
            Text(
                "Nothing here yet. Each finished download shows up with its file name.",
                style = MaterialTheme.typography.bodyMedium,
            )
            return@Column
        }

        Text("last ${HistoryRow.LIMIT} downloads", style = MaterialTheme.typography.labelSmall)
        LazyColumn(
            modifier = Modifier.fillMaxSize(),
            verticalArrangement = Arrangement.spacedBy(8.dp),
        ) {
            items(rows.reversed(), key = { it.id }) { row ->
                HistoryCard(row)
            }
        }
    }
}

@Composable
private fun HistoryCard(row: HistoryRow) {
    Card(
        colors = CardDefaults.cardColors(containerColor = MaterialTheme.colorScheme.surface),
        modifier = Modifier.fillMaxWidth(),
    ) {
        Column(
            modifier = Modifier.padding(12.dp),
            verticalArrangement = Arrangement.spacedBy(4.dp),
        ) {
            Text(
                row.fileName.ifBlank { row.title.ifBlank { row.url } },
                style = MaterialTheme.typography.bodyMedium,
            )
            Text(
                listOf(row.status, row.fmt, row.quality)
                    .filter { it.isNotBlank() }
                    .joinToString(" · "),
                style = MaterialTheme.typography.labelSmall,
            )
            if (row.timestamp.isNotBlank()) {
                Text(row.timestamp, style = MaterialTheme.typography.labelSmall)
            }
            if (row.failureReason.isNotBlank()) {
                Text(row.failureReason, style = MaterialTheme.typography.labelSmall)
            }
        }
    }
}
