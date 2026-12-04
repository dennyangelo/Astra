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
    private static final String NAVBAR_PKG = "com.qf.navigationbar";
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
    private boolean qsAnimOpenActive = false;
    private float lastPanelHeight = 0f;
    private View trackedQs = null;

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) throws Throwable {
        if (NAVBAR_PKG.equals(lpparam.packageName)) {
            XposedBridge.log("AstraSystemUIMotion: hooking com.qf.navigationbar");
            hookNavBarButtons();
            return;
        }
        if (!SYSUI_PKG.equals(lpparam.packageName)) return;
        XposedBridge.log("AstraSystemUIMotion: hooking com.android.systemui");

        hookStatusBarLabels(lpparam.classLoader);
        hookQuickSettingsMotion(lpparam.classLoader);
        hookQsTileColorAndProfile(lpparam.classLoader);
    }

    private void hookNavBarButtons() {
        try {
            XposedBridge.hookAllMethods(ViewGroup.class, "onAttachedToWindow", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        attachNavTouchRecursive((View) param.thisObject);
                    } catch (Throwable ignored) {
                    }
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion nav hook err: " + t);
        }
    }

    private void attachNavTouchRecursive(View v) {
        if (v == null) return;
        if (v.isClickable() && v.getTag(TAG_ATTACHED) == null) {
            v.setTag(TAG_ATTACHED, Boolean.TRUE);
            v.setOnTouchListener(new View.OnTouchListener() {
                @Override
                public boolean onTouch(View view, MotionEvent ev) {
                    int act = ev.getActionMasked();
                    if (act == MotionEvent.ACTION_DOWN) {
                        view.animate().cancel();
                        view.animate().scaleX(0.88f).scaleY(0.88f)
                                .setDuration(100L).setInterpolator(EASE_OUT).start();
                        sweepRedLight(view);
                    } else if (act == MotionEvent.ACTION_UP || act == MotionEvent.ACTION_CANCEL) {
                        view.animate().cancel();
                        view.animate().scaleX(1f).scaleY(1f)
                                .setDuration(240L).setInterpolator(EASE_OUT).start();
                    }
                    return false;
                }
            });
        }
        if (v instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) v;
            for (int i = 0; i < vg.getChildCount(); i++) {
                attachNavTouchRecursive(vg.getChildAt(i));
            }
        }
    }

    private void sweepRedLight(final View target) {
        if (target == null) return;
        final int w = target.getWidth();
        final int h = target.getHeight();
        if (w <= 0 || h <= 0) return;
        final android.graphics.drawable.GradientDrawable sweep = new android.graphics.drawable.GradientDrawable(
                android.graphics.drawable.GradientDrawable.Orientation.TL_BR,
                new int[]{0xCCFF0000, 0x55FF3333, 0x00FF0000});
        sweep.setCornerRadius(14f * target.getResources().getDisplayMetrics().density);
        sweep.setBounds(0, 0, w, h);
        target.getOverlay().add(sweep);
        ValueAnimator va = ValueAnimator.ofInt(220, 0);
        va.setDuration(320L);
        va.setInterpolator(EASE_OUT);
        va.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
            @Override
            public void onAnimationUpdate(ValueAnimator anim) {
                int a = (Integer) anim.getAnimatedValue();
                sweep.setAlpha(a);
                target.invalidate();
            }
        });
        va.addListener(new android.animation.AnimatorListenerAdapter() {
            @Override
            public void onAnimationEnd(Animator animation) {
                target.getOverlay().remove(sweep);
            }
        });
        va.start();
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
            // Replace "dark" with "hotspot" in QSTileHost
            Class<?> hostCls = XposedHelpers.findClass(
                    "com.android.systemui.qs.QSTileHost", cl);
            XposedBridge.hookAllMethods(hostCls, "loadTileSpecs", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        @SuppressWarnings("unchecked")
                        List<String> specs = (List<String>) param.getResult();
                        if (specs != null) {
                            for (int i = 0; i < specs.size(); i++) {
                                if ("dark".equals(specs.get(i))) {
                                    specs.set(i, "hotspot");
                                }
                            }
                        }
                    } catch (Throwable ignored) {
                    }
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion QSTileHost err: " + t);
        }

        try {
            Class<?> qsCls = XposedHelpers.findClass(
                    "com.android.systemui.qs.QSContainerImpl", cl);
            XposedBridge.hookAllMethods(qsCls, "onFinishInflate", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    trackedQs = (View) param.thisObject;
                    attachTouchScaleRecursive(trackedQs);
                    XposedBridge.log("AstraSystemUIMotion: QSContainerImpl ready");
                }
            });

            Class<?> panelCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.PanelView", cl);
            XposedBridge.hookAllMethods(panelCls, "setExpandedHeightInternal", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    if (param.args != null && param.args.length > 0 && param.args[0] instanceof Float) {
                        float h = (Float) param.args[0];
                        if (h <= 1f) {
                            qsAnimOpenActive = false;
                        } else if (!qsAnimOpenActive && lastPanelHeight <= 20f && h > 20f) {
                            qsAnimOpenActive = true;
                            slideOpenQs((View) param.thisObject);
                        }
                        lastPanelHeight = h;
                    }
                }
            });

            XposedBridge.hookAllMethods(panelCls, "createHeightAnimator", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        Object res = param.getResult();
                        if (res instanceof android.animation.ValueAnimator) {
                            android.animation.ValueAnimator anim = (android.animation.ValueAnimator) res;
                            anim.setDuration(420L);
                            anim.setInterpolator(EASE_OUT);
                            final View panel = (View) param.thisObject;
                            panel.setLayerType(View.LAYER_TYPE_HARDWARE, null);
                            if (trackedQs != null) trackedQs.setLayerType(View.LAYER_TYPE_HARDWARE, null);
                            anim.addListener(new android.animation.AnimatorListenerAdapter() {
                                @Override
                                public void onAnimationEnd(Animator animation) {
                                    panel.setLayerType(View.LAYER_TYPE_NONE, null);
                                    if (trackedQs != null) trackedQs.setLayerType(View.LAYER_TYPE_NONE, null);
                                }
                            });
                        }
                    } catch (Throwable ignored) {
                    }
                }
            });

            XposedBridge.hookAllMethods(panelCls, "expand", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    if (param.args != null && param.args.length > 0 && param.args[0] instanceof Boolean) {
                        param.args[0] = Boolean.TRUE;
                    }
                }
            });

            XposedBridge.hookAllMethods(panelCls, "collapse", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    if (param.args != null && param.args.length > 0 && param.args[0] instanceof Boolean) {
                        param.args[0] = Boolean.TRUE;
                    }
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion QS motion err: " + t);
        }
    }

    private void slideOpenQs(final View fallbackView) {
        final View target = trackedQs != null ? trackedQs : fallbackView;
        if (target == null) return;
        target.animate().cancel();
        float h = target.getHeight() > 100 ? target.getHeight() : 720f;
        target.setLayerType(View.LAYER_TYPE_HARDWARE, null);
        target.setTranslationY(-h * 0.72f);
        target.animate()
                .translationY(0f)
                .setDuration(420L)
                .setInterpolator(EASE_OUT)
                .withEndAction(new Runnable() {
                    @Override
                    public void run() {
                        target.setLayerType(View.LAYER_TYPE_NONE, null);
                    }
                })
                .start();
    }

    private void attachTouchScaleRecursive(View v) {
        if (v == null) return;
        if (v.isClickable() && v.getTag(TAG_ATTACHED) == null) {
            v.setTag(TAG_ATTACHED, Boolean.TRUE);
            v.setOnTouchListener(new View.OnTouchListener() {
                @Override
                public boolean onTouch(View view, MotionEvent ev) {
                    int act = ev.getActionMasked();
                    if (act == MotionEvent.ACTION_DOWN) {
                        view.animate().cancel();
                        view.animate().scaleX(0.93f).scaleY(0.93f)
                                .setDuration(110L).setInterpolator(EASE_OUT).start();
                    } else if (act == MotionEvent.ACTION_UP || act == MotionEvent.ACTION_CANCEL) {
                        view.animate().cancel();
                        view.animate().scaleX(1f).scaleY(1f)
                                .setDuration(260L).setInterpolator(EASE_OUT).start();
                    }
                    return false;
                }
            });
        }
        if (v instanceof ViewGroup) {
            ViewGroup vg = (ViewGroup) v;
            for (int i = 0; i < vg.getChildCount(); i++) {
                attachTouchScaleRecursive(vg.getChildAt(i));
            }
        }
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

    private void animateTileColorTransition(final View tile, final int fromState, final int toState) {
        tile.post(new Runnable() {
            @Override
            public void run() {
                try {
                    Object oldAnim = tile.getTag(TAG_TILE_ANIM);
                    if (oldAnim instanceof ValueAnimator) {
                        ((ValueAnimator) oldAnim).cancel();
                    }
                    Object oldSysAnim = XposedHelpers.getObjectField(tile, "mAnimator");
                    if (oldSysAnim instanceof ValueAnimator) {
                        ((ValueAnimator) oldSysAnim).cancel();
                    }
                    final ImageView bg = (ImageView) XposedHelpers.getObjectField(tile, "mBg");
                    if (bg == null) return;

                    int inactiveColor = XposedHelpers.getIntField(tile, "mColorInactive");
                    if (inactiveColor == 0) inactiveColor = 0xFF222226;
                    int activeColor = COLOR_NEON_RED;
                    int fromColor = (fromState == 2) ? activeColor : inactiveColor;
                    int toColor = (toState == 2) ? activeColor : inactiveColor;

                    ValueAnimator anim = ValueAnimator.ofArgb(fromColor, toColor);
                    anim.setDuration(toState == 2 ? 340L : 280L);
                    anim.setInterpolator(EASE_OUT);
                    anim.addUpdateListener(new ValueAnimator.AnimatorUpdateListener() {
                        @Override
                        public void onAnimationUpdate(ValueAnimator va) {
                            int c = (Integer) va.getAnimatedValue();
                            bg.setImageTintList(ColorStateList.valueOf(c));
                            if (bg.getDrawable() != null) {
                                bg.getDrawable().setTint(c);
                            }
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
        });
    }
}
