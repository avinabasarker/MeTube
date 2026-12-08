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
import android.content.pm.PackageManager
import android.os.Build
import android.os.Bundle
import androidx.activity.ComponentActivity
import androidx.activity.compose.rememberLauncherForActivityResult
import androidx.activity.compose.setContent
import androidx.activity.result.contract.ActivityResultContracts
import androidx.compose.foundation.background
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.lazy.LazyColumn
import androidx.compose.foundation.lazy.items
import androidx.compose.material3.Button
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.FilterChip
import androidx.compose.material3.LinearProgressIndicator
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.OutlinedTextField
import androidx.compose.material3.Text
import androidx.compose.material3.TextButton
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.core.content.ContextCompat

private val Ember = darkColorScheme(
    primary = Color(0xFFE8A33D),
    background = Color(0xFF0B0B0D),
    surface = Color(0xFF141417),
    onBackground = Color(0xFFEDEDF0),
    onSurface = Color(0xFFEDEDF0),
)

class MainActivity : ComponentActivity() {
    override fun onCreate(savedInstanceState: Bundle?) {
        super.onCreate(savedInstanceState)
        Queue.attach(applicationContext)
        setContent {
            MaterialTheme(colorScheme = Ember) {
                QueueScreen()
            }
        }
    }
}

@Composable
private fun QueueScreen() {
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

    var url by remember { mutableStateOf("") }
    var fmt by remember { mutableStateOf("MP3") }
    var quality by remember { mutableStateOf("Best Available") }

    Column(
        modifier = Modifier
            .fillMaxSize()
            .background(MaterialTheme.colorScheme.background)
            .padding(16.dp),
        verticalArrangement = Arrangement.spacedBy(10.dp),
    ) {
        Text("MeTube", style = MaterialTheme.typography.headlineSmall)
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

        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Formats.PRESETS.forEach { (label, presetFmt, presetQuality) ->
                FilterChip(
                    selected = fmt == presetFmt && quality == presetQuality,
                    onClick = {
                        fmt = presetFmt
                        quality = presetQuality
                    },
                    label = { Text(label) },
                )
            }
        }

        Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
            Formats.ALL.forEach { option ->
                FilterChip(
                    selected = fmt == option,
                    onClick = {
                        fmt = option
                        if (option != "MP4") quality = "Best Available"
                    },
                    label = { Text(option) },
                )
            }
        }

        if (fmt == "MP4") {
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Formats.QUALITIES.take(4).forEach { option ->
                    FilterChip(
                        selected = quality == option,
                        onClick = { quality = option },
                        label = { Text(option) },
                    )
                }
            }
            Row(horizontalArrangement = Arrangement.spacedBy(6.dp)) {
                Formats.QUALITIES.drop(4).forEach { option ->
                    FilterChip(
                        selected = quality == option,
                        onClick = { quality = option },
                        label = { Text(option) },
                    )
                }
            }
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
