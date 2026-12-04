package com.qf.barlabels;

import android.bluetooth.BluetoothAdapter;
import android.bluetooth.BluetoothDevice;
import android.bluetooth.BluetoothManager;
import android.bluetooth.BluetoothProfile;
import android.content.Context;
import android.text.TextUtils;
import android.util.Log;

import java.util.List;

/**
 * Name of the bluetooth device the bar should name next to its rune.
 *
 * <p>{@code BluetoothManager.getConnectedDevices(profile)} is the one public
 * API that answers "which device is connected" for a profile without holding a
 * proxy, and it is what the vendor's own bar effectively shows: the rune is lit
 * for <em>any</em> connected device, not just for a headset.  On this unit the
 * interesting profiles are HFP (a phone), A2DP (media), HID host (keyboard,
 * mouse, remote) and GATT (OBD dongles, tpms), so all of them are asked, in that
 * order, and the first device that reports a name wins.
 *
 * <p>The old implementation only asked for HEADSET + A2DP proxies, which is why
 * a connected keyboard or phone could light the rune while the caption stayed
 * empty.
 */
final class BluetoothNames {

    private BluetoothNames() {
        // no instances
    }

    /**
     * Profiles to ask, most specific first.  A phone that is both a headset and a
     * media sink therefore reports its HFP name.
     *
     * <p>PAN (5), A2DP_SINK (11) and HEADSET_CLIENT (16) are not part of the
     * public {@link BluetoothProfile} interface in API 29, so they are spelled as
     * their profile ids; {@code getConnectedDevices()} answers for any id.
     */
    private static final int[] PROFILES = {
            BluetoothProfile.HEADSET,        // 1  - phone call profile
            BluetoothProfile.A2DP,           // 2  - media sink
            BluetoothProfile.HID_DEVICE,     // 19 - keyboard / mouse / remote
            BluetoothProfile.GATT,           // 7  - OBD, tpms, ...
            BluetoothProfile.GATT_SERVER,    // 8
            11,                              // A2DP_SINK
            16,                              // HEADSET_CLIENT
            5,                               // PAN - bluetooth tethering
    };

    /** Cached name of the connected device, "" when nothing is connected. */
    static String connectedName(Context context) {
        if (Labels.DEBUG_BT != null) {
            return Labels.DEBUG_BT;
        }
        // a unit with nothing paired can still show a caption for a moment, to
        // check its position: adb shell setprop debug.barlabels.bt "JBL Flip 5"
        String override = Labels.override(Labels.PROP_DEBUG_BT);
        if (override != null) {
            return override;
        }
        try {
            BluetoothManager bm = (BluetoothManager) context.getSystemService(
                    Context.BLUETOOTH_SERVICE);
            if (bm == null) {
                return null;
            }
            BluetoothAdapter adapter = bm.getAdapter();
            if (adapter == null || !adapter.isEnabled()) {
                return null;
            }
            String address = null;
            for (int profile : PROFILES) {
                List<BluetoothDevice> devices;
                try {
                    devices = bm.getConnectedDevices(profile);
                } catch (Throwable t) {
                    // a profile the ROM does not implement
                    continue;
                }
                if (devices == null || devices.isEmpty()) {
                    continue;
                }
                for (BluetoothDevice device : devices) {
                    if (device == null) {
                        continue;
                    }
                    String name = device.getName();
                    if (!TextUtils.isEmpty(name)) {
                        return name;
                    }
                    if (address == null) {
                        address = device.getAddress();
                    }
                }
            }
            // a connected device without a name still identifies itself
            return TextUtils.isEmpty(address) ? null : address;
        } catch (Throwable t) {
            Log.w(Labels.TAG, "bt name failed: " + t);
            return null;
        }
    }
}
