package com.astra.systemui.motion;

import android.animation.Animator;
import android.animation.ValueAnimator;
import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.content.res.ColorStateList;
import android.graphics.Typeface;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Handler;
import android.os.Looper;
import android.provider.Settings;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.MotionEvent;
import android.view.View;
import android.view.ViewGroup;
import android.view.ViewPropertyAnimator;
import android.view.animation.PathInterpolator;
import android.widget.FrameLayout;
import android.widget.ImageView;
import android.widget.TextView;

import java.util.List;

import de.robv.android.xposed.IXposedHookLoadPackage;
import de.robv.android.xposed.XC_MethodHook;
import de.robv.android.xposed.XposedBridge;
import de.robv.android.xposed.XposedHelpers;
import de.robv.android.xposed.callbacks.XC_LoadPackage;

public class SystemUIMotionHook implements IXposedHookLoadPackage {

    private static final String SYSUI_PKG = "com.android.systemui";
    private static final int SLOT_DP = 64;
    private static final int EDGE_DP = 8;
    private static final int RIGHT_PAD_DP = 68;
    private static final int WIFI_INK_HALF_PX = 9;
    private static final int BT_INK_HALF_PX = 7;
    private static final int CAPTION_GAP_PX = 6;
    private static final int TAG_ATTACHED = 0x7f0a9999;
    private static final int TAG_TILE_STATE = 0x7f0a999a;
    private static final int TAG_TILE_ANIM = 0x7f0a999b;

    private static final int COLOR_NEON_RED = 0xFFFF0000;

    private static final int[] BT_PROFILES = {
            BluetoothProfile.HEADSET,
            BluetoothProfile.A2DP,
            19, // HID_DEVICE
            BluetoothProfile.GATT,
            BluetoothProfile.GATT_SERVER,
            11, // A2DP_SINK
            16, // HEADSET_CLIENT
            5   // PAN
    };

    private static final PathInterpolator EASE_OUT = new PathInterpolator(0.22f, 1f, 0.36f, 1f);

    private String lastLoggedState = "";
    private boolean qsClosingAnim = false;
    private long lastOpenAnimAt = 0L;
    private View trackedQs = null;

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) throws Throwable {
        if (!SYSUI_PKG.equals(lpparam.packageName)) return;
        XposedBridge.log("AstraSystemUIMotion: hooking com.android.systemui");

        hookStatusBarLabels(lpparam.classLoader);
        hookQuickSettingsMotion(lpparam.classLoader);
        hookQsTileColorAndProfile(lpparam.classLoader);
    }

    private void hookStatusBarLabels(ClassLoader cl) {
        try {
            Class<?> phoneBarCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.PhoneStatusBarView", cl);
            XposedBridge.hookAllMethods(phoneBarCls, "onFinishInflate", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        attachLabelsToBar((ViewGroup) param.thisObject);
                    } catch (Throwable t) {
                        XposedBridge.log("AstraSystemUIMotion attachLabels err: " + t);
                    }
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion hookStatusBarLabels err: " + t);
        }
    }

    private void attachLabelsToBar(final ViewGroup bar) {
        if ("attached".equals(bar.getTag(TAG_ATTACHED))) return;
        bar.setTag(TAG_ATTACHED, "attached");
        final Context ctx = bar.getContext();
        float density = ctx.getResources().getDisplayMetrics().density;
        int widthPx = ctx.getResources().getDisplayMetrics().widthPixels;
        int edge = Math.round(EDGE_DP * density);
        // Align left/right status bar contents flush to edges (8dp)
        try {
            int contentsId = ctx.getResources().getIdentifier("status_bar_contents", "id", SYSUI_PKG);
            View contents = contentsId != 0 ? bar.findViewById(contentsId) : null;
            if (contents != null) {
                contents.setPadding(edge, contents.getPaddingTop(), edge, contents.getPaddingBottom());
            }
        } catch (Throwable ignored) {
        }
        int slot = Math.round(SLOT_DP * density);
        int rightPad = Math.round(RIGHT_PAD_DP * density);
        int wifiC = widthPx - edge - rightPad - slot / 2;
        int btC = wifiC - slot;

        final FrameLayout overlay = new FrameLayout(ctx);
        final TextView btLabel = makeCaption(ctx);
        final TextView wifiLabel = makeCaption(ctx);

        int btLeft = btC + BT_INK_HALF_PX + CAPTION_GAP_PX;
        int btRight = wifiC - WIFI_INK_HALF_PX - CAPTION_GAP_PX;
        addCaption(overlay, btLabel, btLeft, Math.max(8, btRight - btLeft));

        int ssidLeft = wifiC + WIFI_INK_HALF_PX + CAPTION_GAP_PX;
        addCaption(overlay, wifiLabel, ssidLeft, Math.max(8, widthPx - edge - ssidLeft));

        bar.getOverlay().add(overlay);
        layoutOverlay(bar, overlay);

        bar.addOnLayoutChangeListener(new View.OnLayoutChangeListener() {
            @Override
            public void onLayoutChange(View v, int l, int t, int r, int b,
                                       int ol, int ot, int or, int ob) {
                layoutOverlay(bar, overlay);
            }
        });

        final Handler handler = new Handler(Looper.getMainLooper());
        final Runnable updateTask = new Runnable() {
            @Override
            public void run() {
                if (!bar.isAttachedToWindow()) {
                    handler.postDelayed(this, 1500L);
                    return;
                }
                String ssid = readSsid(ctx);
                String bt = readBtName(ctx);
                String st = ssid + "|" + bt + "|" + bar.getWidth() + "x" + bar.getHeight();
                if (!st.equals(lastLoggedState)) {
                    lastLoggedState = st;
                    XposedBridge.log("AstraSystemUIMotion labels: " + st);
                }
                setCaption(wifiLabel, ssid, 7);
                setCaption(btLabel, bt, 5);
                layoutOverlay(bar, overlay);
                handler.postDelayed(this, 1500L);
            }
        };

        try {
            IntentFilter filter = new IntentFilter();
            filter.addAction(WifiManager.NETWORK_STATE_CHANGED_ACTION);
            filter.addAction(WifiManager.WIFI_STATE_CHANGED_ACTION);
            filter.addAction(BluetoothDevice.ACTION_ACL_CONNECTED);
            filter.addAction(BluetoothDevice.ACTION_ACL_DISCONNECTED);
            filter.addAction(BluetoothAdapter.ACTION_STATE_CHANGED);
            ctx.registerReceiver(new BroadcastReceiver() {
                @Override
                public void onReceive(Context context, Intent intent) {
                    handler.removeCallbacks(updateTask);
                    handler.post(updateTask);
                }
            }, filter);
        } catch (Throwable ignored) {
        }
        handler.post(updateTask);
    }

    private void layoutOverlay(ViewGroup bar, FrameLayout overlay) {
        int w = bar.getWidth();
        if (w <= 0) {
            w = bar.getResources().getDisplayMetrics().widthPixels;
        }
        int h = Math.round(65f * bar.getResources().getDisplayMetrics().density);
        overlay.measure(
                View.MeasureSpec.makeMeasureSpec(w, View.MeasureSpec.EXACTLY),
                View.MeasureSpec.makeMeasureSpec(h, View.MeasureSpec.EXACTLY));
        overlay.layout(0, 0, w, h);
    }

    private TextView makeCaption(Context ctx) {
        TextView tv = new TextView(ctx);
        tv.setTextColor(0xFFFFFFFF);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_DIP, 12f);
        tv.setTypeface(Typeface.DEFAULT_BOLD);
        tv.setSingleLine(true);
        tv.setEllipsize(TextUtils.TruncateAt.END);
        tv.setVisibility(View.GONE);
        return tv;
    }

    private void addCaption(FrameLayout root, TextView tv, int leftPx, int widthPx) {
        FrameLayout.LayoutParams lp = new FrameLayout.LayoutParams(
                widthPx, FrameLayout.LayoutParams.WRAP_CONTENT);
        lp.gravity = Gravity.START | Gravity.CENTER_VERTICAL;
        lp.leftMargin = leftPx;
        root.addView(tv, lp);
    }

    private void setCaption(TextView tv, String text, int maxChars) {
        if (TextUtils.isEmpty(text)) {
            if (tv.getVisibility() != View.GONE) tv.setVisibility(View.GONE);
            return;
        }
        String out = text.length() > maxChars ? text.substring(0, maxChars - 1) + "\u2026" : text;
        if (!out.equals(tv.getText().toString())) tv.setText(out);
        if (tv.getVisibility() != View.VISIBLE) tv.setVisibility(View.VISIBLE);
    }

    private String readSsid(Context ctx) {
        try {
            WifiManager wm = (WifiManager) ctx.getApplicationContext().getSystemService(Context.WIFI_SERVICE);
            if (wm == null || !wm.isWifiEnabled()) return "";
            WifiInfo info = wm.getConnectionInfo();
            if (info == null) return "";
            String ssid = info.getSSID();
            if (ssid == null || "<unknown ssid>".equals(ssid)) return "";
            if (ssid.startsWith("\"") && ssid.endsWith("\"") && ssid.length() >= 2) {
                ssid = ssid.substring(1, ssid.length() - 1);
            }
            return ssid;
        } catch (Throwable t) {
            return "";
        }
    }

    private String readBtName(Context ctx) {
        try {
            BluetoothManager bm = (BluetoothManager) ctx.getSystemService(Context.BLUETOOTH_SERVICE);
            if (bm == null) return "";
            BluetoothAdapter adapter = bm.getAdapter();
            if (adapter == null || !adapter.isEnabled()) return "";
            for (int profile : BT_PROFILES) {
                try {
                    List<BluetoothDevice> devs = bm.getConnectedDevices(profile);
                    if (devs != null) {
                        for (BluetoothDevice d : devs) {
                            if (d != null && !TextUtils.isEmpty(d.getName())) return d.getName();
                        }
                    }
                } catch (Throwable ignored) {
                }
            }
        } catch (Throwable ignored) {
        }
        return "";
    }

    private void hookQuickSettingsMotion(ClassLoader cl) {
        try {
            Class<?> qsCls = XposedHelpers.findClass(
                    "com.android.systemui.qs.QSContainerImpl", cl);
            XposedBridge.hookAllMethods(qsCls, "onFinishInflate", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    trackedQs = (View) param.thisObject;
                    XposedBridge.log("AstraSystemUIMotion: QSContainerImpl ready");
                }
            });

            Class<?> npvCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.NotificationPanelView", cl);

            XposedBridge.hookAllMethods(npvCls, "onFinishInflate", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    XposedBridge.log("AstraSystemUIMotion: NotificationPanelView.onFinishInflate");
                }
            });

            XposedBridge.hookAllMethods(npvCls, "expandWithQs", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    slideOpenQs((View) param.thisObject);
                }
            });

            XposedBridge.hookAllMethods(npvCls, "setQsExpanded", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    if (param.args != null && param.args.length > 0 && Boolean.TRUE.equals(param.args[0])) {
                        slideOpenQs((View) param.thisObject);
                    }
                }
            });

            XposedBridge.hookAllMethods(npvCls, "flingSettings", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    if (param.args != null && param.args.length >= 2 && param.args[1] instanceof Integer) {
                        int type = (Integer) param.args[1];
                        if (type == 0) {
                            slideOpenQs((View) param.thisObject);
                        }
                    }
                }
            });

            Class<?> sbCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.StatusBar", cl);
            XposedBridge.hookAllMethods(sbCls, "animateExpandSettingsPanel", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    slideOpenQs(trackedQs);
                }
            });
            XposedBridge.hookAllMethods(sbCls, "animateExpandNotificationsPanel", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    slideOpenQs(trackedQs);
                }
            });

            Class<?> panelCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.PanelView", cl);
            XposedBridge.hookAllMethods(panelCls, "collapse", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(final MethodHookParam param) {
                    final View target = trackedQs != null ? trackedQs : (View) param.thisObject;
                    if (qsClosingAnim || !target.isShown()) return;
                    qsClosingAnim = true;
                    param.setResult(null);
                    target.animate().cancel();
                    target.setLayerType(View.LAYER_TYPE_HARDWARE, null);
                    float dist = target.getHeight() > 100 ? -target.getHeight() : -720f;
                    target.animate()
                            .translationY(dist)
                            .setDuration(420L)
                            .setInterpolator(new PathInterpolator(0.4f, 0f, 0.2f, 1f))
                            .withEndAction(new Runnable() {
                                @Override
                                public void run() {
                                    target.setTranslationY(0f);
                                    target.setLayerType(View.LAYER_TYPE_NONE, null);
                                    try {
                                        XposedBridge.invokeOriginalMethod(param.method, param.thisObject, param.args);
                                    } catch (Throwable ignored) {
                                    }
                                    qsClosingAnim = false;
                                }
                            })
                            .start();
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion QS motion err: " + t);
        }
    }

    private void slideOpenQs(final View fallbackView) {
        final View target = trackedQs != null ? trackedQs : fallbackView;
        if (target == null) return;
        long now = android.os.SystemClock.uptimeMillis();
        if (now - lastOpenAnimAt < 250L) return;
        lastOpenAnimAt = now;
        qsClosingAnim = false;
        target.animate().cancel();
        float h = target.getHeight() > 100 ? target.getHeight() : 720f;
        target.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        target.setTranslationY(-h * 0.75f);
        target.animate()
                .translationY(0f)
                .setDuration(520L)
                .setInterpolator(EASE_OUT)
                .withEndAction(new Runnable() {
                    @Override
                    public void run() {
                        target.setLayerType(View.LAYER_TYPE_NONE, null);
                    }
                })
                .start();
    }

    private void hookQsTileColorAndProfile(ClassLoader cl) {
        try {
            Class<?> tileCls = XposedHelpers.findClass(
                    "com.android.systemui.qs.tileimpl.QSTileBaseView", cl);

            XposedBridge.hookAllMethods(tileCls, "handleStateChanged", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    try {
                        if (param.args == null || param.args.length == 0 || param.args[0] == null) return;
                        Object stateObj = param.args[0];
                        View tile = (View) param.thisObject;
                        // Ensure active circle color is pure neon red
                        try {
                            XposedHelpers.setIntField(tile, "mColorActive", COLOR_NEON_RED);
                        } catch (Throwable ignored) {
                        }
                        CharSequence label = (CharSequence) XposedHelpers.getObjectField(stateObj, "label");
                        if (label != null && label.toString().toLowerCase().contains("profile")) {
                            Context ctx = tile.getContext();
                            boolean linked = false;
                            try {
                                linked = Settings.Global.getInt(ctx.getContentResolver(), "qf_profile_connected", 0) == 1;
                            } catch (Throwable ignored) {
                            }
                            if (!linked && !TextUtils.isEmpty(readBtName(ctx))) {
                                linked = true;
                            }
                            if (!linked) {
                                XposedHelpers.setIntField(stateObj, "state", 1);
                            }
                        }
                    } catch (Throwable ignored) {
                    }
                }

                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        if (param.args == null || param.args.length == 0 || param.args[0] == null) return;
                        final View tile = (View) param.thisObject;
                        int newState = XposedHelpers.getIntField(param.args[0], "state");
                        Object prevObj = tile.getTag(TAG_TILE_STATE);
                        int prevState = prevObj instanceof Integer ? (Integer) prevObj : -1;
                        tile.setTag(TAG_TILE_STATE, newState);

                        if (prevState != -1 && newState != prevState) {
                            animateTileColorTransition(tile, prevState, newState);
                        }
                    } catch (Throwable ignored) {
                    }
                }
            });

            XposedBridge.hookAllMethods(tileCls, "onTouchEvent", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        if (param.args != null && param.args.length > 0 && param.args[0] instanceof MotionEvent) {
                            MotionEvent ev = (MotionEvent) param.args[0];
                            View tile = (View) param.thisObject;
                            if (ev.getActionMasked() == MotionEvent.ACTION_DOWN) {
                                tile.animate().cancel();
                                tile.animate().scaleX(0.92f).scaleY(0.92f).setDuration(90L).start();
                            } else if (ev.getActionMasked() == MotionEvent.ACTION_UP
                                    || ev.getActionMasked() == MotionEvent.ACTION_CANCEL) {
                                tile.animate().cancel();
                                tile.animate().scaleX(1f).scaleY(1f).setDuration(240L)
                                        .setInterpolator(EASE_OUT).start();
                            }
                        }
                    } catch (Throwable ignored) {
                    }
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion QSTileBaseView err: " + t);
        }
    }

    private void animateTileColorTransition(final View tile, int fromState, int toState) {
        try {
            Object oldAnim = tile.getTag(TAG_TILE_ANIM);
            if (oldAnim instanceof ValueAnimator) {
                ((ValueAnimator) oldAnim).cancel();
            }
            final ImageView bg = (ImageView) XposedHelpers.getObjectField(tile, "mBg");
            if (bg == null) return;

            int inactiveColor = XposedHelpers.getIntField(tile, "mColorInactive");
            int activeColor = COLOR_NEON_RED;
            int fromColor = (fromState == 2) ? activeColor : inactiveColor;
            int toColor = (toState == 2) ? activeColor : inactiveColor;

            ValueAnimator anim = ValueAnimator.ofArgb(fromColor, toColor);
            anim.setDuration(toState == 2 ? 320L : 260L);
            anim.setInterpolator(EASE_OUT);
            anim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                @Override
                public void onAnimationUpdate(ValueAnimator va) {
                    int c = (Integer) va.getAnimatedValue();
                    bg.setImageTintList(ColorStateList.valueOf(c));
                }
            });
            tile.setTag(TAG_TILE_ANIM, anim);
            anim.start();

            if (toState == 2) {
                Object frameObj = XposedHelpers.getObjectField(tile, "mIconFrame");
                if (frameObj instanceof View) {
                    final View frame = (View) frameObj;
                    frame.animate().cancel();
                    frame.setScaleX(0.88f);
                    frame.setScaleY(0.88f);
                    frame.animate().scaleX(1f).scaleY(1f).setDuration(300L)
                            .setInterpolator(EASE_OUT).start();
                }
            }
        } catch (Throwable ignored) {
        }
    }
}
