@file:OptIn(androidx.compose.foundation.ExperimentalFoundationApi::class)

package com.openauto.dash

import android.content.Context
import androidx.compose.runtime.rememberUpdatedState
import androidx.compose.ui.draw.drawWithCache
import androidx.compose.foundation.Image
import androidx.compose.foundation.background
import androidx.compose.foundation.border
import androidx.compose.foundation.clickable
import androidx.compose.foundation.gestures.detectHorizontalDragGestures
import androidx.compose.foundation.gestures.detectTapGestures
import androidx.compose.foundation.layout.Arrangement
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.BoxWithConstraints
import androidx.compose.foundation.layout.Column
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.fillMaxWidth
import androidx.compose.foundation.layout.height
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.foundation.shape.CircleShape
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.Forward5
import androidx.compose.material.icons.filled.MusicNote
import androidx.compose.material.icons.filled.Pause
import androidx.compose.material.icons.filled.PlayArrow
import androidx.compose.material.icons.filled.Replay5
import androidx.compose.material.icons.filled.SkipNext
import androidx.compose.material.icons.filled.SkipPrevious
import androidx.compose.material3.Button
import androidx.compose.material3.ButtonDefaults
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.mutableLongStateOf
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.draw.drawBehind
import androidx.compose.ui.geometry.CornerRadius
import androidx.compose.ui.geometry.Offset
import androidx.compose.ui.geometry.Size
import androidx.compose.ui.graphics.Brush
import androidx.compose.ui.graphics.Color
import androidx.compose.ui.graphics.asImageBitmap
import androidx.compose.ui.input.pointer.pointerInput
import androidx.compose.ui.layout.ContentScale
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.text.style.TextOverflow
import androidx.compose.ui.unit.dp
import androidx.compose.ui.unit.sp
import com.openauto.dash.link.PhoneMediaKey
import kotlinx.coroutines.delay
import androidx.compose.runtime.getValue
import androidx.compose.runtime.setValue

/*
 * Now-playing tile with album art, seek bar and transport controls.
 */

/**
 * Current playback position for the progress bar. Polls twice a second only
 * while a track with a known duration is actually playing; paused or idle
 * sessions are read once per state change and then left alone, so an idle
 * media tile no longer recomposes at 2 Hz. On a page off screen it is read
 * once and left alone too ([LocalPageActive]).
 *
 * [nudge] is bumped by a seek: the position is read again at once, so a bar
 * dragged while paused jumps where the driver let go instead of staying put.
 */
@Composable
internal fun rememberMediaPosition(mediaState: MediaState, controller: CarMediaController, nudge: Long = 0L): Long {
    var positionMs by remember { mutableLongStateOf(0L) }
    val active = LocalPageActive.current
    LaunchedEffect(mediaState.isPlaying, mediaState.title, mediaState.durationMs, active, nudge) {
        positionMs = controller.positionMs()
        if (!active || !mediaState.isPlaying || mediaState.durationMs <= 0L) return@LaunchedEffect
        while (true) {
            delay(500)
            positionMs = controller.positionMs()
        }
    }
    return positionMs
}

@Composable
internal fun MediaCard(
    mediaState: MediaState,
    controller: CarMediaController,
    hasAccess: Boolean,
    context: Context,
    modifier: Modifier = Modifier
) {
    if (DashColors.Original) {
        OriginalMediaCard(mediaState, controller, hasAccess, context, modifier)
        return
    }
    val artwork = mediaState.artwork
    val accent = DashColors.Accent
    val accent2 = DashColors.Accent2
    val glow = DashColors.Glow
    // The cover's dominant colour bleeds out beneath it, like light off a screen.
    // Both are worked out once per cover, not on every recomposition.
    val bleed = remember(artwork) { artwork?.averageColor() } ?: accent
    val art = remember(artwork) { artwork?.asImageBitmap() }
    val artShape = DashShape.Large

    Card(modifier = modifier) {
        Column(
            modifier = Modifier
                .fillMaxSize()
                .padding(18.dp),
            verticalArrangement = Arrangement.Center
        ) {
            // The cover and the titles open the player (issue #119); without access, they lead to it as the line says.
            Row(
                modifier = Modifier
                    .fillMaxWidth()
                    .clip(DashShape.Medium)
                    .clickable { if (hasAccess) controller.openPlayer() else CarMediaController.openNotificationAccessSettings(context) },
                verticalAlignment = Alignment.CenterVertically
            ) {
                Box(
                    modifier = Modifier
                        .size(88.dp)
                        .drawBehind {
                            val c = Offset(size.width * 0.5f, size.height * 0.8f)
                            val r = size.maxDimension * 1.05f
                            drawCircle(
                                brush = Brush.radialGradient(
                                    listOf(bleed.copy(alpha = 0.25f + 0.35f * glow), Color.Transparent),
                                    center = c, radius = r
                                ),
                                radius = r, center = c
                            )
                        }
                        .clip(artShape)
                        .background(Brush.linearGradient(listOf(accent, accent2)))
                        .border(1.dp, Color.White.copy(alpha = 0.22f), artShape),
                    contentAlignment = Alignment.Center
                ) {
                    if (art != null) {
                        Image(
                            bitmap = art,
                            contentDescription = null,
                            contentScale = ContentScale.Crop,
                            modifier = Modifier.fillMaxSize()
                        )
                    } else {
                        Icon(
                            imageVector = Icons.Filled.MusicNote,
                            contentDescription = null,
                            tint = Color.White.copy(alpha = 0.92f),
                            modifier = Modifier.size(42.dp)
                        )
                    }
                    // Glossy sheen over the top-left corner.
                    Box(
                        modifier = Modifier
                            .fillMaxSize()
                            .background(
                                Brush.linearGradient(
                                    listOf(Color.White.copy(alpha = 0.28f), Color.Transparent),
                                    start = Offset.Zero,
                                    end = Offset(240f, 240f)
                                )
                            )
                    )
                }
                Spacer(Modifier.width(16.dp))
                Column(modifier = Modifier.weight(1f)) {
                    Row(verticalAlignment = Alignment.CenterVertically) {
                        if (mediaState.isPlaying) {
                            Box(
                                Modifier
                                    .size(7.dp)
                                    .clip(CircleShape)
                                    .background(DashColors.Good)
                            )
                            Spacer(Modifier.width(6.dp))
                        }
                        // A radio's station, held on this line for as long as it plays; else what the player does.
                        val station = mediaState.station
                        Text(
                            text = station.ifEmpty {
                                stringResource(if (!mediaState.isPlaying && mediaState.hasMedia && mediaState.title.isNotBlank()) R.string.info_paused else R.string.info_now_playing)
                            },
                            color = DashColors.AccentInk,
                            style = if (station.isNotEmpty()) MaterialTheme.typography.labelLarge else MaterialTheme.typography.labelSmall,
                            fontWeight = FontWeight.Bold,
                            letterSpacing = if (station.isNotEmpty()) 0.5.sp else 1.5.sp,
                            maxLines = 1,
                            overflow = TextOverflow.Ellipsis
                        )
                    }
                    Spacer(Modifier.height(2.dp))
                    Text(
                        text = when {
                            mediaState.hasMedia && mediaState.title.isNotBlank() -> mediaState.title
                            hasAccess -> stringResource(R.string.info_nothing_playing)
                            else -> stringResource(R.string.info_media_access_needed)
                        },
                        color = DashColors.TextPrimary,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        style = MaterialTheme.typography.titleMedium
                    )
                    val tapToEnable = stringResource(R.string.info_media_tap_to_enable)
                    Text(
                        // The station is on its own line above: not again after the artist.
                        text = if (mediaState.station.isNotEmpty()) {
                            artistBesideStation(mediaState)
                        } else {
                            mediaState.artist.ifBlank { if (hasAccess) "\u2014" else tapToEnable }
                        },
                        color = DashColors.TextSecondary,
                        fontWeight = FontWeight.SemiBold,
                        maxLines = 1,
                        overflow = TextOverflow.Ellipsis,
                        style = MaterialTheme.typography.bodyLarge
                    )
                }
            }

            if (hasAccess) {
                // Collected so a companion that says it takes seeks turns the bar
                // into a control the moment it says so, not at the next play/pause.
                val phoneSeeks by PhoneLink.mediaSeekOn.collectAsState()
                val seekable = remember(mediaState, phoneSeeks) { controller.canSeek() } && mediaState.durationMs > 0L

                if (mediaState.durationMs > 0L) {
                    Spacer(Modifier.height(10.dp))
                    MediaTimeline(mediaState, controller, seekable)
                }

                Spacer(Modifier.height(12.dp))

                // Five controls: previous / 5 s back / play / 5 s forward / next.
                // The two seek buttons only show for a player that seeks and has
                // a length (a track, a video); a live stream has nothing to skip
                // in, and the firmware's Bluetooth app has no seek at all.
                BoxWithConstraints(modifier = Modifier.fillMaxWidth()) {
                    val compact = maxWidth < 300.dp
                    val side = if (compact) 42.dp else 50.dp
                    val sideIcon = if (compact) 24.dp else 30.dp
                    val step = if (compact) 40.dp else 46.dp
                    val stepIcon = if (compact) 22.dp else 26.dp
                    val main = if (compact) 54.dp else 66.dp
                    val mainIcon = if (compact) 30.dp else 36.dp
                    Row(
                        modifier = Modifier.fillMaxWidth(),
                        horizontalArrangement = Arrangement.SpaceEvenly,
                        verticalAlignment = Alignment.CenterVertically
                    ) {
                        GlassRoundButton(
                            icon = Icons.Filled.SkipPrevious,
                            contentDescription = stringResource(R.string.info_media_previous),
                            size = side,
                            iconSize = sideIcon,
                            onClick = { controller.previous() }
                        )
                        if (seekable) {
                            GlassRoundButton(
                                icon = Icons.Filled.Replay5,
                                contentDescription = stringResource(R.string.info_media_rewind),
                                size = step,
                                iconSize = stepIcon,
                                onClick = { controller.seekBy(-PhoneMediaKey.SEEK_STEP_MS) }
                            )
                        }
                        GradientRoundButton(
                            icon = if (mediaState.isPlaying) Icons.Filled.Pause else Icons.Filled.PlayArrow,
                            contentDescription = stringResource(R.string.info_media_play_pause),
                            size = main,
                            iconSize = mainIcon,
                            onClick = { controller.playPause() }
                        )
                        if (seekable) {
                            GlassRoundButton(
                                icon = Icons.Filled.Forward5,
                                contentDescription = stringResource(R.string.info_media_forward),
                                size = step,
                                iconSize = stepIcon,
                                onClick = { controller.seekBy(PhoneMediaKey.SEEK_STEP_MS) }
                            )
                        }
                        GlassRoundButton(
                            icon = Icons.Filled.SkipNext,
                            contentDescription = stringResource(R.string.info_media_next),
                            size = side,
                            iconSize = sideIcon,
                            onClick = { controller.next() }
                        )
                    }
                }
            } else {
                Spacer(Modifier.height(14.dp))
                Button(
                    onClick = { CarMediaController.openNotificationAccessSettings(context) },
                    colors = ButtonDefaults.buttonColors(
                        containerColor = DashColors.Accent,
                        contentColor = DashColors.OnAccent
                    ),
                    modifier = Modifier.fillMaxWidth()
                ) {
                    Text(stringResource(R.string.info_media_grant_access))
                }
            }
        }
    }
}

/**
 * Seek bar and times: the only part of the card that follows the 2 Hz position
 * poll. With [seekable] the bar is a control (tap or drag); without, it just
 * shows where the track is, for a player that can't be moved ([CarMediaController.canSeek]).
 */
@Composable
private fun MediaTimeline(mediaState: MediaState, controller: CarMediaController, seekable: Boolean) {
    // Bumped after each seek so the bar jumps to where the driver let go.
    var seeked by remember { mutableLongStateOf(0L) }
    val positionMs = rememberMediaPosition(mediaState, controller, seeked)
    MediaProgress(
        fraction = (positionMs.toFloat() / mediaState.durationMs).coerceIn(0f, 1f),
        onSeek = if (!seekable) null else { fraction ->
            controller.seekTo((fraction * mediaState.durationMs).toLong())
            seeked++
        }
    )
    Row(
        modifier = Modifier.fillMaxWidth(),
        horizontalArrangement = Arrangement.SpaceBetween
    ) {
        Text(formatTrackTime(positionMs), color = DashColors.Muted, style = MaterialTheme.typography.labelSmall)
        Text(formatTrackTime(mediaState.durationMs), color = DashColors.Muted, style = MaterialTheme.typography.labelSmall)
    }
}

/**
 * Seek bar: recessed track, accent-gradient fill with a glow, bright knob at
 * the playhead. With [onSeek] it is also the control: tap anywhere on it to
 * jump there, or drag the knob — while dragging the fill follows the finger
 * and the player is only told once, on release.
 */
@Composable
internal fun MediaProgress(
    fraction: Float,
    modifier: Modifier = Modifier,
    onSeek: ((Float) -> Unit)? = null
) {
    val accent = DashColors.Accent
    val accent2 = DashColors.Accent2
    val glow = DashColors.Glow
    val track = if (DashColors.Glass) DashColors.well(0.35f) else DashColors.CardHi
    // Where the finger is while it drags; null when it isn't touching the bar.
    var scrub by remember { mutableStateOf<Float?>(null) }
    // The position ticks twice a second; the fill gradient is built once per
    // width and the fraction read in the draw, so a tick only redraws the bar.
    val shown = rememberUpdatedState(scrub ?: fraction)
    val seekInput = if (onSeek == null) {
        Modifier
    } else {
        Modifier
            .pointerInput(onSeek) {
                detectTapGestures { at ->
                    onSeek((at.x / size.width.toFloat()).coerceIn(0f, 1f))
                }
            }
            .pointerInput(onSeek) {
                detectHorizontalDragGestures(
                    onDragStart = { at -> scrub = (at.x / size.width.toFloat()).coerceIn(0f, 1f) },
                    onHorizontalDrag = { change, _ ->
                        change.consume()
                        scrub = (change.position.x / size.width.toFloat()).coerceIn(0f, 1f)
                    },
                    onDragEnd = {
                        scrub?.let(onSeek)
                        scrub = null
                    },
                    onDragCancel = { scrub = null }
                )
            }
    }
    Spacer(
        modifier = modifier
            .fillMaxWidth()
            .height(if (onSeek != null) 26.dp else 16.dp)
            .then(seekInput)
            .drawWithCache {
                val fill = Brush.horizontalGradient(listOf(accent, accent2), endX = size.width)
                val h = 5.dp.toPx()
                val y = size.height / 2f
                val r = h / 2f
                val knobHalo = 8.dp.toPx()
                val knob = 5.dp.toPx()
                onDrawBehind {
                    drawRoundRect(
                        color = track,
                        topLeft = Offset(0f, y - r),
                        size = Size(size.width, h),
                        cornerRadius = CornerRadius(r)
                    )
                    val w = size.width * shown.value.coerceIn(0f, 1f)
                    if (w > 0f) {
                        if (glow > 0f) {
                            drawRoundRect(
                                color = accent.copy(alpha = 0.30f * glow),
                                topLeft = Offset(0f, y - h),
                                size = Size(w, h * 2f),
                                cornerRadius = CornerRadius(h)
                            )
                        }
                        drawRoundRect(
                            brush = fill,
                            topLeft = Offset(0f, y - r),
                            size = Size(w, h),
                            cornerRadius = CornerRadius(r)
                        )
                    }
                    drawCircle(color = accent.copy(alpha = 0.35f), radius = knobHalo, center = Offset(w, y))
                    drawCircle(color = Color.White, radius = knob, center = Offset(w, y))
                }
            }
    )
}
