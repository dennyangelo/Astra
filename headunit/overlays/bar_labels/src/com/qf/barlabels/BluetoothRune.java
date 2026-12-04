package com.qf.barlabels;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothManager;
import android.content.Context;
import android.provider.Settings;
import android.text.TextUtils;

import java.util.ArrayList;
import java.util.List;

/**
 * The bluetooth rune of the status bar: shown while the adapter is on, removed
 * while it is off.
 *
 * <p>The rune is <em>not</em> drawn by this app - it is a framework status icon
 * of the vendor bar (StatusBarIconView, cell 558..622, ink centred on x=590) and
 * that bar shows it whether or not the adapter is on: measured on the unit with
 * {@code svc bluetooth disable} -> {@code dumpsys bluetooth_manager} reports
 * {@code state: OFF} and the rune is still lit.  A rune without an adapter is a
 * lie, and it also costs the row a cell the SSID caption could use, so it is
 * removed the only way a user app can remove a framework icon:
 *
 * <pre>
 *   settings put secure icon_blacklist cast,bluetooth
 * </pre>
 *
 * <p>SystemUI observes that setting and re-lays out the icon row on the next
 * frame (verified on this unit: the rune disappears within one frame and the
 * wifi glyph keeps its cell - the two icons sit in fixed slots, so nothing
 * shifts), which is why this class toggles it live instead of taking the icon
 * out of the bar at install time.  The other entries of the list (this ROM ships
 * {@code cast}) are preserved: only {@code bluetooth} is added or removed.
 *
 * <p>Writing the secure setting needs {@code WRITE_SECURE_SETTINGS}, which is a
 * {@code development} permission: the installer grants it with
 * {@code pm grant com.qf.barlabels android.permission.WRITE_SECURE_SETTINGS}.
 * Without that grant the write fails, the failure is logged once to
 * {@code bar_labels.log} and the rune simply stays as the vendor draws it - the
 * remaining captions are unaffected.
 */
final class BluetoothRune {

    private BluetoothRune() {
        // no instances
    }

    /** Settings.Secure key SystemUI reads for the icons it must not draw. */
    private static final String ICON_BLACKLIST = "icon_blacklist";
    /** Key of the bluetooth rune inside that list. */
    private static final String RUNE = "bluetooth";

    /** one-shot guard so a refused write is explained only once. */
    private static boolean sRefused;

    /** True while the bluetooth adapter is enabled - i.e. while the rune belongs. */
    static boolean adapterOn(Context context) {
        try {
            BluetoothManager bm = (BluetoothManager) context.getSystemService(
                    Context.BLUETOOTH_SERVICE);
            if (bm == null) {
                return false;
            }
            BluetoothAdapter adapter = bm.getAdapter();
            return adapter != null && adapter.isEnabled();
        } catch (Throwable t) {
            // no bluetooth service on this unit: treat it as "off"
            return false;
        }
    }

    /** True when the rune is currently blacklisted (i.e. hidden from the bar). */
    static boolean isHidden(Context context) {
        return entries(secureString(context)).contains(RUNE);
    }

    /**
     * Keeps the rune in step with the adapter: blacklisted while bluetooth is
     * off, back in the bar as soon as it is on.
     *
     * <p>Called on every refresh of {@link BarLabelsA11y} (1.5s poll plus the
     * {@code ACTION_STATE_CHANGED} broadcast), so a toggle from the quick
     * settings panel is followed immediately and a list that another component
     * rewrote is repaired on the next tick.
     *
     * @return true when the blacklist was rewritten by this call
     */
    static boolean sync(Context context, boolean adapterOn) {
        boolean wantHidden = !adapterOn;
        List<String> entries = entries(secureString(context));
        if (entries.contains(RUNE) == wantHidden) {
            return false;
        }
        if (wantHidden) {
            entries.add(RUNE);
        } else {
            entries.remove(RUNE);
        }
        String value = TextUtils.join(",", entries);
        try {
            Settings.Secure.putString(context.getContentResolver(), ICON_BLACKLIST, value);
        } catch (Throwable t) {
            if (!sRefused) {
                sRefused = true;
                Labels.note(context, "cannot write " + ICON_BLACKLIST + " (" + t + "): the"
                        + " bluetooth rune stays visible while the adapter is off; grant"
                        + " WRITE_SECURE_SETTINGS to hide it");
            }
            return false;
        }
        Labels.note(context, "bluetooth " + (adapterOn ? "on" : "off")
                + ": rune " + (wantHidden ? "hidden" : "shown")
                + " (" + ICON_BLACKLIST + "=" + value + ")");
        return true;
    }

    /** The current value of the setting, or "" when it is unset/unreadable. */
    private static String secureString(Context context) {
        try {
            String value = Settings.Secure.getString(context.getContentResolver(),
                    ICON_BLACKLIST);
            return value == null ? "" : value;
        } catch (Throwable t) {
            return "";
        }
    }

    /** Splits the comma separated list, dropping empty and "null" entries. */
    private static List<String> entries(String value) {
        List<String> out = new ArrayList<>(4);
        for (String part : value.split(",")) {
            String entry = part.trim();
            if (!entry.isEmpty() && !"null".equals(entry)) {
                out.add(entry);
            }
        }
        return out;
    }
}
