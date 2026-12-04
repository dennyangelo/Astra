package com.openauto.dash.companion

import android.content.Context

object CarSyncPrefs {
    private const val PREFS = "car_connect_sync"
    private const val KEY_YT_CAST = "yt_cast"
    private const val KEY_YTM_SYNC = "ytm_sync"
    private const val KEY_WAZE_SYNC = "waze_sync"
    private const val KEY_AUTO_KEYBOARD = "auto_keyboard"
    private const val KEY_CALLS = "calls_sync"

    private fun p(c: Context) = c.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun youtubeCast(c: Context): Boolean = p(c).getBoolean(KEY_YT_CAST, true)
    fun setYoutubeCast(c: Context, on: Boolean) = p(c).edit().putBoolean(KEY_YT_CAST, on).apply()

    fun ytMusicSync(c: Context): Boolean = p(c).getBoolean(KEY_YTM_SYNC, true)
    fun setYtMusicSync(c: Context, on: Boolean) = p(c).edit().putBoolean(KEY_YTM_SYNC, on).apply()

    fun wazeSync(c: Context): Boolean = p(c).getBoolean(KEY_WAZE_SYNC, true)
    fun setWazeSync(c: Context, on: Boolean) = p(c).edit().putBoolean(KEY_WAZE_SYNC, on).apply()

    fun autoKeyboard(c: Context): Boolean = p(c).getBoolean(KEY_AUTO_KEYBOARD, true)
    fun setAutoKeyboard(c: Context, on: Boolean) = p(c).edit().putBoolean(KEY_AUTO_KEYBOARD, on).apply()

    fun callsSync(c: Context): Boolean = p(c).getBoolean(KEY_CALLS, true)
    fun setCallsSync(c: Context, on: Boolean) = p(c).edit().putBoolean(KEY_CALLS, on).apply()
}
