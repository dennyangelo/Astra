package com.openauto.dash.companion

import android.content.ComponentName
import android.content.Context
import android.graphics.Bitmap
import android.media.MediaMetadata
import android.media.session.MediaController
import android.media.session.MediaSessionManager
import android.media.session.PlaybackState
import android.os.Handler
import android.os.Looper
import android.util.Base64
import com.openauto.dash.link.MediaQueue
import com.openauto.dash.link.NowPlaying
import com.openauto.dash.link.OpenMedia
import com.openauto.dash.link.PhoneMediaKey
import com.openauto.dash.link.QueueEntry
import java.io.ByteArrayOutputStream
import java.net.HttpURLConnection
import java.net.URL
import java.net.URLEncoder
import java.util.concurrent.Executors

/**
 * What the phone plays, for the car's media tile: the unit's Bluetooth
 * passes the sound but not the cover (and often not the title), so the
 * companion reads the phone's own media sessions, through its notification
 * access, and sends title, artist and cover over the link ([NowPlaying]).
 */
object PhoneMedia {
    /** Covers go as a JPEG this wide at most: sharp on the tile, a few dozen KB on the link. */
    private const val ART_PX = 320
    /** Title and state changes come in bursts; one message for each burst. */
    private const val SETTLE_MS = 300L
    /** A jump in the position bigger than this (a seek) is sent even when nothing else changed. */
    private const val PROGRESS_RESEND_MS = 1_500L

    private val main = Handler(Looper.getMainLooper())
    private var appContext: Context? = null
    private var manager: MediaSessionManager? = null
    private var controller: MediaController? = null
    /** The cover the car has, so it is sent once per track. */
    private var sentArt = 0
    private var last: NowPlaying? = null

    private val sessions = MediaSessionManager.OnActiveSessionsChangedListener { follow(it.orEmpty()) }

    private val callback = object : MediaController.Callback() {
        override fun onMetadataChanged(metadata: MediaMetadata?) = changed()
        override fun onPlaybackStateChanged(state: PlaybackState?) = changed()
        override fun onSessionDestroyed() {
            controller?.unregisterCallback(this)
            controller = null
            changed()
        }
    }

    /** Follows the phone's media while the link service runs; needs notification access. */
    fun start(context: Context) = main.post {
        if (appContext != null) return@post
        val app = context.applicationContext
        val m = app.getSystemService(MediaSessionManager::class.java) ?: return@post
        val listener = ComponentName(app, PhoneNotificationListener::class.java)
        val active = try {
            m.addOnActiveSessionsChangedListener(sessions, listener, main)
            m.getActiveSessions(listener)
        } catch (e: SecurityException) {
            // No notification access yet: tried again when the link comes up.
            return@post
        }
        appContext = app
        manager = m
        follow(active)
    }

    fun stop() = main.post {
        runCatching { manager?.removeOnActiveSessionsChangedListener(sessions) }
        controller?.unregisterCallback(callback)
        controller = null
        manager = null
        appContext = null
        last = null
        seekToMs = null
    }

    /** The link just came up: the car has no cover yet, so everything goes again. */
    fun linked(context: Context) = main.post {
        if (appContext == null) start(context)
        sentArt = 0
        last = null
        seekToMs = null
        changed()
    }

    /**
     * The car's media tile pressed a button: it goes to the player the car shows.
     * [positionMs] is the target of a seek bar drag; the 5 second steps work
     * from wherever the player is now, so a slightly stale title never matters.
     */
    fun key(key: PhoneMediaKey.Key, positionMs: Long = 0) = main.post {
        val c = controller ?: return@post
        val controls = c.transportControls
        val durationMs = c.metadata?.getLong(MediaMetadata.METADATA_KEY_DURATION) ?: 0L
        fun target(from: Long): Long {
            val at = from.coerceAtLeast(0L)
            return if (durationMs > 0L) at.coerceAtMost(durationMs) else at
        }
        val now = c.playbackState?.position ?: 0L
        val seekTo = when (key) {
            PhoneMediaKey.Key.SEEK_BACK -> target(now - PhoneMediaKey.SEEK_STEP_MS)
            PhoneMediaKey.Key.SEEK_FORWARD -> target(now + PhoneMediaKey.SEEK_STEP_MS)
            PhoneMediaKey.Key.SEEK_TO -> target(positionMs)
            else -> null
        }
        runCatching {
            when (key) {
                PhoneMediaKey.Key.PLAY_PAUSE ->
                    if (c.playbackState?.state == PlaybackState.STATE_PLAYING) controls.pause() else controls.play()
                PhoneMediaKey.Key.NEXT -> controls.skipToNext()
                PhoneMediaKey.Key.PREVIOUS -> controls.skipToPrevious()
                PhoneMediaKey.Key.SEEK_BACK, PhoneMediaKey.Key.SEEK_FORWARD, PhoneMediaKey.Key.SEEK_TO ->
                    seekTo?.let(controls::seekTo)
            }
        }
        // A player's own state lags a moment behind the seek it was given: the
        // car hears where it was put, not where it still says it was.
        if (seekTo != null) {
            val title = c.metadata?.getString(MediaMetadata.METADATA_KEY_TITLE)
                ?: c.metadata?.getString(MediaMetadata.METADATA_KEY_DISPLAY_TITLE)
            seekToMs = title.orEmpty() to seekTo
        }
        // The unit's bar jumps at once instead of waiting for the player's own report.
        changed()
    }

    /** Follows the session that is playing, else the first one. */
    private fun follow(active: List<MediaController>) {
        val pick = active.firstOrNull { it.playbackState?.state == PlaybackState.STATE_PLAYING } ?: active.firstOrNull()
        if (pick?.sessionToken == controller?.sessionToken) return changed()
        controller?.unregisterCallback(callback)
        controller = pick
        pick?.registerCallback(callback, main)
        changed()
    }

    private fun changed() {
        main.removeCallbacks(send)
        main.postDelayed(send, SETTLE_MS)
    }

    private val send = Runnable {
        val c = controller
        val meta = c?.metadata
        val title = meta?.getString(MediaMetadata.METADATA_KEY_TITLE) ?: meta?.getString(MediaMetadata.METADATA_KEY_DISPLAY_TITLE)
        val artist = meta?.getString(MediaMetadata.METADATA_KEY_ARTIST) ?: meta?.getString(MediaMetadata.METADATA_KEY_DISPLAY_SUBTITLE).orEmpty()
        val isPlaying = c?.playbackState?.state == PlaybackState.STATE_PLAYING
        val art = meta?.let { it.getBitmap(MediaMetadata.METADATA_KEY_ALBUM_ART) ?: it.getBitmap(MediaMetadata.METADATA_KEY_ART) ?: it.getBitmap(MediaMetadata.METADATA_KEY_DISPLAY_ICON) }
        val artKey = art?.let { artKeyOf(it) } ?: 0
        val reported = c?.playbackState?.position?.coerceAtLeast(0L) ?: 0L
        // Just after a seek the player still reports the old spot: the car is
        // told where it was put until the player catches up with it. A seek on
        // the track before this one is forgotten with it.
        val put = seekToMs?.takeIf { it.first == title.orEmpty() }?.second
        if (put == null) seekToMs = null
        val positionMs = if (put != null && kotlin.math.abs(reported - put) > 1_000L) {
            put
        } else {
            seekToMs = null
            reported
        }
        val message = NowPlaying(
            title = title.orEmpty(),
            artist = artist,
            album = meta?.getString(MediaMetadata.METADATA_KEY_ALBUM).orEmpty(),
            playing = isPlaying,
            durationMs = meta?.getLong(MediaMetadata.METADATA_KEY_DURATION) ?: 0L,
            artKey = artKey,
            positionMs = positionMs
        )
        // The position alone moves constantly: only a real change (or a seek
        // big enough to see on the unit's bar) is worth a message.
        val before = last
        val sameElsewhere = before != null && message.copy(positionMs = 0) == before.copy(positionMs = 0)
        val seeked = before != null && kotlin.math.abs(message.positionMs - before.positionMs) > PROGRESS_RESEND_MS
        if (sameElsewhere && !seeked) return@Runnable
        last = message
        val withArt = if (art != null && artKey != sentArt) message.copy(artJpeg = jpeg(art)) else message
        LinkServer.send(withArt)
        if (withArt.artJpeg != null) sentArt = artKey

        // 1:1 YouTube / YT Music app cast sync when a new video/track starts or buffers on phone
        val ctx = appContext
        val pkg = c?.packageName
        val pbState = c?.playbackState?.state
        val activeForSync = isPlaying || pbState == PlaybackState.STATE_BUFFERING || pbState == PlaybackState.STATE_CONNECTING
        if (ctx != null && activeForSync && !title.isNullOrBlank()) {
            val rawUri = meta?.getString(MediaMetadata.METADATA_KEY_MEDIA_URI)?.trim().orEmpty()
            val mediaId = meta?.getString(MediaMetadata.METADATA_KEY_MEDIA_ID)?.trim().orEmpty()
            val openKey = "$pkg|$title|$mediaId|$rawUri"
            if (openKey != lastOpenKey) {
                lastOpenKey = openKey
                val isYtMusic = pkg == "com.google.android.apps.youtube.music"
                val isYoutube = pkg == "com.google.android.youtube"
                val wantCast = (isYoutube && CarSyncPrefs.youtubeCast(ctx)) || (isYtMusic && CarSyncPrefs.ytMusicSync(ctx))
                if (wantCast) {
                    val appTag = if (isYtMusic) "ytmusic" else "youtube"
                    val pos = c.playbackState?.position ?: 0L
                    // Mute/pause phone immediately so audio plays only on the head unit
                    autoPausedAt = android.os.SystemClock.elapsedRealtime()
                    castActive = true
                    runCatching { c.transportControls.pause() }
                    val knownUrl = when {
                        rawUri.startsWith("http", ignoreCase = true) -> rawUri
                        isYoutube && mediaId.matches(Regex("[A-Za-z0-9_-]{11}")) ->
                            "https://www.youtube.com/watch?v=$mediaId"
                        isYtMusic && mediaId.matches(Regex("[A-Za-z0-9_-]{11}")) ->
                            "https://music.youtube.com/watch?v=$mediaId"
                        else -> ""
                    }
                    if (knownUrl.isNotEmpty()) {
                        LinkServer.send(OpenMedia(app = appTag, title = title, artist = artist, url = knownUrl, positionMs = pos))
                    } else {
                        val q = listOf(title, artist).filter { it.isNotBlank() }.joinToString(" ")
                        resolver.execute {
                            val resolved = resolveYouTubeUrl(q, isYtMusic)
                            LinkServer.send(OpenMedia(app = appTag, title = title, artist = artist, url = resolved, positionMs = pos))
                        }
                    }
                }
            } else if (castActive && android.os.SystemClock.elapsedRealtime() - autoPausedAt > 2000L) {
                val nowPlaying = pbState == PlaybackState.STATE_PLAYING
                val nowPaused = pbState == PlaybackState.STATE_PAUSED
                if (nowPlaying && lastControlSent != "play") {
                    lastControlSent = "play"
                    LinkServer.send(OpenMedia(app = "control_play", title = "control"))
                } else if (nowPaused && lastControlSent != "pause") {
                    lastControlSent = "pause"
                    LinkServer.send(OpenMedia(app = "control_pause", title = "control"))
                }
            }
            if (pkg == "com.google.android.youtube" || pkg == "com.google.android.apps.youtube.music") {
                val q = c?.queue.orEmpty().take(25).map {
                    QueueEntry(
                        id = it.queueId,
                        title = it.description.title?.toString().orEmpty(),
                        subtitle = it.description.subtitle?.toString().orEmpty()
                    )
                }.filter { it.title.isNotBlank() }
                val qHash = q.hashCode()
                if (qHash != lastQueueHash) {
                    lastQueueHash = qHash
                    LinkServer.send(MediaQueue(app = if (pkg == "com.google.android.apps.youtube.music") "ytmusic" else "youtube", items = q))
                }
            }
        }
    }

    private var lastOpenKey: String = ""
    private var lastQueueHash: Int = 0
    private var autoPausedAt: Long = 0L
    private var castActive: Boolean = false
    private var lastControlSent: String = ""
    /** Where a seek from the car just put the player, and the track it was on, until its own state says the same. */
    private var seekToMs: Pair<String, Long>? = null
    private val resolver = Executors.newSingleThreadExecutor()

    private fun resolveYouTubeUrl(query: String, isYtMusic: Boolean): String {
        if (query.isBlank()) return ""
        return runCatching {
            val url = URL("https://www.youtube.com/results?search_query=${URLEncoder.encode(query, "UTF-8")}")
            val conn = (url.openConnection() as HttpURLConnection).apply {
                connectTimeout = 2500
                readTimeout = 2500
                setRequestProperty("User-Agent", "Mozilla/5.0")
            }
            try {
                val html = conn.inputStream.bufferedReader().use { it.readText() }
                val m = Regex("\"videoId\":\"([A-Za-z0-9_-]{11})\"").find(html)
                val vid = m?.groupValues?.getOrNull(1) ?: return@runCatching ""
                if (isYtMusic) "https://music.youtube.com/watch?v=$vid" else "https://www.youtube.com/watch?v=$vid"
            } finally {
                conn.disconnect()
            }
        }.getOrDefault("")
    }

    /** Tells covers apart cheaply: size and a few pixels. */
    private fun artKeyOf(b: Bitmap): Int {
        var h = 31 * b.width + b.height
        for (i in 1..8) {
            val x = (b.width * i / 9).coerceIn(0, b.width - 1)
            val y = (b.height * i / 9).coerceIn(0, b.height - 1)
            h = 31 * h + runCatching { b.getPixel(x, y) }.getOrDefault(0)
        }
        return if (h == 0) 1 else h
    }

    private fun jpeg(b: Bitmap): String? = runCatching {
        val scale = minOf(1f, ART_PX.toFloat() / maxOf(b.width, b.height))
        val small = if (scale < 1f) Bitmap.createScaledBitmap(b, (b.width * scale).toInt().coerceAtLeast(1), (b.height * scale).toInt().coerceAtLeast(1), true) else b
        val out = ByteArrayOutputStream()
        small.compress(Bitmap.CompressFormat.JPEG, 82, out)
        Base64.encodeToString(out.toByteArray(), Base64.NO_WRAP)
    }.getOrNull()
}
