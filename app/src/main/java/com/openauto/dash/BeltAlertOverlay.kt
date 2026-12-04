package com.openauto.dash

import android.content.Context
import androidx.compose.foundation.layout.Row
import androidx.compose.foundation.layout.Spacer
import androidx.compose.foundation.layout.padding
import androidx.compose.foundation.layout.size
import androidx.compose.foundation.layout.width
import androidx.compose.material.icons.Icons
import androidx.compose.material.icons.filled.AirlineSeatReclineNormal
import androidx.compose.material3.Icon
import androidx.compose.material3.MaterialTheme
import androidx.compose.material3.Text
import androidx.compose.runtime.Composable
import androidx.compose.runtime.collectAsState
import androidx.compose.runtime.getValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.res.stringResource
import androidx.compose.ui.text.font.FontWeight
import androidx.compose.ui.unit.dp
import com.openauto.dash.vehicle.K
import com.openauto.dash.vehicle.Vehicle
import com.openauto.dash.vehicle.speedKmhFlow
import kotlinx.coroutines.CoroutineScope
import kotlinx.coroutines.Dispatchers
import kotlinx.coroutines.SupervisorJob
import kotlinx.coroutines.flow.MutableStateFlow
import kotlinx.coroutines.flow.SharingStarted
import kotlinx.coroutines.flow.StateFlow
import kotlinx.coroutines.flow.combine
import kotlinx.coroutines.flow.stateIn
import kotlinx.coroutines.launch

/*
 * The seat belt reminder, from the car's own belt switch (the CAN box,
 * [CarBox]): the driver's belt unbuckled while the car moves. A small alert
 * in the chosen design ([AlertStyle]; never covering the screen while
 * driving), and said once each time it starts. Gone as soon as the belt is
 * buckled or the car stops.
 */

object BeltAlertOverlay {
    private val scope = CoroutineScope(SupervisorJob() + Dispatchers.Main)
    private var started = false
    private var window: AlertWindow? = null

    /** The driver's belt is open while moving (or parked when enabled), as the car box tells it. */
    private val _unbuckledMoving = MutableStateFlow(false)
    private val dismissed = MutableStateFlow(false)

    val alert: StateFlow<Boolean> =
        combine(RomPopups.replaced, _unbuckledMoving, AlertPreview.belt, dismissed, Modal3DHost.beltTestState) { replaced, unbuckled, preview, hidden, testState ->
            testState != null || preview || (RomPopups.Kind.BELT in replaced && unbuckled && !hidden)
        }.stateIn(scope, SharingStarted.Eagerly, false)

    internal fun dismiss() {
        if (Modal3DHost.beltTestState.value != null) {
            Modal3DHost.beltTestState.value = null
            return
        }
        if (AlertPreview.belt.value) {
            AlertPreview.stop()
            return
        }
        dismissed.value = true
    }

    val style: StateFlow<AlertStyle?> =
        combine(alert, AlertStyleStore.styles, UnitSignals.projectionOnScreen) { on, styles, projected ->
            if (!on) null else if (projected) AlertStyle.PILL else styles.of(AlertKind.BELT)
        }.arbitrated(AlertKind.BELT).stateIn(scope, SharingStarted.Eagerly, null)

    fun start(context: Context) {
        if (started) return
        started = true
        val app = AppLanguage.wrap(context.applicationContext)
        scope.launch {
            var wasMoving = false
            // The belt as the bus resolves it: one the driver taught Dashwheel wins over the car app's.
            combine(Vehicle.bus.value(K.DRIVER_BELT), speedKmhFlow(K.VEHICLE_SPEED)) { open, kmh -> open to kmh }.collect { (open, kmh) ->
                // The car's own speed, never the GPS's.
                val moving = isMoving(kmh, wasMoving)
                wasMoving = moving
                if (open != true) dismissed.value = false
                _unbuckledMoving.value = if (Modal3DHost.showBeltParked(app)) {
                    open == true
                } else {
                    beltReminder(open == true, moving)
                }
            }
        }
        // The car app gone quiet mid-drive (its app stopped, the unit slept on) takes its belt state off the bus
        // ([CarBox.BODY_SILENT_MS]): nothing is left to say "unfastened", and the alert ends. A belt the driver
        // taught is not the car app's to go quiet.
        scope.launch {
            alert.collect { on ->
                if (on && AlertPreview.belt.value.not()) AlertVoice.sayBelt(app)
            }
        }
        scope.launch {
            style.collect { style ->
                val w = window ?: AlertWindow(app, "belt", AlertKind.BELT.cardAt.gravity, rank = AlertKind.BELT.rank).also { window = it }
                if (style != null && w.canShow()) w.show(style) { BeltAlert(style) } else window?.hide()
            }
        }
    }
}

/** Remind whenever the driver's belt is unbuckled so the visual modal is always shown. */
internal fun beltReminder(driverUnbuckled: Boolean, @Suppress("UNUSED_PARAMETER") moving: Boolean): Boolean = driverUnbuckled

@Composable
internal fun BeltAlert(style: AlertStyle) {
    val context = androidx.compose.ui.platform.LocalContext.current
    val testState by Modal3DHost.beltTestState.collectAsState()
    if (Modal3DHost.use3dBelt(context) && (style == AlertStyle.FULL || style == AlertStyle.CARD)) {
        Belt3DModalWebView(
            buckled = (testState == 0),
            onDismiss = { if (Modal3DHost.tapToDismiss(context)) BeltAlertOverlay.dismiss() }
        )
        return
    }
    val text = stringResource(R.string.car_belt_fasten)
    when (style) {
        AlertStyle.BANNER -> AlertSurface(AlertStyle.BANNER, tone = DashColors.Critical) {
            Row(Modifier.padding(horizontal = 18.dp, vertical = 12.dp), verticalAlignment = Alignment.CenterVertically) {
                AlertStripe(DashColors.Critical)
                Spacer(Modifier.width(14.dp))
                Icon(Icons.Filled.AirlineSeatReclineNormal, contentDescription = null, tint = DashColors.Critical, modifier = Modifier.size(30.dp))
                Spacer(Modifier.width(14.dp))
                Text(text, color = DashColors.TextPrimary, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleMedium)
            }
        }
        AlertStyle.CARD -> AlertSurface(AlertStyle.CARD, tone = DashColors.Critical) {
            Row(Modifier.padding(horizontal = 20.dp, vertical = 16.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.AirlineSeatReclineNormal, contentDescription = null, tint = DashColors.Critical, modifier = Modifier.size(40.dp))
                Spacer(Modifier.width(14.dp))
                Text(text, color = DashColors.TextPrimary, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.titleLarge)
            }
        }
        AlertStyle.FULL -> AlertSurface(AlertStyle.FULL, tone = DashColors.Critical) {
            Row(Modifier.padding(horizontal = 28.dp, vertical = 22.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.AirlineSeatReclineNormal, contentDescription = null, tint = DashColors.Critical, modifier = Modifier.size(56.dp))
                Spacer(Modifier.width(18.dp))
                Text(text, color = DashColors.TextPrimary, fontWeight = FontWeight.Bold, style = MaterialTheme.typography.headlineSmall)
            }
        }
        else -> AlertSurface(AlertStyle.PILL, tone = DashColors.Critical) {
            Row(Modifier.padding(horizontal = 16.dp, vertical = 8.dp), verticalAlignment = Alignment.CenterVertically) {
                Icon(Icons.Filled.AirlineSeatReclineNormal, contentDescription = null, tint = DashColors.Critical, modifier = Modifier.size(22.dp))
                Spacer(Modifier.width(10.dp))
                Text(text, color = DashColors.TextPrimary, fontWeight = FontWeight.SemiBold, style = MaterialTheme.typography.bodyLarge)
            }
        }
    }
}

/** The launcher's own belt popup, for when the overlay window isn't allowed. */
@Composable
internal fun BeltAlertHost() {
    val style by BeltAlertOverlay.style.collectAsState()
    val s = style ?: return
    // The window shows through the accessibility service too (AlertWindow.show): this popup is for when neither can.
    if (SplitAccessibilityService.isConnected || android.provider.Settings.canDrawOverlays(androidx.compose.ui.platform.LocalContext.current)) return
    AlertPopup(s, AlertKind.BELT.cardAt.alignment) { BeltAlert(s) }
}
