package com.openauto.dash

import android.accounts.AccountManager
import android.content.Context
import android.content.Intent
import android.database.ContentObserver
import android.net.Uri
import android.os.Handler
import android.os.Looper
import android.provider.Settings
import android.widget.Toast
import com.openauto.dash.link.Destination
import com.openauto.dash.link.OpenMedia
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch
import kotlinx.coroutines.withContext

/**
 * Central Car Connect & Phone Sync settings for Astra.
 * Cleanly splits YouTube Cast, YouTube Music sync, Waze route sync,
 * auto-keyboard, calls, and "Choose profile" whitelisting.
 */
object CarSyncConfig {
    private const val PREFS = "car_connect_sync"
    private const val KEY_YT_CAST = "youtube_cast_sync"
    private const val KEY_YTM_SYNC = "ytmusic_app_sync"
    private const val KEY_WAZE_SYNC = "waze_route_sync"
    private const val KEY_AUTO_KEYBOARD = "auto_keyboard"
    private const val KEY_CALLS_UNIT = "calls_over_unit"

    private const val YT_PKG = "com.google.android.youtube"
    private const val YTM_PKG = "com.google.android.apps.youtube.music"

    private var lastMediaKey: String = ""
    private var lastMediaAt: Long = 0L
    private var lastSwitchedAccount: String = ""
    private var profileObserverStarted = false

    private fun prefs(context: Context) =
        context.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun youtubeCastSync(context: Context): Boolean = prefs(context).getBoolean(KEY_YT_CAST, true)
    fun setYoutubeCastSync(context: Context, on: Boolean) = prefs(context).edit().putBoolean(KEY_YT_CAST, on).apply()

    fun ytMusicAppSync(context: Context): Boolean = prefs(context).getBoolean(KEY_YTM_SYNC, true)
    fun setYtMusicAppSync(context: Context, on: Boolean) = prefs(context).edit().putBoolean(KEY_YTM_SYNC, on).apply()

    fun wazeRouteSync(context: Context): Boolean = prefs(context).getBoolean(KEY_WAZE_SYNC, true)
    fun setWazeRouteSync(context: Context, on: Boolean) = prefs(context).edit().putBoolean(KEY_WAZE_SYNC, on).apply()

    fun autoKeyboard(context: Context): Boolean = prefs(context).getBoolean(KEY_AUTO_KEYBOARD, true)
    fun setAutoKeyboard(context: Context, on: Boolean) = prefs(context).edit().putBoolean(KEY_AUTO_KEYBOARD, on).apply()

    fun callsOverUnit(context: Context): Boolean = prefs(context).getBoolean(KEY_CALLS_UNIT, true)
    fun setCallsOverUnit(context: Context, on: Boolean) = prefs(context).edit().putBoolean(KEY_CALLS_UNIT, on).apply()

    fun activeProfileLabel(context: Context): String {
        val name = runCatching {
            Settings.Global.getString(context.contentResolver, "qf_active_profile_name")
        }.getOrNull()
        return name?.takeIf { it.isNotBlank() } ?: "Any paired phone"
    }

    /**
     * Registers a phone connected via Astra / Car Connect into the shared
     * "Choose profile" whitelist (`qf_known_profiles`) so it immediately appears
     * in Quick Settings -> Choose profile.
     */
    fun registerLinkedPhone(context: Context, deviceName: String, ipAddress: String = "") {
        val cleanName = deviceName.trim().ifBlank { "Phone" }
        val cleanIp = ipAddress.trimStart('/')
        runCatching {
            val cr = context.contentResolver
            val raw = Settings.Global.getString(cr, "qf_known_profiles") ?: "[]"
            val arr = org.json.JSONArray(raw)
            var foundIdx = -1
            for (i in 0 until arr.length()) {
                val obj = arr.getJSONObject(i)
                if (obj.optString("name").equals(cleanName, ignoreCase = true) ||
                    (cleanIp.isNotBlank() && obj.optString("lastIp") == cleanIp)
                ) {
                    foundIdx = i
                    break
                }
            }
            val entry = org.json.JSONObject().apply {
                put("id", "astra_${cleanName.lowercase().replace(Regex("[^a-z0-9]"), "_")}")
                put("name", cleanName)
                put("btMac", if (foundIdx >= 0) arr.getJSONObject(foundIdx).optString("btMac", "") else "")
                put("lastIp", cleanIp.ifBlank { if (foundIdx >= 0) arr.getJSONObject(foundIdx).optString("lastIp", "") else "" })
            }
            if (foundIdx >= 0) arr.put(foundIdx, entry) else arr.put(entry)
            Settings.Global.putString(cr, "qf_known_profiles", arr.toString())
            Settings.Global.putInt(cr, "qf_profile_connected", 1)

            val pairing = Settings.Global.getString(cr, "qf_pairing_mode") == "1"
            val active = Settings.Global.getString(cr, "qf_active_profile_name").orEmpty()
            if (pairing || active.isBlank()) {
                Settings.Global.putString(cr, "qf_active_profile_name", cleanName)
                Settings.Global.putString(cr, "qf_active_profile_ip", cleanIp)
                Settings.Global.putString(cr, "qf_pairing_mode", "0")
                syncYouTubeAccountForProfile(context, cleanName)
            } else {
                syncYouTubeAccountForProfile(context, active)
            }
            context.sendBroadcast(Intent("com.qf.systemui.REFRESH_PROFILE_TILE"))
        }
    }

    fun googleAccountsOnUnit(context: Context): List<String> {
        val fromMgr = runCatching {
            AccountManager.get(context).getAccountsByType("com.google").map { it.name }.distinct()
        }.getOrDefault(emptyList())
        return fromMgr
    }

    fun googleAccountForProfile(context: Context, profileName: String): String {
        val key = "yt_google_acct_${profileName.trim().lowercase()}"
        val saved = prefs(context).getString(key, "").orEmpty().trim()
        if (saved.isNotBlank()) return saved
        val firstWord = profileName.trim().split(' ', '_', '-').firstOrNull()?.lowercase().orEmpty()
        if (firstWord.length >= 3) {
            val matched = googleAccountsOnUnit(context).firstOrNull { it.lowercase().contains(firstWord) }
            if (!matched.isNullOrBlank()) return matched
        }
        return ""
    }

    fun setGoogleAccountForProfile(context: Context, profileName: String, email: String) {
        val key = "yt_google_acct_${profileName.trim().lowercase()}"
        prefs(context).edit().putString(key, email.trim()).apply()
        syncYouTubeAccountForProfile(context, profileName)
    }

    fun startProfileObserver(context: Context) {
        if (profileObserverStarted) return
        profileObserverStarted = true
        val appCtx = context.applicationContext
        runCatching {
            val uri = Settings.Global.getUriFor("qf_active_profile_name")
            appCtx.contentResolver.registerContentObserver(uri, false, object : ContentObserver(Handler(Looper.getMainLooper())) {
                override fun onChange(selfChange: Boolean) {
                    val active = activeProfileLabel(appCtx)
                    if (active != "Any paired phone") {
                        syncYouTubeAccountForProfile(appCtx, active)
                    }
                }
            })
        }
    }

    fun syncYouTubeAccountForProfile(context: Context, profileName: String) {
        val email = googleAccountForProfile(context, profileName)
        if (email.isBlank() || email == lastSwitchedAccount) return
        if (!PrivilegedShell.access.value.shell) return
        lastSwitchedAccount = email
        val safeEmail = email.replace("'", "").replace("\"", "").replace("&", "")
        syncScope.launch {
            val cmd = """
                for pkg in com.google.android.youtube com.google.android.apps.youtube.music; do
                  f="/data/data/${'$'}pkg/shared_prefs/youtube.xml"
                  if [ -f "${'$'}f" ]; then
                    if grep -q 'name="user_account"' "${'$'}f"; then
                      sed -i 's|<string name="user_account">[^<]*</string>|<string name="user_account">$safeEmail</string>|g' "${'$'}f"
                    else
                      sed -i 's|</map>|    <string name="user_account">$safeEmail</string>\n</map>|' "${'$'}f"
                    fi
                    sed -i 's|<boolean name="user_signed_out" value="true" />|<boolean name="user_signed_out" value="false" />|g' "${'$'}f"
                    am force-stop "${'$'}pkg" >/dev/null 2>&1 || true
                  fi
                done
            """.trimIndent()
            runCatching { DockShell.shell(context, cmd, 8L) }
        }
    }

    fun openChooseProfile(context: Context) {
        val intent = Intent("com.andrerinas.headunitrevived.CHOOSE_PROFILE").apply {
            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
        }
        val ok = runCatching { context.startActivity(intent); true }.getOrDefault(false)
        if (!ok) {
            Toast.makeText(context, "Install Auto to choose device profiles", Toast.LENGTH_SHORT).show()
        }
    }

    fun handleOpenMedia(context: Context, msg: OpenMedia) {
        val app = msg.app.lowercase()
        if (app.startsWith("control_")) {
            val code = when (app) {
                "control_pause" -> android.view.KeyEvent.KEYCODE_MEDIA_PAUSE
                "control_play" -> android.view.KeyEvent.KEYCODE_MEDIA_PLAY
                "control_next" -> android.view.KeyEvent.KEYCODE_MEDIA_NEXT
                "control_prev" -> android.view.KeyEvent.KEYCODE_MEDIA_PREVIOUS
                else -> return
            }
            val am = context.getSystemService(android.media.AudioManager::class.java) ?: return
            am.dispatchMediaKeyEvent(android.view.KeyEvent(android.view.KeyEvent.ACTION_DOWN, code))
            am.dispatchMediaKeyEvent(android.view.KeyEvent(android.view.KeyEvent.ACTION_UP, code))
            return
        }
        val isYoutube = app == "youtube"
        val isYtMusic = app == "ytmusic"
        if (isYoutube && !youtubeCastSync(context)) return
        if (isYtMusic && !ytMusicAppSync(context)) return

        val query = listOf(msg.title, msg.artist).filter { it.isNotBlank() }.joinToString(" ").trim()
        if (query.isBlank() && msg.url.isBlank()) return

        val key = "$app|$query|${msg.url}"
        val now = System.currentTimeMillis()
        if (key == lastMediaKey && now - lastMediaAt < 4_000L) return
        lastMediaKey = key
        lastMediaAt = now

        val targetPkg = if (isYtMusic) YTM_PKG else YT_PKG
        val finalUrl = if (msg.url.isNotBlank() && msg.positionMs >= 3_000L && !msg.url.contains("t=")) {
            val sep = if (msg.url.contains("?")) "&" else "?"
            "${msg.url}${sep}t=${msg.positionMs / 1000L}s"
        } else {
            msg.url
        }
        val launchIntent = if (finalUrl.isNotBlank()) {
            Intent(Intent.ACTION_VIEW, Uri.parse(finalUrl)).apply {
                setPackage(targetPkg)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
        } else if (isYtMusic) {
            Intent("android.media.action.MEDIA_PLAY_FROM_SEARCH").apply {
                setPackage(YTM_PKG)
                putExtra(android.app.SearchManager.QUERY, query)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
        } else {
            Intent(Intent.ACTION_SEARCH).apply {
                setPackage(YT_PKG)
                putExtra(android.app.SearchManager.QUERY, query)
                addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
            }
        }

        val launched = runCatching { context.startActivity(launchIntent); true }.getOrDefault(false)
        if (launched) {
            syncScope.launch {
                delay(1400L)
                val am = context.getSystemService(android.media.AudioManager::class.java) ?: return@launch
                am.dispatchMediaKeyEvent(android.view.KeyEvent(android.view.KeyEvent.ACTION_DOWN, android.view.KeyEvent.KEYCODE_MEDIA_PLAY))
                am.dispatchMediaKeyEvent(android.view.KeyEvent(android.view.KeyEvent.ACTION_UP, android.view.KeyEvent.KEYCODE_MEDIA_PLAY))
            }
        }
        if (!launched && query.isNotBlank()) {
            val webUrl = if (isYtMusic) {
                "https://music.youtube.com/search?q=${Uri.encode(query)}"
            } else {
                "https://www.youtube.com/results?search_query=${Uri.encode(query)}"
            }
            runCatching {
                context.startActivity(
                    Intent(Intent.ACTION_VIEW, Uri.parse(webUrl)).apply {
                        setPackage(targetPkg)
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                )
            }.onFailure {
                runCatching {
                    context.startActivity(
                        Intent(Intent.ACTION_VIEW, Uri.parse(webUrl)).apply {
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                        }
                    )
                }
            }
        }
    }

    val openPairRequested = kotlinx.coroutines.flow.MutableStateFlow(false)
    val linkedQueue = kotlinx.coroutines.flow.MutableStateFlow<com.openauto.dash.link.MediaQueue?>(null)
    private val syncScope = CoroutineScope(SupervisorJob() + Dispatchers.IO)

    fun handleWazeDestination(context: Context, msg: Destination) {
        if (!wazeRouteSync(context)) return
        val isPreview = msg.label.startsWith("PREVIEW:")
        syncScope.launch {
            if (!isPreview && PrivilegedShell.access.value.shell) {
                runCatching { DockShell.shell(context, "am force-stop com.waze", 5L) }
                delay(150)
            }
            withContext(Dispatchers.Main) {
                if (isPreview) {
                    val q = msg.query?.takeIf { it.isNotBlank() } ?: return@withContext
                    val previewIntent = Intent(
                        Intent.ACTION_VIEW,
                        Uri.parse("waze://?q=${Uri.encode(q)}&navigate=no")
                    ).apply {
                        setPackage("com.waze")
                        addFlags(Intent.FLAG_ACTIVITY_NEW_TASK)
                    }
                    runCatching { context.startActivity(previewIntent) }
                } else {
                    NavHandoff.fromPhone(context, msg)
                }
            }
        }
    }

    fun handleWazeStop(context: Context) {
        if (!wazeRouteSync(context)) return
        syncScope.launch {
            if (PrivilegedShell.access.value.shell) {
                runCatching { DockShell.shell(context, "am force-stop com.waze", 5L) }
            }
            withContext(Dispatchers.Main) {
                runCatching {
                    context.startActivity(
                        Intent(context, MainActivity::class.java).apply {
                            addFlags(Intent.FLAG_ACTIVITY_NEW_TASK or Intent.FLAG_ACTIVITY_SINGLE_TOP)
                        }
                    )
                }
            }
        }
    }
}
