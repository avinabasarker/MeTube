package com.metube.app

import org.junit.Assert.assertEquals
import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class QueueItemTest {

    @Test
    fun etaIsReadable() {
        assertEquals("", QueueItem.formatEta(0))
        assertEquals("", QueueItem.formatEta(-5))
        assertEquals("9s", QueueItem.formatEta(9))
        assertEquals("1:05", QueueItem.formatEta(65))
        assertEquals("10:00", QueueItem.formatEta(600))
    }

    @Test
    fun failureKeepsItsReason() {
        val status = QueueItem.failed("could not read cookies")
        assertEquals("Failed: could not read cookies", status)
        assertTrue(QueueItem.isFailed(status))
    }

    @Test
    fun aCompletedItemIsNotAFailure() {
        assertFalse(QueueItem.isFailed(QueueItem.COMPLETED))
        assertFalse(QueueItem.isFailed(QueueItem.QUEUED))
    }
}
