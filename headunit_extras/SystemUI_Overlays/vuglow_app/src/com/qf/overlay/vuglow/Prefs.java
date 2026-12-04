package com.qf.overlay.vuglow;

import android.content.Context;
import android.provider.Settings;

/**
 * Deployment switches, stored as global settings so adb can flip them without
 * rebuilding anything:
 *
 *   adb shell settings put global vuglow_service_path 1   # path A + boot restart
 *   adb shell settings put global vuglow_service_path 0   # path B only (default)
 *   adb shell settings put global vuglow_tone 1           # built-in test beat
 *   adb shell settings put global vuglow_demo 1           # silent 122 BPM envelope
 *   adb shell settings put global vuglow_debug 1          # per-frame level logcat
 */
public final class Prefs {

    private static final String KEY_SERVICE_PATH = "vuglow_service_path";
    private static final String KEY_TONE = "vuglow_tone";
    private static final String KEY_DEMO = "vuglow_demo";
    private static final String KEY_DEBUG = "vuglow_debug";

    private Prefs() {
    }

    /** True when the plain-overlay path should be (re)started after boot. */
    public static boolean servicePathEnabled(Context context) {
        return flag(context, KEY_SERVICE_PATH);
    }

    /** True when the built-in test beat should play (for tuning the glow). */
    public static boolean toneEnabled(Context context) {
        return flag(context, KEY_TONE);
    }

    /** True when the synthetic (silent) level generator drives the glow. */
    public static boolean demoEnabled(Context context) {
        return flag(context, KEY_DEMO);
    }

    /** True when AudioMeter should log its level every couple of seconds. */
    public static boolean debugEnabled(Context context) {
        return flag(context, KEY_DEBUG);
    }

    private static boolean flag(Context context, String key) {
        try {
            return Settings.Global.getInt(context.getContentResolver(), key, 0) != 0;
        } catch (Throwable t) {
            return false;
        }
    }
}

