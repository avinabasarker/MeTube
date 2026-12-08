package com.metube.app

import org.junit.After
import org.junit.Assert.assertEquals
import org.junit.Assert.assertNotNull
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Before
import org.junit.Test

class QueueTest {

    @Before
    fun emptyTheQueue() = Queue.all().forEach { Queue.remove(it.id) }

    @After
    fun tidyUp() = Queue.all().forEach { Queue.remove(it.id) }

    @Test
    fun aNewItemWaitsInTheQueue() {
        val item = Queue.add("https://youtu.be/a", "MP3", "Best Available")
        assertEquals(QueueItem.QUEUED, item.status)
        assertEquals(1, Queue.all().size)
    }

    @Test
    fun nextQueuedSkipsItemsAWorkerHolds() {
        val first = Queue.add("https://youtu.be/a", "MP3", "Best Available")
        val second = Queue.add("https://youtu.be/b", "MP4", "720p")

        assertEquals(first.id, Queue.nextQueued(emptySet())?.id)
        assertEquals(second.id, Queue.nextQueued(setOf(first.id))?.id)
        assertNull(Queue.nextQueued(setOf(first.id, second.id)))
    }

    @Test
    fun updateChangesOnlyTheItemItIsGiven() {
        val first = Queue.add("https://youtu.be/a", "MP3", "Best Available")
        val second = Queue.add("https://youtu.be/b", "M4A", "Best Available")

        Queue.update(first.id) { it.copy(status = QueueItem.STARTING, progress = 42f) }

        assertEquals(QueueItem.STARTING, Queue.get(first.id)?.status)
        assertEquals(42f, Queue.get(first.id)?.progress)
        assertEquals(QueueItem.QUEUED, Queue.get(second.id)?.status)
    }

    @Test
    fun pauseAllStopsQueuedAndRunningItems() {
        val running = Queue.add("https://youtu.be/a", "MP3", "Best Available")
        Queue.add("https://youtu.be/b", "MP3", "Best Available")
        Queue.update(running.id) { it.copy(status = QueueItem.STARTING) }

        Queue.pauseAll()

        assertTrue(Queue.all().all { it.status == QueueItem.PAUSED })
        assertNull(Queue.nextQueued(emptySet()))
    }

    @Test
    fun startPutsPausedItemsBackInTheQueue() {
        val item = Queue.add("https://youtu.be/a", "MP3", "Best Available")
        Queue.update(item.id) { it.copy(status = QueueItem.PAUSED) }

        Queue.queuePaused()

        assertEquals(QueueItem.QUEUED, Queue.get(item.id)?.status)
        assertNotNull(Queue.nextQueued(emptySet()))
    }

    @Test
    fun removeTakesAnItemOut() {
        val item = Queue.add("https://youtu.be/a", "MP3", "Best Available")
        Queue.remove(item.id)
        assertNull(Queue.get(item.id))
        assertTrue(Queue.all().isEmpty())
    }
}
