package com.qf.overlay.vuglow;

import android.accessibilityservice.AccessibilityService;
import android.content.Intent;
import android.graphics.PixelFormat;
import android.util.Log;
import android.view.Gravity;
import android.view.WindowManager;
import android.view.accessibility.AccessibilityEvent;

/**
 * Path B: accessibility overlay (TYPE_ACCESSIBILITY_OVERLAY).
 *
 * Accessibility windows are composited above the navbar's NAVIGATION_BAR
 * window, which is what we need: the glow has to be painted *on top of* the
 * stock bar without touching it. The system binds this service on boot, so the
 * glow comes back after every reboot without any launcher activity.
 *
 * It is declared with canRetrieveWindowContent=false and never inspects an
 * event: the service exists purely for the window layer it is allowed to use.
 */
public class GlowA11yService extends AccessibilityService {

    private static final String TAG = "VuGlow";

    private WindowManager mWm;
    private GlowView mView;
    private AudioMeter mMeter;
    private TonePlayer mTone;

    @Override
    protected void onServiceConnected() {
        super.onServiceConnected();
        if (mView != null) return;

        mWm = (WindowManager) getSystemService(WINDOW_SERVICE);
        mView = new GlowView(this);

        WindowManager.LayoutParams lp = new WindowManager.LayoutParams(
                GlowView.WIN_W, GlowView.WIN_H,
                WindowManager.LayoutParams.TYPE_ACCESSIBILITY_OVERLAY,
                WindowManager.LayoutParams.FLAG_NOT_FOCUSABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCHABLE
                        | WindowManager.LayoutParams.FLAG_NOT_TOUCH_MODAL
                        | WindowManager.LayoutParams.FLAG_LAYOUT_IN_SCREEN
                        | WindowManager.LayoutParams.FLAG_LAYOUT_NO_LIMITS,
                PixelFormat.TRANSLUCENT);
        lp.gravity = Gravity.TOP | Gravity.START;
        lp.x = GlowView.WIN_X;
        lp.y = GlowView.WIN_Y;
        lp.setTitle("VuGlowA11y");
        try {
            mWm.addView(mView, lp);
            Log.i(TAG, "a11y overlay added");
        } catch (Throwable t) {
            Log.e(TAG, "a11y addView failed: " + t);
            mView = null;
            return;
        }

        mMeter = new AudioMeter();
        mMeter.setDebug(Prefs.debugEnabled(this));
        if (Prefs.demoEnabled(this)) {
            mMeter.startDemo();
        } else {
            mMeter.start();
        }
        mView.setMeter(mMeter);
        mView.setDebug(Prefs.debugEnabled(this));

        if (Prefs.toneEnabled(this)) {
            mTone = new TonePlayer();
            mTone.start();
        }
    }

    @Override
    public void onAccessibilityEvent(AccessibilityEvent event) {
        // intentionally empty: no screen content is read
    }

    @Override
    public void onInterrupt() {
        // nothing to interrupt
    }

    @Override
    public boolean onUnbind(Intent intent) {
        teardown();
        return super.onUnbind(intent);
    }

    @Override
    public void onDestroy() {
        teardown();
        super.onDestroy();
    }

    private void teardown() {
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
                // already detached
            }
            mView = null;
        }
    }
}
