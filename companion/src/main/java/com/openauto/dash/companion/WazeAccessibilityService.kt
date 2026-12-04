package com.openauto.dash.companion

import android.accessibilityservice.AccessibilityService
import android.os.Handler
import android.os.Looper
import android.view.accessibility.AccessibilityEvent
import com.openauto.dash.link.Destination

/**
 * Mirrors Waze search / route preview text on the phone to the head unit's Waze
 * before the driver even taps Start, when enabled in Astra Link.
 */
class WazeAccessibilityService : AccessibilityService() {

    private val handler = Handler(Looper.getMainLooper())
    private var pendingQuery: String = ""
    private var lastSentQuery: String = ""

    private val sendPreview = Runnable {
        val q = pendingQuery.trim()
        if (q.length >= 3 && q != lastSentQuery && CarSyncPrefs.wazeSync(this)) {
            lastSentQuery = q
            LinkServer.send(Destination(label = "PREVIEW:$q", query = q))
        }
    }

    override fun onAccessibilityEvent(event: AccessibilityEvent?) {
        val ev = event ?: return
        if (ev.packageName?.toString() != "com.waze") return
        if (!CarSyncPrefs.wazeSync(this)) return

        if (ev.eventType == AccessibilityEvent.TYPE_VIEW_TEXT_CHANGED) {
            val txt = ev.text?.joinToString(" ")?.trim().orEmpty()
            if (txt.length >= 3 && !txt.equals("Search", ignoreCase = true) && !txt.equals("Where to?", ignoreCase = true)) {
                pendingQuery = txt
                handler.removeCallbacks(sendPreview)
                handler.postDelayed(sendPreview, 1200L)
            }
        }
    }

    override fun onInterrupt() {
        handler.removeCallbacks(sendPreview)
    }
}
