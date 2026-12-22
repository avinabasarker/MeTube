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

import org.junit.Assert.assertFalse
import org.junit.Assert.assertTrue
import org.junit.Test

class UpdaterTest {

    private val week = 7L * 24 * 60 * 60 * 1000
    private val now = 1_800_000_000_000L

    @Test
    fun theFirstRunChecksForAnUpdate() {
        assertTrue(engineUpdateDue(0L, now))
    }

    @Test
    fun aCheckOlderThanAWeekRunsAgain() {
        assertTrue(engineUpdateDue(now - week - 1, now))
    }

    @Test
    fun aCheckInsideTheWeekIsLeftAlone() {
        assertFalse(engineUpdateDue(now - week + 1, now))
        assertFalse(engineUpdateDue(now, now))
    }
}
