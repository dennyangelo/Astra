package com.qf.overlay.vuglow;

import android.media.AudioFormat;
import android.media.AudioRecord;
import android.media.MediaRecorder;
import android.media.audiofx.Visualizer;
import android.os.SystemClock;
import android.util.Log;

/**
 * Loudness of what is playing, 0..1, with two capture paths.
 *
 * 1. {@link Visualizer} on session 0 - the output mix. That is the accurate
 *    way, but this vendor ROM attaches the global visualizer to the deep-buffer
 *    output thread (AudioOut_D) while music is mixed on AudioOut_15, so the
 *    waveform it reports is pure silence (verified with
 *    `dumpsys media.audio_flinger`).
 * 2. Microphone - the cabin hears the speakers, so the built-in mic works as an
 *    SPL meter once the level is mapped through dBFS.
 *
 * {@link #start()} always tries the visualizer first and hands over to the mic
 * when the visualizer stayed silent for WATCHDOG_MS; {@link #source()} tells
 * which one is live.
 */
public class AudioMeter {

    private static final String TAG = "VuGlow";

    /** Waveform capture size; 1024 frames @44.1kHz is ~23ms of audio. */
    private static final int CAPTURE_SIZE = 1024;

    /** Pre-gain for the visualizer path (RMS of music sits around 0.05..0.25). */
    private static final float VIS_GAIN = 3.4f;
    private static final float VIS_GAMMA = 0.62f;

    /** dBFS window for the mic path: below FLOOR is silence, above CEIL is 1. */
    private static final float MIC_FLOOR_DB = -58f;
    private static final float MIC_CEIL_DB = -12f;

    private static final long WATCHDOG_MS = 2500;
    private static final int MIC_RATE = 44100;

    /** Noise gate: how far (in window units) above the floor counts as music. */
    private static final float GATE = 0.10f;
    /** Floor tracking speed, per 23ms frame: ~1.2 dB/s upward, instant downward. */
    private static final float NOISE_RISE = 0.0006f;
    /** Smallest peak the auto-gain will normalise against (gain cap). */
    private static final float MIN_PEAK = 0.22f;
    private static final float DEMO_BPM = 122f;

    private Visualizer mVis;
    private AudioRecord mRec;
    private Thread mMicThread;
    private volatile boolean mRun;
    private volatile float mLevel;
    private volatile long mLastHit;
    private volatile float mMaxRms;
    private volatile float mAgc;
    private volatile float mNoise;
    private volatile String mSource = "none";
    private volatile boolean mDebug;
    private int mFrames;

    /** Per-frame level logging in logcat; off unless `settings put global vuglow_debug 1`. */
    public void setDebug(boolean debug) {
        mDebug = debug;
    }

    public void start() {
        mRun = true;
        startVisualizer();
        Thread watchdog = new Thread(new Runnable() {
            @Override
            public void run() {
                try {
                    Thread.sleep(WATCHDOG_MS);
                } catch (InterruptedException e) {
                    Thread.currentThread().interrupt();
                    return;
                }
                if (!mRun || mVis == null) return;
                if (mMaxRms < 0.01f) {
                    Log.i(TAG, "visualizer silent (maxRms=" + mMaxRms + ") -> microphone");
                    stopVisualizer();
                    startMic();
                }
            }
        }, "vuglow-watchdog");
        watchdog.setDaemon(true);
        watchdog.start();
    }

    public void stop() {
        mRun = false;
        stopVisualizer();
        stopMic();
        mLevel = 0f;
        mSource = "none";
    }

    /**
     * Synthetic 122 BPM envelope, no sound at all.
     *
     * This is the bench mode: it drives the glow through exactly the same level
     * signal the real meters produce, so the ballistics, easing and the
     * left-to-right streak can be tuned without a speaker in the room.
     * Enabled with `settings put global vuglow_demo 1`.
     */
    public void startDemo() {
        mRun = true;
        mSource = "demo";
        Log.i(TAG, "demo meter running");
        Thread t = new Thread(new Runnable() {
            @Override
            public void run() {
                final long t0 = SystemClock.uptimeMillis();
                while (mRun) {
                    float beat = ((SystemClock.uptimeMillis() - t0) / 1000f) * DEMO_BPM / 60f;
                    float frac = beat - (float) Math.floor(beat);
                    int bar = ((int) (beat / 4f)) % 4;
                    float accent = bar == 0 ? 1f : bar == 1 ? 0.78f : bar == 2 ? 0.92f : 0.62f;
                    // kick + sustained body, i.e. what a real track looks like on a
                    // mic meter: a spike on the beat that decays over ~200ms
                    float kick = (float) Math.exp(-frac * 2.6f);
                    mLevel = accent * (0.18f + 0.82f * kick);
                    mLastHit = SystemClock.uptimeMillis();
                    try {
                        Thread.sleep(16);
                    } catch (InterruptedException e) {
                        Thread.currentThread().interrupt();
                        return;
                    }
                }
                mLevel = 0f;
            }
        }, "vuglow-demo");
        t.setDaemon(true);
        t.start();
    }

    /** 0 = silence, 1 = loud. */
    public float level() {
        return mLevel;
    }

    /** uptimeMillis() of the last non-silent frame, for the fade-out timer. */
    public long lastHit() {
        return mLastHit;
    }

    /** "visualizer", "mic" or "none" - for logcat/diagnostics. */
    public String source() {
        return mSource;
    }

    /* ----------------------------- visualizer ---------------------------- */

    private void startVisualizer() {
        if (mVis != null) return;
        try {
            mVis = new Visualizer(0);
            mVis.setCaptureSize(CAPTURE_SIZE);
            mVis.setDataCaptureListener(new Visualizer.OnDataCaptureListener() {
                @Override
                public void onWaveFormDataCapture(Visualizer v, byte[] waveform, int rate) {
                    onWave(waveform);
                }

                @Override
                public void onFftDataCapture(Visualizer v, byte[] fft, int rate) {
                    // waveform is enough for a level; no FFT needed
                }
            }, Visualizer.getMaxCaptureRate(), true, false);
            mVis.setEnabled(true);
            mSource = "visualizer";
            Log.i(TAG, "visualizer on mix session 0 running");
        } catch (Throwable t) {
            Log.e(TAG, "visualizer failed: " + t);
            stopVisualizer();
        }
    }

    private void stopVisualizer() {
        Visualizer v = mVis;
        mVis = null;
        if (v != null) {
            try {
                v.setEnabled(false);
                v.release();
            } catch (Throwable ignored) {
                // nothing left to clean up
            }
        }
    }

    private void onWave(byte[] wave) {
        if (wave == null || wave.length == 0) return;
        long acc = 0;
        for (byte b : wave) {
            int v = (b & 0xFF) - 128;
            acc += v * v;
        }
        float rms = (float) Math.sqrt((double) acc / wave.length) / 128f;
        if (rms > mMaxRms) mMaxRms = rms;
        float lvl = rms * VIS_GAIN;
        if (lvl > 1f) lvl = 1f;
        if (lvl > 0f) lvl = (float) Math.pow(lvl, VIS_GAMMA);
        mLevel = lvl;
        if (lvl > 0.02f) mLastHit = SystemClock.uptimeMillis();
        if (mDebug && (++mFrames % 240) == 1) {
            Log.i(TAG, "wave rms=" + rms + " level=" + lvl);
        }
    }

    /* ----------------------------- microphone ---------------------------- */

    private void startMic() {
        if (mMicThread != null) return;
        mMicThread = new Thread(new Runnable() {
            @Override
            public void run() {
                micLoop();
            }
        }, "vuglow-mic");
        mMicThread.setDaemon(true);
        mMicThread.start();
    }

    private void stopMic() {
        Thread t = mMicThread;
        mMicThread = null;
        if (t != null) t.interrupt();
        AudioRecord r = mRec;
        mRec = null;
        if (r != null) {
            try {
                r.stop();
            } catch (Throwable ignored) {
                // already stopped
            }
            r.release();
        }
    }

    private void micLoop() {
        short[] buf = new short[1024];
        try {
            int minBuf = AudioRecord.getMinBufferSize(MIC_RATE,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT);
            mRec = new AudioRecord(MediaRecorder.AudioSource.MIC, MIC_RATE,
                    AudioFormat.CHANNEL_IN_MONO, AudioFormat.ENCODING_PCM_16BIT,
                    Math.max(minBuf, buf.length * 2 * 4));
            if (mRec.getState() != AudioRecord.STATE_INITIALIZED) {
                Log.e(TAG, "mic AudioRecord not initialized");
                stopMic();
                return;
            }
            mRec.startRecording();
            mSource = "mic";
            Log.i(TAG, "microphone meter running");
        } catch (Throwable t) {
            Log.e(TAG, "mic failed: " + t);
            stopMic();
            return;
        }

        int n = 0;
        while (mRun) {
            AudioRecord r = mRec;
            if (r == null) break;
            int read = r.read(buf, 0, buf.length);
            if (read <= 0) {
                if (read < 0) {
                    Log.e(TAG, "mic read error " + read);
                    break;
                }
                continue;
            }
            long acc = 0;
            for (int i = 0; i < read; i++) {
                acc += (long) buf[i] * buf[i];
            }
            double rms = Math.sqrt((double) acc / read) / 32768.0;
            float dbfs = (float) (20.0 * Math.log10(Math.max(rms, 1e-7)));
            float lvl = (dbfs - MIC_FLOOR_DB) / (MIC_CEIL_DB - MIC_FLOOR_DB);
            if (lvl < 0f) lvl = 0f;
            if (lvl > 1f) lvl = 1f;

            // noise floor: drops to the level instantly, creeps up ~1.2 dB/s
            if (mNoise == 0f) {
                mNoise = lvl;            // first frame: no ramp-up transient
            } else if (lvl < mNoise) {
                mNoise = lvl;
            } else if (mNoise < 0.9f) {
                mNoise += NOISE_RISE;
            }
            // signal = how far we are above the cabin noise; the gate keeps fans,
            // road noise and the A/C from pumping the bar to full scale
            float sig = lvl - mNoise - GATE;
            if (sig < 0f) sig = 0f;

            // auto-gain: normalise against a slowly decaying peak (~1.4 dB/s) so
            // quiet and loud music both sweep the whole track, but never amplify
            // more than MIN_PEAK of signal - that would be noise again
            if (sig > mAgc) {
                mAgc = sig;
            } else {
                mAgc *= 0.9993f;
            }
            float peak = mAgc > MIN_PEAK ? mAgc : MIN_PEAK;
            float norm = sig / peak;
            if (norm > 1f) norm = 1f;
            norm = (float) Math.pow(norm, 0.8f);

            mLevel = norm;
            if (norm > 0.03f) mLastHit = SystemClock.uptimeMillis();
            if (mDebug && (++n % 120) == 1) {
                Log.i(TAG, "mic dbfs=" + dbfs + " floor=" + mNoise + " sig=" + sig
                        + " agc=" + mAgc + " level=" + norm);
            }
        }
        stopMic();
    }
}

