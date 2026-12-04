package com.openauto.dash.companion

import androidx.compose.foundation.layout.ColumnScope
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.material3.Card
import androidx.compose.material3.CardDefaults
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Shapes
import androidx.compose.material3.darkColorScheme
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.LongState
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Modifier
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.unit.dp
import kotlinx.coroutines.delay

/**
 * The companion's look: the launcher's night-drive colours (deep navy, its
 * blue and teal) on softly raised cards, so both apps read as one product.
 */
internal object CompanionColors {
    val Background = Color(0xFF000000)
    val Surface = Color(0xFF060608)
    val SurfaceHigh = Color(0xFF101014)
    val Line = Color(0xFF1E1E24)
    val Blue = Color(0xFFFF0000)
    val Teal = Color(0xFFFF0000)
    val Amber = Color(0xFFF5B942)
    val Red = Color(0xFFFF0000)
    val Text = Color(0xFFFFFFFF)
    val Muted = Color(0xFF9AA1AB)
}

private val scheme = darkColorScheme(
    primary = CompanionColors.Blue,
    onPrimary = Color.White,
    primaryContainer = Color(0xFF2B0606),
    onPrimaryContainer = CompanionColors.Text,
    secondary = CompanionColors.Teal,
    onSecondary = Color.White,
    secondaryContainer = Color(0xFF220505),
    onSecondaryContainer = CompanionColors.Text,
    tertiary = CompanionColors.Amber,
    onTertiary = CompanionColors.Background,
    error = CompanionColors.Red,
    background = CompanionColors.Background,
    onBackground = CompanionColors.Text,
    surface = CompanionColors.Background,
    onSurface = CompanionColors.Text,
    surfaceVariant = CompanionColors.SurfaceHigh,
    onSurfaceVariant = CompanionColors.Muted,
    surfaceContainerLowest = CompanionColors.Background,
    surfaceContainerLow = CompanionColors.Surface,
    surfaceContainer = CompanionColors.Surface,
    surfaceContainerHigh = CompanionColors.SurfaceHigh,
    surfaceContainerHighest = CompanionColors.SurfaceHigh,
    outline = CompanionColors.Line,
    outlineVariant = CompanionColors.Line
)

private val shapes = Shapes(
    small = RoundedCornerShape(10.dp),
    medium = RoundedCornerShape(16.dp),
    large = RoundedCornerShape(22.dp)
)

@Composable
internal fun CompanionTheme(content: @Composable () -> Unit) {
    MaterialTheme(colorScheme = scheme, shapes = shapes, content = content)
}

/**
 * The wall clock, read again at each [stepMs] boundary: for what is said
 * relative to now ("50 min ago", "Today"), which nothing else recomposes.
 * The head unit's ([SkinKit]) without its page gate: the phone has no pages.
 */
@Composable
internal fun rememberWallClock(stepMs: Long): LongState {
    val now = remember { mutableLongStateOf(System.currentTimeMillis()) }
    LaunchedEffect(stepMs) {
        now.longValue = System.currentTimeMillis()
        while (true) {
            delay(stepMs - System.currentTimeMillis() % stepMs)
            now.longValue = System.currentTimeMillis()
        }
    }
    return now
}

/** The companion's card: one raised surface, no border, large corners. */
@Composable
internal fun Panel(modifier: Modifier = Modifier, onClick: (() -> Unit)? = null, content: @Composable ColumnScope.() -> Unit) {
    val colors = CardDefaults.cardColors(containerColor = CompanionColors.Surface)
    val shape = MaterialTheme.shapes.large
    if (onClick != null) Card(onClick = onClick, modifier = modifier.fillMaxWidth(), shape = shape, colors = colors, content = content)
    else Card(modifier = modifier.fillMaxWidth(), shape = shape, colors = colors, content = content)
}
