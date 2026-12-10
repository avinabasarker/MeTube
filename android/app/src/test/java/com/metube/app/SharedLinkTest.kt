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
import org.junit.Test

class SharedLinkTest {

    @Test
    fun theYouTubeAppFormatGivesTheLink() {
        val shared = "Never Gonna Give You Up\nhttps://youtu.be/dQw4w9WgXcQ?si=abc123"
        assertEquals("https://youtu.be/dQw4w9WgXcQ?si=abc123", sharedUrl(shared))
    }

    @Test
    fun aBareLinkIsAccepted() {
        assertEquals("https://www.youtube.com/watch?v=dQw4w9WgXcQ",
            sharedUrl("https://www.youtube.com/watch?v=dQw4w9WgXcQ"))
    }

    @Test
    fun aLinkAtTheEndOfASentenceLosesItsFullStop() {
        assertEquals("https://youtu.be/abc", sharedUrl("Watch this: https://youtu.be/abc."))
    }

    @Test
    fun theFirstLinkWins() {
        assertEquals("https://youtu.be/first",
            sharedUrl("https://youtu.be/first and https://youtu.be/second"))
    }

    @Test
    fun textWithoutALinkGivesNothing() {
        assertNull(sharedUrl("just some text"))
        assertNull(sharedUrl(""))
        assertNull(sharedUrl(null))
    }
}
