package com.qf.barlabels;

import android.content.Context;
import android.graphics.Paint;
import android.graphics.Typeface;
import android.media.AudioManager;
import android.net.wifi.WifiInfo;
import android.net.wifi.WifiManager;
import android.text.TextUtils;
import android.util.Log;
import android.util.TypedValue;
import android.widget.TextView;

import java.io.BufferedReader;
import java.io.InputStreamReader;
import java.util.Locale;

/**
 * The captions of the top bar, and the one text helper both overlay windows of
 * this app share.
 *
 * <p>Four captions belong to the bar: pack voltage, volume level, Wi-Fi SSID and
 * bluetooth device name.  The first two are drawn by the vendor's own cells
 * inside the bar (their leaf layouts cannot be replaced, see TOPBAR_NOTES.md);
 * the last two are drawn by this app, because SystemUI never publishes them:
 *
 * <pre>
 *   12.5V [battery]   2 [speaker]       12:46      [bt] JBL  [wifi] LeeuwenLAN
 *   ^ vendor, 12px                                ^ app, 12px, 6px right of the ink
 * </pre>
 *
 * <p>All four are 12px and every caption sits 6px right of the ink of its own
 * glyph.  How much a caption may show is decided by its own box
 * ({@link Caption#boxPx}): the bluetooth name has the 36px between the rune and
 * the wifi cell and is capped to {@link #BT_MAX_CHARS} characters plus one
 * ellipsis ("JBL Flip 5" -> "JBL…"), while the SSID has the 81px between the wifi
 * ink and the bar's end padding, i.e. room for a whole "LeeuwenLAN"; only a name
 * that does not fit even there is cut ({@link #SSID_MAX_CHARS} is the hard cap).
 */
final class Labels {

    private Labels() {
        // no instances
    }

    static final String TAG = "BarLabels";

    /**
     * Caption size in px: exactly what the vendor's own bar captions (voltage,
     * volume) use, so all four captions share one type size and one weight.
     */
    static final float SIZE_PX = 12f;
    /** Caption colour of the bar. */
    static final int COLOR = 0xFFF1F5F9;
    /**
     * A bluetooth device name never shows more than this many characters; a
     * longer one is cut and gets one ellipsis appended ({@link #ELLIPSIS}) -
     * "JBL Flip 5" reads "JBL…", which still identifies the device.
     */
    static final int BT_MAX_CHARS = 5;
    /**
     * Hard cap of the SSID caption.  It is deliberately far above the five
     * characters of the bluetooth name: the SSID owns the 81px between the wifi
     * ink and the bar's 18dp end padding, so a normal network name is printed in
     * full ("LeeuwenLAN") and only an extreme one is cut - the box width is what
     * normally decides (see {@link Caption#boxPx}).
     */
    static final int SSID_MAX_CHARS = 16;
    static final String ELLIPSIS = "\u2026";

    /**
     * The vendor property that carries the pack voltage: the MCU publishes it in
     * 0.1 V steps (134 -> 13.4 V), which is exactly the string the stock battery
     * cell printed.  ACTION_BATTERY_CHANGED is useless on this unit - `dumpsys
     * battery` reports present=false and voltage=0, there is no battery service
     * behind the vendor cell.
     */
    static final String PROP_BATTERY_POWER = "sys.qf.update_battery_power";

    /**
     * Diagnostic override for the SSID caption: when this is not {@code null} it
     * is used instead of the live lookup, which is the only way to tell "this app
     * does not draw" from "Android redacted the SSID" on a ROM whose logcat is
     * deaf (this unit drops every log line, see TOPBAR_NOTES.md).  Null in normal
     * operation.
     */
    private static final String DEBUG_SSID = null;

    /**
     * Diagnostic override for the bluetooth caption, same idea as
     * {@link #DEBUG_SSID}: with nothing connected the caption is invisible, and
     * this is the only way to check that it renders and where it lands.  Null in
     * normal operation.
     */
    static final String DEBUG_BT = null;

    /**
     * Runtime override of the bluetooth caption, for checking the caption's
     * position on a unit with no device paired:
     *
     * <pre>
     *   adb shell setprop debug.barlabels.bt "JBL Flip 5"   # shows "JBL…"
     *   adb shell setprop debug.barlabels.bt ""             # back to the live name
     * </pre>
     *
     * <p>Read on every lookup, so no rebuild is needed.  Empty in normal
     * operation; {@link #DEBUG_BT} is the compile-time equivalent.
     */
    static final String PROP_DEBUG_BT = "debug.barlabels.bt";

    /** Runtime override of the SSID caption, same idea as {@link #PROP_DEBUG_BT}. */
    private static final String PROP_DEBUG_SSID = "debug.barlabels.ssid";

    /**
     * True while {@link BarLabelsA11y} has its window on screen.  That window
     * sits above the status bar (type 2032), so the captions are in the icon row
     * itself and the 20px strip of {@link BarLabelsService} under the bar is
     * redundant; that strip is kept only as the fallback for a unit where the
     * accessibility service is not enabled.
     */
    static volatile boolean barOverlayUp;

    /** one-shot guard so a failing SSID lookup is explained only once. */
    private static boolean sWifiDiagLogged;

    /**
     * Appends one line to {@code bar_labels.log} in the app's external files dir
     * and to logcat.
     *
     * <p>This ROM drops every log line of this app ({@code logcat -d} never shows
     * a single one, see TOPBAR_NOTES.md), so a failing overlay has to report
     * somewhere an {@code adb shell} can read:
     *
     * <pre>
     *   adb shell cat /sdcard/Android/data/com.qf.barlabels/files/bar_labels.log
     * </pre>
     *
     * <p>Only state *changes* are written, never the 1.5s poll.
     */
    static void note(Context context, String what) {
        Log.i(TAG, what);
        try {
            java.io.File dir = context.getExternalFilesDir(null);
            if (dir == null) {
                return;
            }
            if (!dir.exists() && !dir.mkdirs()) {
                return;
            }
            java.io.File file = new java.io.File(dir, "bar_labels.log");
            if (file.length() > 32 * 1024) {
                file.delete();
            }
            java.io.FileWriter writer = new java.io.FileWriter(file, true);
            writer.write(new java.text.SimpleDateFormat("HH:mm:ss.SSS", Locale.US)
                    .format(new java.util.Date()) + " " + what + "\n");
            writer.close();
        } catch (Throwable ignored) {
            // diagnostics must never break the overlay
        }
    }

    // ------------------------------------------------------------------ views

    /**
     * One caption view: the bar's own type size plus the two numbers {@link
     * #elide} needs - the box the text has to fit in and the number of characters
     * it may keep.
     *
     * <p>Both live on the view instead of on the caller, because the text and the
     * box it is measured against can then never drift apart, and because the two
     * captions are tuned independently: the bluetooth name has the 36px between
     * the rune and the wifi cell ({@link #BT_MAX_CHARS}), the SSID the 81px
     * between the wifi ink and the bar's end padding ({@link #SSID_MAX_CHARS}).
     */
    static final class Caption extends TextView {

        /** Width of the box the text has to fit in, in px. */
        int boxPx;
        /** Maximum number of characters before the ellipsis is appended. */
        int maxChars;

        Caption(Context context) {
            super(context);
        }
    }

    /** One caption view, in the bar's own type size and weight. */
    static Caption makeLabel(Context context, int maxChars) {
        Caption tv = new Caption(context);
        tv.maxChars = maxChars;
        tv.setTextColor(COLOR);
        tv.setTextSize(TypedValue.COMPLEX_UNIT_PX, SIZE_PX);
        tv.setTypeface(Typeface.create("sans-serif-medium", Typeface.BOLD));
        tv.setIncludeFontPadding(false);
        tv.setSingleLine(true);
        tv.setGravity(android.view.Gravity.START | android.view.Gravity.CENTER_VERTICAL);
        tv.setVisibility(android.view.View.GONE);
        return tv;
    }

    /**
     * The caption text for a name: at most {@link Caption#maxChars} characters,
     * then one ellipsis, and - when the caption box is narrower than that - as
     * many characters as {@code tv}'s paint still fits.
     *
     * <p>The box width is a field of the view itself (the same value its left
     * margin and width were computed from), so text and box can never drift
     * apart.  The cut prefers a separator inside the kept part ("JBL F…" ->
     * "JBL…"), because a whole word identifies a device better than a fragment.
     */
    static String elide(Caption tv, String text) {
        if (tv == null || TextUtils.isEmpty(text)) {
            return text;
        }
        text = text.trim();
        if (text.isEmpty()) {
            return text;
        }
        int boxPx = tv.boxPx - 2;
        int maxChars = tv.maxChars > 0 ? tv.maxChars : BT_MAX_CHARS;
        Paint paint = tv.getPaint();

        String visible = text;
        boolean cut = false;
        if (text.length() > maxChars) {
            int keep = maxChars;
            for (int i = maxChars; i > maxChars * 3 / 5; i--) {
                char c = text.charAt(i - 1);
                if (c == ' ' || c == '_' || c == '-' || c == '.') {
                    keep = i - 1;
                    break;
                }
            }
            visible = text.substring(0, Math.max(1, keep)).trim();
            cut = true;
        }
        if (boxPx <= 0) {
            return cut ? visible + ELLIPSIS : visible;
        }
        while (true) {
            String candidate = cut ? visible + ELLIPSIS : visible;
            if (paint.measureText(candidate) <= boxPx) {
                return candidate;
            }
            if (visible.length() <= 1) {
                return ELLIPSIS;
            }
            visible = visible.substring(0, visible.length() - 1).trim();
            cut = true;
        }
    }

    /** "left,top WxH size/vis" of one caption, for the one-shot geometry log. */
    static String cell(TextView tv) {
        if (tv == null) {
            return "null";
        }
        return tv.getLeft() + "," + tv.getTop() + " " + tv.getWidth() + "x" + tv.getHeight()
                + " " + tv.getTextSize() + "px vis=" + tv.getVisibility()
                + " '" + tv.getText() + "'";
    }

    // --------------------------------------------------------------- captions

    /**
     * Pack voltage of the battery cell, in the vendor's own format ("13.4V"):
     * the MCU property holds the value in 0.1 V steps.
     */
    static String voltage(Context context) {
        String raw = systemProperty(PROP_BATTERY_POWER);
        if (TextUtils.isEmpty(raw)) {
            return null;
        }
        try {
            int tenths = Integer.parseInt(raw.replaceAll("[^0-9]", ""));
            if (tenths <= 0) {
                return null;
            }
            return String.format(Locale.US, "%.1fV", tenths / 10f);
        } catch (NumberFormatException e) {
            Log.w(TAG, "unexpected " + PROP_BATTERY_POWER + "=" + raw);
            return null;
        }
    }

    /** Volume level of the speaker cell, the number the stock cell printed. */
    static String volume(Context context) {
        try {
            AudioManager am = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);
            if (am == null) {
                return null;
            }
            return String.valueOf(am.getStreamVolume(AudioManager.STREAM_MUSIC));
        } catch (Throwable t) {
            Log.w(TAG, "volume failed: " + t);
            return null;
        }
    }

    /** SSID of the connected network, or null while there is none. */
    static String ssid(Context context) {
        if (DEBUG_SSID != null) {
            return DEBUG_SSID;
        }
        String override = override(PROP_DEBUG_SSID);
        if (override != null) {
            return override;
        }
        try {
            WifiManager wm = (WifiManager) context.getApplicationContext()
                    .getSystemService(Context.WIFI_SERVICE);
            if (wm == null) {
                return null;
            }
            WifiInfo info = wm.getConnectionInfo();
            if (info == null || info.getNetworkId() == -1) {
                diag("no network, info=" + info);
                return null;
            }
            String ssid = info.getSSID();
            if (ssid == null) {
                diag("null ssid, state=" + info.getSupplicantState());
                return null;
            }
            if (ssid.length() > 1 && ssid.startsWith("\"") && ssid.endsWith("\"")) {
                ssid = ssid.substring(1, ssid.length() - 1);
            }
            if (ssid.isEmpty() || "<unknown ssid>".equals(ssid)) {
                diag("redacted ssid, networkId=" + info.getNetworkId()
                        + " state=" + info.getSupplicantState());
                return null;
            }
            sWifiDiagLogged = false;
            return ssid;
        } catch (Throwable t) {
            Log.w(TAG, "ssid failed: " + t);
            return null;
        }
    }

    /** Logs why the SSID is unavailable once per failing streak, not per tick. */
    private static void diag(String what) {
        if (sWifiDiagLogged) {
            return;
        }
        sWifiDiagLogged = true;
        Log.w(TAG, "wifi unusable: " + what);
    }

    /**
     * Reads a runtime override property (see {@link #PROP_DEBUG_BT}), or null
     * when it is unset - i.e. always, in normal operation.
     */
    static String override(String property) {
        String value = systemProperty(property);
        return TextUtils.isEmpty(value) ? null : value;
    }

    /**
     * Reads a system property.  SystemProperties is not part of the public SDK,
     * so it is read through reflection first and, when the hidden-API check of
     * Android 10 refuses that, through /system/bin/getprop.
     */
    static String systemProperty(String name) {
        try {
            Class<?> sp = Class.forName("android.os.SystemProperties");
            Object value = sp.getMethod("get", String.class).invoke(null, name);
            return value == null ? null : value.toString();
        } catch (Throwable ignored) {
            // fall through to getprop
        }
        try {
            Process p = new ProcessBuilder("/system/bin/getprop", name)
                    .redirectErrorStream(true).start();
            BufferedReader reader = new BufferedReader(
                    new InputStreamReader(p.getInputStream(), "UTF-8"));
            String line = reader.readLine();
            reader.close();
            p.waitFor();
            return line == null ? null : line.trim();
        } catch (Throwable t) {
            Log.w(TAG, "property " + name + " failed: " + t);
            return null;
        }
    }
}
