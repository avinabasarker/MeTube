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
