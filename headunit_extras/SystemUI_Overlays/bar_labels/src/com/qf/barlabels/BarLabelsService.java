package com.qf.barlabels;

import android.app.Notification;
import android.app.NotificationChannel;
import android.app.NotificationManager;
import android.app.Service;
import android.content.Context;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.os.Handler;
import android.os.IBinder;
import android.os.Looper;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.widget.FrameLayout;
import android.widget.TextView;

/**
 * Fallback overlay: draws the two captions of the top bar that SystemUI cannot
 * fill in - the SSID and the bluetooth device name - in a 20px strip directly
 * under the bar.
 *
 * <pre>
 *   12.5V [battery]   9 [speaker]     12:46      [bt] [wifi]     <- SystemUI
 *                                                JBL  Leeuw      <- this service
 * </pre>
 *
 * <p>This is <em>not</em> the normal mode any more: {@link BarLabelsA11y} draws
 * the same two captions in the icon row itself, next to their own glyph, through
 * an accessibility overlay that sits above the bar.  While that overlay is up
 * ({@link Labels#barOverlayUp}) this strip is taken down again - it is only what
 * a unit gets when the accessibility service is not enabled, because the strip
 * works with a plain APPLICATION_OVERLAY window and needs nothing else.
 *
 * <p>Why the strip sits *under* the bar at all: the status bar is base layer
 * 171000, an app may only use APPLICATION_OVERLAY (121000), and the bar paints
 * its own opaque fill from inside SystemUI, so no such window can ever show a
 * pixel inside the 65px of the bar.  The 20px directly under it are free (the
 * app windows start at y=70) and the strip is opaque #050507, so it reads as the
 * second line of the top bar.
 *
 * <p>The geometry mirrors the SystemUI RRO (build_topbar_rro.py +
 * topbar_redesign_layouts.py + topbar_layouts.py), in dp = px at density 160:
 *
 * <pre>
 *   status_bar_icon_size = 64dp + a 64dp spacer at the end of the right cluster
 *   -> wifi cell 622..686, ink centre 768 - 18 - 64 - 32 = 654
 *      the bluetooth rune takes the 64dp cell before it (centre 590)
 *   captions = 12px, 6px right of the glyph ink (see Labels.Caption)
 * </pre>
 */
public class BarLabelsService extends Service {

    private static final String TAG = "BarLabels";

    /** foreground-service plumbing: a channel with importance NONE stays silent */
    private static final String CHANNEL_ID = "bar_labels";
    private static final int NOTIFICATION_ID = 1;

    // ---------------------------------------------------------------- geometry
    //
    // These numbers mirror the SystemUI RRO exactly (build_topbar_rro.py +
    // topbar_redesign_layouts.py + topbar_layouts.py); every value is a *bar
    // coordinate* in dp (density 160 => 1dp = 1px on this unit):
    //
    //   18        50                      178                     558  622  768
    //   |  pad   | battery | speaker |        BOLD CLOCK         | bt  | wifi|
    //                                                           590^  654^
    //
    //   12.5V [battery]   9 [speaker]     12:46     [bt] [wifi]  LeeuwenLAN
    //                                                JBL             <- this app
    //
    // The right cluster of status_bar.xml is end-aligned and ends with a 64dp
    // spacer, so the wifi cell ends 82px before the right edge and the two
    // 64dp status-icon cells (bluetooth + wifi) sit on 558..622 and 622..686.
    // That spacer is what hands the SSID its 81px - enough for the whole name.
    // The caption strip starts where the bar window ends (y=65) and is 20px
    // high, i.e. it is the second line of the bar.

    /** status_bar_icon_size: the width of one icon cell (dp). */
    private static final int SLOT_DP = 64;
    /** status_bar_contents paddingStart / paddingEnd (dp). */
    private static final int EDGE_DP = 18;
    /**
     * status_bar.xml: spacer at the tail of the right cluster (dp).  It is what
     * hands the SSID its room: 64dp puts the wifi ink centre on x=654 and leaves
     * 81px between the wifi ink and the bar's end padding.
     */
    private static final int RIGHT_PAD_DP = 64;

    /**
     * Half widths of the glyph ink (px): the wifi arcs are ~18px wide (ink
     * 646..661 around its centre 654), the framework bluetooth rune ~14px
     * (583..596 around its centre 590).  A caption is anchored to the edge of its
     * glyph's ink, not to the cell it lives in.
     */
    private static final int WIFI_INK_HALF_PX = 10;
    private static final int BT_INK_HALF_PX = 7;
    /** Gap between a caption and the ink of its glyph (px). */
    private static final int CAPTION_GAP_PX = 6;
    /**
     * The caption strip hangs directly under the status bar: the bar window itself
     * is 65px high and paints an opaque fill of its own from inside SystemUI (no
     * overlay can reach that), while an app window can only ever sit *below* the
     * bar window (Q: APPLICATION_OVERLAY = base layer 121000, the bar =
     * 171000).  The 20px directly under the bar are free (the app windows start
     * at y=70), so the strip lives at y = 65..85 and is opaque, which makes it
     * read as the second line of the top bar.
     */
    private static final int BAR_BOTTOM_DP = 65;
    private static final int BAND_HEIGHT_DP = 20;
    private static final int BAR_COLOR = 0xff050507;
    private static final long POLL_MS = 1500L;

    private final Handler mHandler = new Handler(Looper.getMainLooper());

    private WindowManager mWm;
    private FrameLayout mRoot;
    private Labels.Caption mWifiLabel;
    private Labels.Caption mBtLabel;
    /** last written caption set ("volt|vol|ssid|bt"), logged only when it changes. */
    private String mLastState;
    /** one-shot guard so the laid out geometry is logged only once. */
    private boolean mGeometryLogged;

    private final Runnable mTick = new Runnable() {
        @Override
        public void run() {
            if (Labels.barOverlayUp) {
                // BarLabelsA11y draws the captions in the bar row itself (its
                // window is above the status bar); this strip would then only be
                // a second, empty line under the bar - so it is taken down.
                if (mRoot != null) {
                    detach();
                }
            } else {
                if (mRoot == null) {
                    attach();
                }
                // Nothing of the a11y service is running when this strip is on
                // screen, so the bluetooth rune is kept in step here as well -
                // otherwise a unit without the accessibility service would show
                // the rune of an adapter that is switched off.
                BluetoothRune.sync(BarLabelsService.this,
                        BluetoothRune.adapterOn(BarLabelsService.this));
                refresh();
            }
            mHandler.postDelayed(this, POLL_MS);
        }
    };

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public void onCreate() {
        super.onCreate();
        startAsForeground();
    }

    /**
     * The overlay has to survive reboots and low-memory kills, and a background
     * service may not even be *started* from a BOOT_COMPLETED receiver anymore,
     * so this runs as a foreground service.  Its channel has importance NONE:
     * the service gets the foreground priority without a notification icon
     * appearing in the very bar it draws.
     */
    private void startAsForeground() {
        try {
            NotificationManager nm = getSystemService(NotificationManager.class);
            if (nm != null && nm.getNotificationChannel(CHANNEL_ID) == null) {
                NotificationChannel channel = new NotificationChannel(
                        CHANNEL_ID, "Bar labels", NotificationManager.IMPORTANCE_NONE);
                channel.setShowBadge(false);
                nm.createNotificationChannel(channel);
            }
            Notification notification = new Notification.Builder(this, CHANNEL_ID)
                    .setSmallIcon(android.R.drawable.ic_dialog_info)
                    .setContentTitle("Bar labels")
                    .setContentText("Wi-Fi and Bluetooth captions")
                    .setOngoing(true)
                    .build();
            startForeground(NOTIFICATION_ID, notification);
        } catch (Throwable t) {
            // Not fatal: the window can still be drawn, it is only less sticky.
            Log.w(TAG, "startForeground failed: " + t);
        }
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        mHandler.removeCallbacks(mTick);
        mHandler.post(mTick);
        return START_STICKY;
    }

    @Override
    public void onDestroy() {
        mHandler.removeCallbacksAndMessages(null);
        detach();
        super.onDestroy();
    }

    // ---------------------------------------------------------------- overlay

    private void attach() {
        if (mRoot != null) {
            return;
        }
        WindowManager wm = (WindowManager) getSystemService(Context.WINDOW_SERVICE);
        if (wm == null) {
            return;
        }
        float density = getResources().getDisplayMetrics().density;

        // The StatusBar window paints a near-opaque fill of its own *behind* its
        // children, so a plain application overlay (layer 2) is hidden by it and
        // only the ~4% that its alpha leaves would show.  The two legacy system
        // window types sit above the status bar and need SYSTEM_ALERT_WINDOW
        // only; the application overlay stays as the last resort so the window is
        // at least attached if both are refused on a future build.
        int[] types = {
                WindowManager.LayoutParams.TYPE_SYSTEM_OVERLAY,       // 2006
                WindowManager.LayoutParams.TYPE_SYSTEM_ERROR,         // 2010
                WindowManager.LayoutParams.TYPE_TOAST,                // 2005
                WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,  // 2038
        };
        for (int type : types) {
            // A refused addView still leaves the view registered in
            // WindowManagerGlobal ("has already been added"), so every attempt
            // needs its own hierarchy.
            FrameLayout root = buildRoot(density);
            WindowManager.LayoutParams lp = windowParams(density, type);
            try {
                wm.addView(root, lp);
                mWm = wm;
                mRoot = root;
                Log.i(TAG, "overlay attached, type=" + type);
                return;
            } catch (Throwable t) {
                // SYSTEM_ALERT_WINDOW not granted yet (or the type is refused);
                // mTick retries every POLL_MS.
                Log.w(TAG, "overlay type " + type + " rejected: " + t);
                try {
                    wm.removeViewImmediate(root);
                } catch (Throwable ignored) {
                    // never attached
                }
                mWifiLabel = null;
                mBtLabel = null;
            }
        }
    }

    /**
     * The 20dp caption strip under the bar.  It carries the two captions SystemUI
     * cannot fill in: the SSID to the right of the wifi glyph and the bluetooth
     * device name to the right of the bluetooth rune.  The two left-hand cells
     * (voltage, volume) print their own caption + glyph inside the bar itself.
     */
    private FrameLayout buildRoot(float density) {
        FrameLayout root = new FrameLayout(this);
        root.setBackgroundColor(BAR_COLOR);

        int widthPx = getResources().getDisplayMetrics().widthPixels;
        int edge = Math.round(EDGE_DP * density);
        int slot = Math.round(SLOT_DP * density);
        int rightPad = Math.round(RIGHT_PAD_DP * density);

        // the wifi glyph is the last status icon of the bar; the bluetooth rune
        // takes the 64dp cell before it
        int wifiC = widthPx - edge - rightPad - slot / 2;             // 654
        int btC = wifiC - slot;                                       // 590

        mWifiLabel = makeLabel(Gravity.START, Labels.SSID_MAX_CHARS);
        mBtLabel = makeLabel(Gravity.START, Labels.BT_MAX_CHARS);

        // bluetooth device name: right of the rune's ink
        int btLeft = btC + BT_INK_HALF_PX + CAPTION_GAP_PX;                // 603
        int btRight = wifiC - WIFI_INK_HALF_PX - CAPTION_GAP_PX;           // 638
        addCaption(root, mBtLabel, btLeft, btRight - btLeft);

        // SSID: right of the wifi glyph, up to the bar's 18dp end padding -
        // 669..750, i.e. 81px, enough for a whole "LeeuwenLAN" at 12px
        int ssidLeft = wifiC + WIFI_INK_HALF_PX + CAPTION_GAP_PX;          // 669
        addCaption(root, mWifiLabel, ssidLeft, widthPx - edge - ssidLeft);

        return root;
    }

    /** Adds a caption box of {@code widthPx} px starting at {@code leftPx}. */
    private void addCaption(FrameLayout root, Labels.Caption tv, int leftPx, int widthPx) {
        int width = Math.max(8, widthPx);
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                width, FrameLayout.LayoutParams.WRAP_CONTENT);
        lp.gravity = Gravity.START | Gravity.CENTER_VERTICAL;
        lp.leftMargin = leftPx;
        // the box width is what elide() fits the text into
        tv.boxPx = width;
        root.addView(tv, lp);
    }

    private WindowManager.LayoutParams windowParams(float density, int type) {
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams();
        lp.type = type;
        lp.format = PixelFormat.TRANSLUCENT;
        lp.gravity = Gravity.TOP | Gravity.START;
        lp.width = getResources().getDisplayMetrics().widthPixels;
        lp.height = Math.round(BAND_HEIGHT_DP * density);
        lp.x = 0;
        lp.y = Math.round(BAR_BOTTOM_DP * density);
        lp.flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS;
        lp.setTitle("QF BarLabels");
        return lp;
    }

    private void detach() {
        if (mRoot != null && mWm != null) {
            try {
                mWm.removeViewImmediate(mRoot);
            } catch (Throwable t) {
                Log.w(TAG, "overlay detach failed: " + t);
            }
        }
        mRoot = null;
        mWifiLabel = null;
        mBtLabel = null;
        mLastState = null;
        mGeometryLogged = false;
    }

    private Labels.Caption makeLabel(int textGravity, int maxChars) {
        Labels.Caption tv = Labels.makeLabel(this, maxChars);
        tv.setGravity(textGravity | Gravity.CENTER_VERTICAL);
        return tv;
    }

    private void refresh() {
        if (mRoot == null) {
            return;
        }
        String volt = Labels.voltage(this);
        String vol = Labels.volume(this);
        String ssidRaw = Labels.ssid(this);
        String btRaw = BluetoothNames.connectedName(this);
        String ssid = Labels.elide(mWifiLabel, ssidRaw);
        String btName = Labels.elide(mBtLabel, btRaw);
        // volt/vol are only logged: those two captions are painted by SystemUI's
        // own battery / volume cells, this app does not draw them.
        String state = volt + "|" + vol + "|" + ssid + "|" + btName;
        if (!TextUtils.equals(state, mLastState)) {
            mLastState = state;
            Log.i(TAG, "labels: volt=" + volt + " vol=" + vol
                    + " ssid=" + ssid + " bt=" + btName
                    + " (raw ssid=" + ssidRaw + " bt=" + btRaw + ")");
        }
        setLabel(mWifiLabel, ssid);
        setLabel(mBtLabel, btName);
        if (!mGeometryLogged) {
            mGeometryLogged = true;
            mRoot.post(new Runnable() {
                @Override
                public void run() {
                    Log.i(TAG, "root " + mRoot.getWidth() + "x" + mRoot.getHeight()
                            + " ssid " + Labels.cell(mWifiLabel) + " bt " + Labels.cell(mBtLabel)
                            + " blacklist=" + iconBlacklist()
                            + " adapter=" + (BluetoothRune.adapterOn(BarLabelsService.this)
                                ? "on" : "off"));
                }
            });
        }
    }

    /**
     * The secure setting that hides framework status icons, or "" when unset.
     * Logged once, next to the adapter state: while bluetooth is off
     * {@link BluetoothRune} keeps "bluetooth" in that list, so the bar loses the
     * rune the vendor bar draws for an adapter that is not even on.
     */
    private String iconBlacklist() {
        try {
            String value = Settings.Secure.getString(getContentResolver(),
                    "icon_blacklist");
            return value == null ? "" : value;
        } catch (Throwable t) {
            return "?";
        }
    }

    // ------------------------------------------------------------------ labels

    private void setLabel(final TextView tv, final String text) {
        if (tv == null) {
            return;
        }
        if (TextUtils.isEmpty(text)) {
            if (tv.getVisibility() != View.GONE) {
                tv.animate().cancel();
                tv.animate().alpha(0f).setDuration(120).withEndAction(new Runnable() {
                    @Override
                    public void run() {
                        tv.setText("");
                        tv.setVisibility(View.GONE);
                    }
                }).start();
            }
            return;
        }
        if (tv.getVisibility() == View.VISIBLE && TextUtils.equals(tv.getText(), text)) {
            return;
        }
        if (tv.getVisibility() != View.VISIBLE) {
            tv.setText(text);
            tv.setAlpha(0f);
            tv.setScaleX(0.92f);
            tv.setScaleY(0.92f);
            tv.setVisibility(View.VISIBLE);
            tv.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(180).start();
            return;
        }
        tv.animate().cancel();
        tv.animate().alpha(0f).scaleX(0.92f).scaleY(0.92f).setDuration(90).withEndAction(new Runnable() {
            @Override
            public void run() {
                tv.setText(text);
                tv.animate().alpha(1f).scaleX(1f).scaleY(1f).setDuration(180).start();
            }
        }).start();
    }

}
