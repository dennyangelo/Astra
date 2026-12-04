package com.qf.overlay.vuglow;

import android.app.Service;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.os.IBinder;
import android.util.Log;
import android.view.Gravity;
import android.view.WindowManager;

/**
 * Path A: plain application overlay (TYPE_APPLICATION_OVERLAY).
 *
 * Kept as the quick probe / fallback: its window sits in the app-overlay layer,
 * i.e. possibly *below* the navbar's NAVIGATION_BAR window. Start it with
 *   adb shell am start-service -n com.qf.overlay.vuglow/.GlowService --ez probe true
 * to find out: a green block over the volume track means this layer is usable.
 */
public class GlowService extends Service {

    private static final String TAG = "VuGlow";

    private WindowManager mWm;
    private GlowView mView;
    private AudioMeter mMeter;
    private TonePlayer mTone;

    @Override
    public IBinder onBind(Intent intent) {
        return null;
    }

    @Override
    public int onStartCommand(Intent intent, int flags, int startId) {
        boolean probe = intent != null && intent.getBooleanExtra("probe", false);
        if (mView == null) {
            mWm = (WindowManager) getSystemService(WINDOW_SERVICE);
            mView = new GlowView(this);
            mView.setProbe(probe);

            WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                    GlowView.WIN_W, GlowView.WIN_H,
                    WindowManager.LayoutParams.TYPE_APPLICATION_OVERLAY,
                    WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                            | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                            | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                            | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                            | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                    PixelFormat.TRANSLUCENT);
            lp.gravity = Gravity.TOP | Gravity.START;
            lp.x = GlowView.WIN_X;
            lp.y = GlowView.WIN_Y;
            lp.setTitle("VuGlow");
            try {
                mWm.addView(mView, lp);
                Log.i(TAG, "overlay added probe=" + probe);
            } catch (Throwable t) {
                Log.e(TAG, "addView failed: " + t);
                mView = null;
            }
            if (mView != null && !probe) {
                startAudio();
            }
        } else if (probe != mView.isProbe()) {
            mView.setProbe(probe);
            if (!probe) {
                startAudio();
            }
        }
        return START_STICKY;
    }

    private void startAudio() {
        if (mView == null) return;
        if (mMeter == null) {
            mMeter = new AudioMeter();
            mMeter.setDebug(Prefs.debugEnabled(this));
            if (Prefs.demoEnabled(this)) {
                mMeter.startDemo();
            } else {
                mMeter.start();
            }
            mView.setMeter(mMeter);
        }
        if (mTone == null && Prefs.toneEnabled(this)) {
            mTone = new TonePlayer();
            mTone.start();
        }
    }

    @Override
    public void onDestroy() {
        if (mTone != null) {
            mTone.stop();
            mTone = null;
        }
        if (mMeter != null) {
            mMeter.stop();
            mMeter = null;
        }
        if (mView != null && mWm != null) {
            try {
                mWm.removeView(mView);
            } catch (Throwable ignored) {
                // already gone
            }
            mView = null;
        }
        super.onDestroy();
    }
}
