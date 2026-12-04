package com.qf.overlay.vuglow;

import android.media.AudioFormat;
import android.media.AudioManager;
import android.media.AudioTrack;
import android.util.Log;

/**
 * Built-in test beat (122 BPM kick + bass + hats) so the glow can be verified
 * and tuned without depending on an external player.
 *
 * It is only started when `settings put global vuglow_tone 1` is set; the
 * visualizer captures the output mix, so it reacts to this tone exactly the way
 * it reacts to Spotify - the drop-outs between the kicks show off the release
 * easing nicely.
 */
public class TonePlayer implements Runnable {

    private static final String TAG = "VuGlow";
    private static final int RATE = 44100;
    private static final double BPM = 122.0;
    private static final double TWO_PI = Math.PI * 2.0;

    private static final double[] BASS = {55.00, 65.41, 73.42, 61.74};

    private volatile boolean mRun;
    private Thread mThread;
    private AudioTrack mTrack;

    public void start() {
        if (mThread != null) return;
        mRun = true;
        mThread = new Thread(this, "vuglow-tone");
        mThread.start();
    }

    public void stop() {
        mRun = false;
        Thread t = mThread;
        mThread = null;
        if (t != null) {
            try {
                t.join(400);
            } catch (InterruptedException ignored) {
                Thread.currentThread().interrupt();
            }
        }
        release();
    }

    private void release() {
        AudioTrack track = mTrack;
        mTrack = null;
        if (track != null) {
            try {
                track.stop();
            } catch (Throwable ignored) {
                // already stopped
            }
            track.release();
        }
    }

    @Override
    public void run() {
        final int samples = 1024;
        short[] buf = new short[samples];
        try {
            // one second of buffer: that puts the track on the deep-buffer mixer,
            // the same output thread a music player uses (and the one the
            // visualizer is attached to)
            mTrack = new AudioTrack(AudioManager.STREAM_MUSIC, RATE,
                    AudioFormat.CHANNEL_OUT_MONO, AudioFormat.ENCODING_PCM_16BIT,
                    RATE * 2, AudioTrack.MODE_STREAM);
            mTrack.play();
            Log.i(TAG, "tone player started");
        } catch (Throwable t) {
            Log.e(TAG, "tone player failed: " + t);
            mRun = false;
            return;
        }

        java.util.Random rnd = new java.util.Random(42);
        long n = 0;
        while (mRun) {
            for (int i = 0; i < samples; i++, n++) {
                double sec = n / (double) RATE;
                double beat = sec * BPM / 60.0;
                double frac = beat - Math.floor(beat);

                // kick: pitch-swept sine with a snappy decay
                double kick = Math.sin(TWO_PI * (50.0 + 40.0 * Math.exp(-frac * 24.0)) * sec)
                        * Math.exp(-frac * 7.0) * 0.75;

                // bass: one note per bar, plucked on every beat
                double bass = Math.sin(TWO_PI * BASS[(int) (beat / 4.0) % BASS.length] * sec)
                        * Math.exp(-frac * 2.6) * 0.34;

                // hats on the off-beats
                double hat = (rnd.nextDouble() * 2.0 - 1.0)
                        * Math.exp(-((beat * 2.0) % 1.0) * 34.0) * 0.13;

                double v = (kick + bass + hat) * 0.55;
                if (v > 0.99) v = 0.99;
                if (v < -0.99) v = -0.99;
                buf[i] = (short) (v * 32767);
            }
            if (mTrack != null) {
                try {
                    mTrack.write(buf, 0, samples);
                } catch (Throwable t) {
                    Log.e(TAG, "tone write failed: " + t);
                    break;
                }
            }
        }
        release();
    }
}
