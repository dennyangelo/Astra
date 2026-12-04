package com.qf.barlabels;

import android.accessibilityservice.AccessibilityService;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.PixelFormat;
import android.graphics.Rect;
import android.os.Handler;
import android.os.Looper;
import android.os.SystemClock;
import android.text.TextUtils;
import android.util.Log;
import android.view.Gravity;
import android.view.View;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;
import android.view.accessibility.AccessibilityWindowInfo;
import android.widget.FrameLayout;
import android.widget.TextView;

import java.util.List;

/**
 * Draws the two captions SystemUI cannot fill in - the Wi-Fi SSID and the
 * bluetooth device name - <em>in the status bar row itself</em>, directly right
 * of their own glyph.
 *
 * <pre>
 *   12.5V [battery]   2 [speaker]       12:46        [bt] JBL  [wifi] LeeuwenLAN
 *   ^ vendor cells, in the bar            ^ this service, same row, same 12px
 * </pre>
 *
 * <h3>Why an accessibility overlay</h3>
 *
 * The status bar window paints an opaque fill over its whole 65px and sits at a
 * layer above every window a normal app may add: type 2006 / 2010 / 2005 are
 * refused for an app on this ROM and APPLICATION_OVERLAY (2038) is placed
 * <em>below</em> the bar, which is why the captions used to live in a 20px strip
 * under the bar ({@link BarLabelsService}).  An accessibility service may add a
 * window of type {@code TYPE_ACCESSIBILITY_OVERLAY} (2032), and those are
 * stacked above the status bar: with one, the captions can share the icon row
 * with the glyphs instead of hanging underneath them.
 *
 * <p>The window itself is fully transparent (no fill at all - the bar keeps its
 * own near-black strip) and NOT_TOUCHABLE, so the bar stays usable and looks
 * unchanged; only the two captions are added.
 *
 * <p>Layout is the bar's own grid, in dp (= px at density 160 on this unit):
 *
 * <pre>
 *   status_bar_icon_size 64dp  -> pitch of the two right-hand cells
 *   right cluster ............ end-aligned, 64dp spacer, 18dp contents padding
 *   -> bt cell 558..622 (rune ink centre 590), wifi cell 622..686 (centre 654)
 *   caption = 6px right of the glyph ink, 12px: bt name 36px wide ("JBL…"),
 *   SSID 81px wide ("LeeuwenLAN")
 * </pre>
 *
 * <p>{@link BarLabelsService} keeps running as the process anchor (and as the
 * fallback: while this service is not enabled, it draws the strip under the
 * bar).  {@link Labels#barOverlayUp} is what tells it to stand down.
 */
public class BarLabelsA11y extends AccessibilityService {

    private static final String TAG = Labels.TAG;

    // ---------------------------------------------------------------- geometry

    /** status_bar_height of the bar window (dp): the row this overlay covers. */
    private static final int BAR_HEIGHT_DP = 65;
    /** status_bar_icon_size: the pitch of one status icon cell (dp). */
    private static final int SLOT_DP = 64;
    /** status_bar_contents paddingStart / paddingEnd (dp). */
    private static final int EDGE_DP = 18;
    /**
     * status_bar.xml: spacer at the tail of the right cluster (dp).  It is what
     * hands the SSID its room - 64dp puts the wifi ink centre on x=654 and leaves
     * 81px between the wifi ink and the bar's end padding, i.e. enough for a whole
     * "LeeuwenLAN" instead of a five character stub.
     */
    private static final int RIGHT_PAD_DP = 64;
    /**
     * Half widths of the glyph ink (px), measured on the unit: the wifi arcs are
     * 16-18px wide (ink 646..661 around its centre 654), the framework bluetooth
     * rune 14px (ink 583..596 around its centre 590).  A caption is anchored to
     * the edge of its glyph's *ink*, not to the cell it lives in, so that the gap
     * between a glyph and its caption is the same for both icons.
     */
    private static final int WIFI_INK_HALF_PX = 9;
    private static final int BT_INK_HALF_PX = 7;
    /** Gap between a caption and the ink of its glyph (px) - equal for both. */
    private static final int CAPTION_GAP_PX = 6;
    /** Fast poll while hidden/transient so the label never lags behind the bar. */
    private static final long POLL_MS = 60L;
    private static final long REFRESH_MIN_INTERVAL_MS = 0L;

    private final Handler mHandler = new Handler(Looper.getMainLooper());
    private WindowManager mWm;
    private FrameLayout mRoot;
    private FrameLayout mContent;
    private View mInsetProbe;
    private Labels.Caption mWifiLabel;
    private Labels.Caption mBtLabel;
    private float mBarHeightPx;
    private volatile boolean mInsetsBarVisible;
    /** uptimeMillis of the last window check (see REFRESH_MIN_INTERVAL_MS). */
    private long mLastRefreshAt;
    /** last written caption set ("ssid|bt"), logged only when it changes. */
    private String mLastState;
    /** one-shot guard so the laid out geometry is logged only once. */
    private boolean mGeometryLogged;

    private final Runnable mTick = new Runnable() {
        @Override
        public void run() {
            if (mRoot == null && !Labels.barOverlayUp) {
                attach();
            }
            refresh();
            mHandler.postDelayed(this, POLL_MS);
        }
    };

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        Labels.note(this, "a11y: service connected");
        registerBtReceiver();
        mHandler.removeCallbacks(mTick);
        mHandler.post(mTick);
    }

    /**
     * Connecting or disconnecting a bluetooth device does not always change the
     * window list, and the polled bluetooth lookup runs only every fifth tick (~7s),
     * so without this the name could lag noticeably behind the rune.  The ACL
     * broadcasts make the caption update on the same frame.
     */
    private void registerBtReceiver() {
        if (mBtRegistered) {
            return;
        }
        IntentFilter filter = new IntentFilter();
        filter.addAction(BluetoothDevice.ACTION_ACL_CONNECTED);
        filter.addAction(BluetoothDevice.ACTION_ACL_DISCONNECTED);
        filter.addAction(BluetoothAdapter.ACTION_STATE_CHANGED);
        try {
            registerReceiver(mBtReceiver, filter);
            mBtRegistered = true;
        } catch (Throwable t) {
            Log.w(TAG, "bt receiver not registered: " + t);
        }
    }

    private final BroadcastReceiver mBtReceiver = new BroadcastReceiver() {
        @Override
        public void onReceive(Context context, Intent intent) {
            mBtDirty = true;
            mHandler.removeCallbacks(mRefreshNow);
            mHandler.post(mRefreshNow);
        }
    };

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // Window changes are the fastest signal that the notification shade opened
        // or closed; the poll alone would leave the captions on top of the QS
        // header for a moment.  Nothing of the event content is used, only its
        // type.  Checked on the leading edge (see REFRESH_MIN_INTERVAL_MS): the
        // panel has to be noticed *before* it paints, not after its animation.
        if (event == null || mRoot == null) {
            return;
        }
        int type = event.getEventType();
        if (type != AccessibilityEvent.TYPE_WINDOWS_CHANGED
                && type != AccessibilityEvent.TYPE_WINDOW_STATE_CHANGED) {
            return;
        }
        long now = SystemClock.uptimeMillis();
        long since = now - mLastRefreshAt;
        mHandler.removeCallbacks(mRefreshNow);
        if (since >= REFRESH_MIN_INTERVAL_MS) {
            mHandler.post(mRefreshNow);
        } else {
            mHandler.postDelayed(mRefreshNow, REFRESH_MIN_INTERVAL_MS - since);
        }
    }

    /** window check, run on the leading edge of a burst (see onAccessibilityEvent) */
    private final Runnable mRefreshNow = new Runnable() {
        @Override
        public void run() {
            mLastRefreshAt = SystemClock.uptimeMillis();
            refresh();
        }
    };

    @Override
    public void onInterrupt() {
        // nothing to interrupt
    }

    @Override
    public boolean onUnbind(Intent intent) {
        mHandler.removeCallbacksAndMessages(null);
        detach();
        return super.onUnbind(intent);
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
        WindowManager wm = (WindowManager) getSystemService(WINDOW_SERVICE);
        if (wm == null) {
            return;
        }
        float density = getResources().getDisplayMetrics().density;
        FrameLayout root = buildRoot(density);
        WindowManager.LayoutParams lp = windowParams(density);
        try {
            wm.addView(root, lp);
            mWm = wm;
            mRoot = root;
            attachInsetProbe(wm);
            Labels.barOverlayUp = true;
            Labels.note(this, "bar overlay attached (type " + lp.type + ", "
                    + lp.width + "x" + lp.height + ")");
        } catch (Throwable t) {
            // not enabled / refused: com.qf.barlabels then keeps drawing the
            // strip under the bar through BarLabelsService
            Labels.note(this, "bar overlay REJECTED: " + t);
            Labels.barOverlayUp = false;
            mWifiLabel = null;
            mBtLabel = null;
        }
    }

    /**
     * The caption strip of the icon row.  No background: the bar paints its own
     * fill and this window lies on top of the glyphs, so a fill here would hide
     * them.
     */
    private FrameLayout buildRoot(float density) {
        FrameLayout root = new FrameLayout(this);
        FrameLayout content = new FrameLayout(this);
        mBarHeightPx = BAR_HEIGHT_DP * density;
        content.setTranslationY(-mBarHeightPx);
        content.setAlpha(0f);
        mContent = content;
        root.addView(content, new FrameLayout.LayoutParams(
                FrameLayout.LayoutParams.MATCH_PARENT,
                FrameLayout.LayoutParams.MATCH_PARENT));

        int widthPx = getResources().getDisplayMetrics().widthPixels;
        int edge = Math.round(EDGE_DP * density);
        int slot = Math.round(SLOT_DP * density);
        int rightPad = Math.round(RIGHT_PAD_DP * density);

        // the wifi glyph is the last status icon of the bar; the bluetooth rune
        // takes the 64dp cell before it (622..686 and 558..622 at 768px)
        int wifiC = widthPx - edge - rightPad - slot / 2;              // 654
        int btC = wifiC - slot;                                        // 590

        mWifiLabel = Labels.makeLabel(this, Labels.SSID_MAX_CHARS);
        mBtLabel = Labels.makeLabel(this, Labels.BT_MAX_CHARS);

        // bluetooth device name: right of the rune's ink, up to the wifi ink
        int btLeft = btC + BT_INK_HALF_PX + CAPTION_GAP_PX;            // 603
        int btRight = wifiC - WIFI_INK_HALF_PX - CAPTION_GAP_PX;       // 639
        addCaption(content, mBtLabel, btLeft, btRight - btLeft);

        // SSID: right of the wifi ink, up to the bar's 18dp end padding -
        // 669..750, i.e. 81px, enough for a whole "LeeuwenLAN" at 12px
        int ssidLeft = wifiC + WIFI_INK_HALF_PX + CAPTION_GAP_PX;      // 669
        addCaption(content, mWifiLabel, ssidLeft, widthPx - edge - ssidLeft);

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

    private WindowManager.LayoutParams windowParams(float density) {
        WindowManager.LayoutParams lp = new WindowManager.LayoutParams();
        lp.type = WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY;
        lp.format = PixelFormat.TRANSLUCENT;
        lp.gravity = Gravity.TOP | Gravity.START;
        lp.width = getResources().getDisplayMetrics().widthPixels;
        lp.height = Math.round(BAR_HEIGHT_DP * density);
        lp.x = 0;
        lp.y = 0;
        lp.flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS;
        lp.setTitle("QF BarLabels bar");
        return lp;
    }

    private void detach() {
        Labels.barOverlayUp = false;
        if (mBtRegistered) {
            try {
                unregisterReceiver(mBtReceiver);
            } catch (Throwable t) {
                Log.w(TAG, "bt receiver unregister failed: " + t);
            }
            mBtRegistered = false;
        }
        if (mInsetProbe != null && mWm != null) {
            try {
                mWm.removeViewImmediate(mInsetProbe);
            } catch (Throwable ignored) {
            }
        }
        mInsetProbe = null;
        if (mRoot != null && mWm != null) {
            try {
                mWm.removeViewImmediate(mRoot);
            } catch (Throwable t) {
                Log.w(TAG, "bar overlay detach failed: " + t);
            }
        }
        mRoot = null;
        mContent = null;
        mWifiLabel = null;
        mBtLabel = null;
        mLastState = null;
        mLastBt = null;
        mGeometryLogged = false;
        mShadeOpen = false;
    }

    /**
     * True when the notification shade / quick settings panel is pulled down.
     *
     * <p>The captions live in a window that is above <em>every</em> SystemUI
     * window, the panel included, so without this check "Leeuw…" would be painted
     * on top of the QS header (it lands exactly on the gear there).  The shade is
     * a system window that starts at the top of the screen and reaches far below
     * the 65px bar; the bar itself - also a system window - stops at 65 and the
     * navigation bar does not start at the top, so nothing else matches.
     */
    private void attachInsetProbe(WindowManager wm) {
        View probe = new View(this);
        probe.setSystemUiVisibility(
                View.SYSTEM_UI_FLAG_LAYOUT_STABLE | View.SYSTEM_UI_FLAG_LAYOUT_FULLSCREEN);
        probe.setOnApplyWindowInsetsListener(new View.OnApplyWindowInsetsListener() {
            @Override
            public android.view.WindowInsets onApplyWindowInsets(View v, android.view.WindowInsets insets) {
                boolean vis = insets.getSystemWindowInsetTop() > 0;
                if (vis != mInsetsBarVisible) {
                    mInsetsBarVisible = vis;
                    Labels.note(BarLabelsA11y.this, "insets top=" + insets.getSystemWindowInsetTop() + " -> barVisible=" + vis);
                    mHandler.removeCallbacks(mRefreshNow);
                    mHandler.post(mRefreshNow);
                }
                return insets;
            }
        });
        WindowManager.LayoutParams plp = new WindowManager.LayoutParams();
        plp.type = WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY;
        plp.format = PixelFormat.TRANSPARENT;
        plp.gravity = Gravity.TOP | Gravity.START;
        plp.width = 1;
        plp.height = WindowManager.LayoutParams.MATCH_PARENT;
        plp.flags = WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE;
        plp.setTitle("QF BarLabels probe");
        try {
            wm.addView(probe, plp);
            mInsetProbe = probe;
        } catch (Throwable t) {
            Labels.note(this, "probe attach failed: " + t);
        }
    }

    private boolean isBarVisibleAndNoShade() {
        if (!mInsetsBarVisible) {
            return false;
        }
        List<AccessibilityWindowInfo> windows;
        try {
            windows = getWindows();
        } catch (Throwable t) {
            Labels.note(this, "getWindows failed: " + t);
            return false;
        }
        if (windows == null) {
            return false;
        }
        int barBottom = Math.round(BAR_HEIGHT_DP * getResources().getDisplayMetrics().density);
        Rect bounds = new Rect();
        for (int i = 0; i < windows.size(); i++) {
            AccessibilityWindowInfo info = windows.get(i);
            if (info == null || info.getType() != AccessibilityWindowInfo.TYPE_SYSTEM) {
                continue;
            }
            info.getBoundsInScreen(bounds);
            if (bounds.top <= 0 && bounds.bottom > barBottom * 2) {
                return false;
            }
        }
        return true;
    }

    // ----------------------------------------------------------------- labels

    /** tick counter: the bluetooth name is looked up only every 5th tick. */
    private int mTicks;
    /** cached bluetooth caption */
    private String mLastBt;
    /** set by an ACL broadcast: re-read the bluetooth name on the next refresh */
    private boolean mBtDirty;
    /** true while mBtReceiver is registered */
    private boolean mBtRegistered;
    /** last seen state of the notification shade (see isShadeOpen) */
    private boolean mShadeOpen;
    /** signature of the last window list written to the log (see isShadeOpen) */
    private String mWindowsSig;

    private boolean mBarShown;

    private void refresh() {
        if (mRoot == null || mContent == null) {
            return;
        }
        BluetoothRune.sync(this, BluetoothRune.adapterOn(this));
        boolean showBar = isBarVisibleAndNoShade();
        if (showBar != mBarShown) {
            mBarShown = showBar;
            mContent.animate().cancel();
            if (showBar) {
                if (mContent.getTranslationY() < -mBarHeightPx * 0.65f) {
                    mContent.setTranslationY(-mBarHeightPx * 0.65f);
                }
                mContent.animate()
                        .translationY(0f)
                        .alpha(1f)
                        .setDuration(180L)
                        .setInterpolator(new android.view.animation.PathInterpolator(0.22f, 1f, 0.36f, 1f))
                        .start();
            } else {
                mContent.animate()
                        .translationY(-mBarHeightPx)
                        .alpha(0f)
                        .setDuration(150L)
                        .setInterpolator(new android.view.animation.PathInterpolator(0.4f, 0f, 0.2f, 1f))
                        .start();
            }
        }
        if (mBtDirty || mTicks++ % 15 == 0) {
            mBtDirty = false;
            mLastBt = BluetoothNames.connectedName(this);
        }
        String ssidRaw = Labels.ssid(this);
        String btRaw = mLastBt;
        String ssid = Labels.elide(mWifiLabel, ssidRaw);
        String btName = Labels.elide(mBtLabel, btRaw);
        String state = ssid + "|" + btName;
        if (!TextUtils.equals(state, mLastState)) {
            mLastState = state;
            Labels.note(this, "bar labels: ssid=" + ssid + " bt=" + btName
                    + " (raw ssid=" + ssidRaw + " bt=" + btRaw + ")");
        }
        setLabel(mWifiLabel, ssid);
        setLabel(mBtLabel, btName);
        if (!mGeometryLogged) {
            mGeometryLogged = true;
            mRoot.post(new Runnable() {
                @Override
                public void run() {
                    if (mRoot == null) {
                        return;
                    }
                    Labels.note(BarLabelsA11y.this, "bar root " + mRoot.getWidth() + "x"
                            + mRoot.getHeight()
                            + " ssid " + Labels.cell(mWifiLabel)
                            + " bt " + Labels.cell(mBtLabel));
                }
            });
        }
    }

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
            tv.setVisibility(View.VISIBLE);
            tv.animate().alpha(1f).setDuration(180).start();
            return;
        }
        tv.setText(text);
    }
}
