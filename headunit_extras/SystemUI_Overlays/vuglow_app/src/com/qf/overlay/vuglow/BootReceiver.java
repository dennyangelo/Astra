package com.qf.overlay.vuglow;

import android.content.BroadcastReceiver;
import android.content.Context;
import android.content.Intent;
import android.util.Log;

/**
 * Restarts the plain-overlay path after a reboot (path A only - the
 * accessibility service is re-bound by the system on its own).
 */
public class BootReceiver extends BroadcastReceiver {

    private static final String TAG = "VuGlow";

    @Override
    public void onReceive(Context context, Intent intent) {
        if (!Intent.ACTION_BOOT_COMPLETED.equals(intent.getAction())) return;
        if (!Prefs.servicePathEnabled(context)) return;
        try {
            context.startService(new Intent(context, GlowService.class));
            Log.i(TAG, "boot: GlowService started");
        } catch (Throwable t) {
            Log.e(TAG, "boot start failed: " + t);
        }
    }
}
