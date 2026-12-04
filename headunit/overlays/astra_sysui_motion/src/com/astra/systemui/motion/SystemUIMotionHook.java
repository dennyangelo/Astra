package com.astra.systemui.motion;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.content.IntentFilter;
import android.graphics.Typeface;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.os.Handler;
import android.os.Looper;
import android.text.TextUtils;
import android.util.TypedValue;
import android.view.Gravity;
import android.view.View;
import android.view.ViewGroup;
import android.view.animation.PathInterpolator;
import android.widget.FrameLayout;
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
    private static final int EDGE_DP = 18;
    private static final int RIGHT_PAD_DP = 64;
    private static final int WIFI_INK_HALF_PX = 9;
    private static final int BT_INK_HALF_PX = 7;
    private static final int CAPTION_GAP_PX = 6;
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

    private boolean lastQsExpanded = false;
    private String lastLoggedState = "";

    @Override
    public void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) throws Throwable {
        if (!SYSUI_PKG.equals(lpparam.packageName)) return;
        XposedBridge.log("AstraSystemUIMotion: hooking com.android.systemui");

        hookStatusBarLabels(lpparam.classLoader);
        hookQuickSettingsMotion(lpparam.classLoader);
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
        if ("attached".equals(bar.getTag(0x7f0a9999))) return;
        bar.setTag(0x7f0a9999, "attached");
        final Context ctx = bar.getContext();
        float density = ctx.getResources().getDisplayMetrics().density;
        int widthPx = ctx.getResources().getDisplayMetrics().widthPixels;
        int edge = Math.round(EDGE_DP * density);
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

        // Use ViewGroupOverlay so orientation (LinearLayout/FrameLayout) never clips or shifts it offscreen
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
        int h = bar.getHeight();
        if (w <= 0 || h <= 0) {
            w = bar.getResources().getDisplayMetrics().widthPixels;
            h = Math.round(65f * bar.getResources().getDisplayMetrics().density);
        }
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
            Class<?> panelCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.PanelView", cl);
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
            XposedBridge.log("AstraSystemUIMotion PanelView err: " + t);
        }

        try {
            Class<?> npvCls = XposedHelpers.findClass(
                    "com.android.systemui.statusbar.phone.NotificationPanelView", cl);
            XposedBridge.hookAllMethods(npvCls, "setQsExpanded", new XC_MethodHook() {
                @Override
                protected void afterHookedMethod(MethodHookParam param) {
                    try {
                        if (param.args == null || param.args.length == 0 || !(param.args[0] instanceof Boolean)) return;
                        boolean expanded = (Boolean) param.args[0];
                        if (expanded == lastQsExpanded) return;
                        lastQsExpanded = expanded;
                        View panel = (View) param.thisObject;
                        if (expanded) {
                            panel.animate().cancel();
                            panel.setTranslationY(-280f);
                            panel.setAlpha(0.7f);
                            panel.animate()
                                    .translationY(0f)
                                    .alpha(1f)
                                    .setDuration(260L)
                                    .setInterpolator(new PathInterpolator(0.22f, 1f, 0.36f, 1f))
                                    .start();
                        }
                    } catch (Throwable ignored) {
                    }
                }
            });
            XposedBridge.hookAllMethods(npvCls, "expandWithQs", new XC_MethodHook() {
                @Override
                protected void beforeHookedMethod(MethodHookParam param) {
                    try {
                        View panel = (View) param.thisObject;
                        panel.animate().cancel();
                        panel.setTranslationY(-280f);
                        panel.setAlpha(0.7f);
                        panel.animate()
                                .translationY(0f)
                                .alpha(1f)
                                .setDuration(260L)
                                .setInterpolator(new PathInterpolator(0.22f, 1f, 0.36f, 1f))
                                .start();
                    } catch (Throwable ignored) {
                    }
                }
            });
        } catch (Throwable t) {
            XposedBridge.log("AstraSystemUIMotion NPV err: " + t);
        }
    }
}
