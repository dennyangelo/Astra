package com.qf.barlabels;

import android.app.Activity;
import android.content.Intent;
import android.os.Build;
import android.os.Bundle;

/**
 * Invisible launcher.
 *
 * <p>Launches {@link BarLabelsService} from the foreground and finishes straight
 * away, so the overlay appears as soon as the icon is tapped (the service itself
 * keeps the app alive as a foreground service).  {@link BootReceiver} does the
 * same after a reboot or an app update.
 */
public class MainActivity extends Activity {

    @Override
    protected void onCreate(Bundle savedInstanceState) {
        super.onCreate(savedInstanceState);
        Intent service = new Intent(this, BarLabelsService.class);
        if (Build.VERSION.SDK_INT >= Build.VERSION_CODES.O) {
            startForegroundService(service);
        } else {
            startService(service);
        }
        finish();
    }
}
