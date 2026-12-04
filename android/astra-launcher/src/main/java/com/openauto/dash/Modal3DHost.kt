package com.openauto.dash

import android.annotation.SuppressLint
import android.content.Context
import android.graphics.Color as AndroidColor
import android.webkit.WebView
import android.webkit.WebViewClient
import androidx.compose.foundation.clickable
import androidx.compose.foundation.interaction.MutableInteractionSource
import androidx.compose.foundation.layout.Box
import androidx.compose.foundation.layout.fillMaxSize
import androidx.compose.foundation.layout.heightIn
import androidx.compose.foundation.layout.widthIn
import androidx.compose.foundation.shape.RoundedCornerShape
import androidx.compose.runtime.Composable
import androidx.compose.runtime.LaunchedEffect
import androidx.compose.runtime.getValue
import androidx.compose.runtime.mutableStateOf
import androidx.compose.runtime.remember
import androidx.compose.runtime.setValue
import androidx.compose.ui.Alignment
import androidx.compose.ui.Modifier
import androidx.compose.ui.draw.clip
import androidx.compose.ui.platform.LocalContext
import androidx.compose.ui.unit.dp
import androidx.compose.ui.viewinterop.AndroidView
import kotlinx.coroutines.delay
import kotlinx.coroutines.launch

internal object Modal3DHost {
    private const val PREFS = "astra_3d_modal"
    private const val KEY_3D_DOORS = "use_3d_doors"
    private const val KEY_3D_BELT = "use_3d_belt"
    private const val KEY_TAP_DISMISS = "tap_to_dismiss"
    private const val KEY_BELT_PARKED = "show_belt_parked"

    /** null = not testing; 1 = unbuckled; 0 = buckled (exit animation). */
    val beltTestState = kotlinx.coroutines.flow.MutableStateFlow<Int?>(null)
    private val testScope = kotlinx.coroutines.CoroutineScope(
        kotlinx.coroutines.SupervisorJob() + kotlinx.coroutines.Dispatchers.Main
    )

    fun startBeltTest() {
        testScope.launch {
            beltTestState.value = 1
            delay(2200L)
            if (beltTestState.value == 1) {
                beltTestState.value = 0
                delay(2000L)
            }
            beltTestState.value = null
        }
    }

    private fun prefs(context: Context) =
        context.applicationContext.getSharedPreferences(PREFS, Context.MODE_PRIVATE)

    fun use3dDoors(context: Context): Boolean = prefs(context).getBoolean(KEY_3D_DOORS, true)
    fun setUse3dDoors(context: Context, on: Boolean) {
        prefs(context).edit().putBoolean(KEY_3D_DOORS, on).apply()
    }

    fun use3dBelt(context: Context): Boolean = prefs(context).getBoolean(KEY_3D_BELT, true)
    fun setUse3dBelt(context: Context, on: Boolean) {
        prefs(context).edit().putBoolean(KEY_3D_BELT, on).apply()
    }

    fun tapToDismiss(context: Context): Boolean = prefs(context).getBoolean(KEY_TAP_DISMISS, true)
    fun setTapToDismiss(context: Context, on: Boolean) {
        prefs(context).edit().putBoolean(KEY_TAP_DISMISS, on).apply()
    }

    fun showBeltParked(context: Context): Boolean = prefs(context).getBoolean(KEY_BELT_PARKED, true)
    fun setShowBeltParked(context: Context, on: Boolean) {
        prefs(context).edit().putBoolean(KEY_BELT_PARKED, on).apply()
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
internal fun Door3DModalWebView(
    doors: McuReader.DoorState,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    var webView by remember { mutableStateOf<WebView?>(null) }
    var loaded by remember { mutableStateOf(false) }

    val lf = if (doors.frontLeft) 1 else 0
    val rf = if (doors.frontRight) 1 else 0
    val lr = if (doors.rearLeft) 1 else 0
    val rr = if (doors.rearRight) 1 else 0
    val hood = if (doors.bonnet) 1 else 0
    val trunk = if (doors.tailgate) 1 else 0

    LaunchedEffect(loaded, lf, rf, lr, rr, hood, trunk) {
        val wv = webView ?: return@LaunchedEffect
        if (!loaded) return@LaunchedEffect
        wv.evaluateJavascript(
            "if(window.__setPaused)window.__setPaused(false);" +
                "if(window.__playEnter)window.__playEnter();" +
                "if(window.__setDoors)window.__setDoors($lf,$rf,$lr,$rr,$hood,$trunk);",
            null
        )
    }

    Modal3DContainer(onDismiss = onDismiss, modifier = modifier) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = {
                WebView(context).apply {
                    setBackgroundColor(AndroidColor.TRANSPARENT)
                    settings.javaScriptEnabled = true
                    @Suppress("DEPRECATION")
                    settings.allowFileAccessFromFileURLs = true
                    webViewClient = object : WebViewClient() {
                        override fun onPageFinished(view: WebView?, url: String?) {
                            loaded = true
                        }
                    }
                    loadUrl("file:///android_asset/astra3d/index.html")
                    webView = this
                }
            }
        )
    }
}

@SuppressLint("SetJavaScriptEnabled")
@Composable
internal fun Belt3DModalWebView(
    buckled: Boolean = false,
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier,
) {
    val context = LocalContext.current
    var webView by remember { mutableStateOf<WebView?>(null) }
    var loaded by remember { mutableStateOf(false) }

    LaunchedEffect(loaded, buckled) {
        val wv = webView ?: return@LaunchedEffect
        if (!loaded) return@LaunchedEffect
        if (buckled) {
            wv.evaluateJavascript("if(window.__setSeatbelts)window.__setSeatbelts(0,0,0,0,0);", null)
        } else {
            wv.evaluateJavascript(
                "if(window.__setPaused)window.__setPaused(false);" +
                    "if(window.__playEnter)window.__playEnter();" +
                    "if(window.__setSeatbelts)window.__setSeatbelts(1,0,0,0,0);",
                null
            )
        }
    }

    Modal3DContainer(onDismiss = onDismiss, modifier = modifier) {
        AndroidView(
            modifier = Modifier.fillMaxSize(),
            factory = {
                WebView(context).apply {
                    setBackgroundColor(AndroidColor.TRANSPARENT)
                    settings.javaScriptEnabled = true
                    @Suppress("DEPRECATION")
                    settings.allowFileAccessFromFileURLs = true
                    webViewClient = object : WebViewClient() {
                        override fun onPageFinished(view: WebView?, url: String?) {
                            loaded = true
                        }
                    }
                    loadUrl("file:///android_asset/astra3d/seatbelt.html")
                    webView = this
                }
            }
        )
    }
}

@Composable
private fun Modal3DContainer(
    onDismiss: () -> Unit,
    modifier: Modifier = Modifier,
    content: @Composable () -> Unit,
) {
    Box(
        modifier = modifier
            .widthIn(min = 320.dp, max = 560.dp)
            .heightIn(min = 260.dp, max = 460.dp)
            .clip(RoundedCornerShape(24.dp))
            .clickable(
                interactionSource = remember { MutableInteractionSource() },
                indication = null,
                onClick = onDismiss
            ),
        contentAlignment = Alignment.Center,
    ) {
        content()
    }
}
