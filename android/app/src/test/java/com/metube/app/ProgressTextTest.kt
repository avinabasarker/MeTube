package com.metube.app

import org.junit.Assert.assertEquals
import org.junit.Test

class ProgressTextTest {

    @Test
    fun speedIsTakenFromTheProgressLine() {
        assertEquals(
            "1.23MiB/s",
            parseSpeed("[download]  45.2% of 10.00MiB at 1.23MiB/s ETA 00:05"),
        )
        assertEquals("850KiB/s", parseSpeed("[download] 10% at 850KiB/s"))
        assertEquals("", parseSpeed("[download] 10% of 5MiB"))
    }

    @Test
    fun speedIsEmptyForOtherLines() {
        assertEquals("", parseSpeed(""))
        assertEquals("", parseSpeed("[youtube] extracting"))
    }

    @Test
    fun failureTextKeepsTheFirstUsefulLine() {
        assertEquals(
            "ERROR: Video unavailable",
            shorten("\nERROR: Video unavailable\nmore detail"),
        )
    }

    @Test
    fun aLongLineIsCut() {
        val long = "x".repeat(400)
        val short = shorten(long)
        assertEquals(160, short.length)
        assertEquals("…", short.takeLast(1))
    }
}
