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

import org.junit.Assert.assertEquals
import org.junit.Assert.assertNull
import org.junit.Assert.assertTrue
import org.junit.Test

class EngineFailureTest {

    @Test
    fun theErrorLineBecomesTheReason() {
        assertEquals(
            "yt-dlp exit 1: [youtube] dQw4w9WgXcQ: Video unavailable",
            failureReason(1, "ERROR: [youtube] dQw4w9WgXcQ: Video unavailable\n"),
        )
    }

    @Test
    fun warningsAroundTheErrorAreSkipped() {
        val err = """
            WARNING: falling back to the generic information extractor
            ERROR: Unsupported URL: https://example.com/nothing
            WARNING: something after the failure
        """.trimIndent()

        assertEquals(
            "yt-dlp exit 1: Unsupported URL: https://example.com/nothing",
            failureReason(1, err),
        )
    }

    @Test
    fun theLastErrorLineWins() {
        val err = "ERROR: first problem\nERROR: HTTP Error 403: Forbidden"

        assertEquals("yt-dlp exit 1: HTTP Error 403: Forbidden", failureReason(1, err))
    }

    @Test
    fun plainErrorTextIsStillUsed() {
        assertEquals("yt-dlp exit 2: bad URL", failureReason(2, "  bad URL  \n"))
    }

    @Test
    fun anEmptyErrorOutputStillNamesTheExitCode() {
        assertEquals("yt-dlp exit 130 with no error text", failureReason(130, ""))
        assertEquals("yt-dlp exit 130 with no error text", failureReason(130, "\n\n"))
    }

    @Test
    fun theLibraryExceptionGetsTheSameCleanLine() {
        // This is what a failed run really throws.
        val thrown = Exception("ERROR: [youtube] aaaaaaaaaaa: This video is unavailable")

        assertEquals(
            "yt-dlp: [youtube] aaaaaaaaaaa: This video is unavailable",
            exceptionReason(thrown),
        )
    }

    @Test
    fun aThrownMessageWithoutAnErrorLineIsKept() {
        assertEquals("yt-dlp: Canceled", exceptionReason(Exception("Canceled")))
        assertEquals(
            "IllegalStateException",
            exceptionReason(IllegalStateException("")),
        )
    }

    @Test
    fun anAgeGatePointsAtTheCookiesImport() {
        val reason = exceptionReason(
            Exception("ERROR: [youtube] NV6m8jmJr4I: Sorry, this content is age-restricted"),
        )
        val hint = cookiesHint(reason)!!

        assertTrue(hint.startsWith("This video is age-restricted."))
        assertTrue(hint.contains("Settings"))
        assertTrue(hint.contains("Import cookies.txt"))
        // The card shows the hint instead of the long yt-dlp line.
        assertEquals(hint, cardFailure(reason))
    }

    @Test
    fun aSignInWallPointsAtTheCookiesImport() {
        val ageWall = failureReason(1, "ERROR: [youtube] abc: Sign in to confirm your age. ")
        assertTrue(cookiesHint(ageWall)!!.startsWith("This video is age-restricted."))

        val botWall = failureReason(1, "ERROR: [youtube] abc: Sign in to confirm you're not a bot")
        assertEquals(cookiesHint(botWall), cardFailure(botWall))
        assertTrue(cookiesHint(botWall)!!.contains("Import cookies.txt"))

        val privateVideo = failureReason(1, "ERROR: [youtube] abc: Private video. Sign in if you have access")
        assertTrue(cookiesHint(privateVideo)!!.startsWith("This video needs a sign-in."))
    }

    @Test
    fun otherFailuresKeepTheirOwnText() {
        val plain = "yt-dlp exit 1: [youtube] abc: Video unavailable"
        assertNull(cookiesHint(plain))
        assertEquals("yt-dlp exit 1: [youtube] abc: Video unavailable", cardFailure(plain))
    }
}
