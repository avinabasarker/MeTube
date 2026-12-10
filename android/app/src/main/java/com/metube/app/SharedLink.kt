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

/**
 * Reads the link out of text shared from another app. The YouTube app sends the
 * video title above the link, other apps send only the link. The first http or
 * https token wins; trailing punctuation is dropped.
 */
internal fun sharedUrl(text: String?): String? {
    if (text.isNullOrBlank()) return null
    val match = Regex("""https?://\S+""").find(text) ?: return null
    return match.value.trimEnd('.', ',', ';', ':', ')', ']', '"')
}
