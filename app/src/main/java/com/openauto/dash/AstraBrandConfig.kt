package com.openauto.dash

import androidx.compose.ui.graphics.Color

/**
 * Central Astra branding & theme configuration.
 * Edit colors, corner radii, or display name here to re-theme the entire Astra dashboard.
 */
object AstraBrandConfig {
    const val APP_NAME = "Astra"
    const val SPLASH_WORDMARK = "ASTRA"

    // Super-dark OLED black surfaces
    val Background = Color(0xFF020203)
    val BackgroundTop = Color(0xFF050507)
    val BackgroundBottom = Color(0xFF000000)
    val Bar = Color(0xFF050507)
    val Card = Color(0xFF0A0A0E)
    val CardHi = Color(0xFF14141A)
    val Line = Color(0x1EFFFFFF)

    // True Astra Red accent palette
    val AccentRed = Color(0xFFFF0000)
    val AccentRedHot = Color(0xFFFF2A2A)
    val AccentRedDark = Color(0xFFB30000)
    val CriticalRed = Color(0xFFFF3B30)

    // Typography & secondary tones
    val TextPrimary = Color(0xFFFFFFFF)
    val TextSecondary = Color(0xFF9AA1AB)
    val Muted = Color(0xFF6B717C)
    val Good = Color(0xFF34D399)
}
