package com.qf.overlay.vuglow;

import android.content.Context;
import android.graphics.Bitmap;
import android.graphics.BitmapShader;
import android.graphics.BlendMode;
import android.graphics.Canvas;
import android.graphics.LinearGradient;
import android.graphics.Paint;
import android.graphics.Path;
import android.graphics.RadialGradient;
import android.graphics.RectF;
import android.graphics.Shader;
import android.media.AudioManager;
import android.os.SystemClock;
import android.util.Log;
import android.view.Choreographer;
import android.view.View;

import java.util.Locale;

/**
 * Deep-glow light layer for the compact navbar volume track.
 *
 * It never touches the stock geometry: the ticks, the 65px hit boxes and the
 * capsule stay exactly as the RRO left them. This view only adds light.
 *
 * The light is deliberately NOT a level readout. Nothing grows out of the left
 * edge, no marker tracks the volume and nothing ever pegs at a tick: the whole
 * capsule is lit from the inside like a tube with a bulb in it. Audio energy
 * only drives brightness, core size and the spill; the centre of the light
 * drifts on two slow sines (phase speeds up with the energy) so it breathes
 * instead of stepping between positions.
 *
 * Layer stack, bottom -> top. Everything is additive (BlendMode.PLUS) so the
 * stock ticks keep showing through - that is what makes it read as light on
 * top of the bar instead of paint covering it:
 *   1 ambient  faint red over the capsule, ~energy^2, keeps quiet parts dark
 *   2 tube     vertical gradient, bright on the top rim and gone at the bottom;
 *              this vertical falloff is what gives the glass depth
 *   3 spill    wide, very low alpha halo that leaves the capsule and dies in
 *              the window margin, where EDGE_FADE_PX dissolves the cut
 *   4 halo     mid bloom, five stops: steep centre, long dark tail
 *   5 core     small white-hot centre, a few px, never a white bar
 *
 * Ballistics (all frame-rate independent, dt based):
 *   - energy : exponential chase of the audio level, fast attack / slow
 *              release (ATTACK / RELEASE) - the glow snaps up and eases down;
 *   - flash  : level minus its FOLLOW-s follower, decaying at FLASH_DECAY/s,
 *              i.e. a short accent on every transient (kick, snare);
 *   - master : fades out completely after SILENCE_MS without audio, so a silent
 *              head unit is pixel-identical to the plain compact bar.
 *
 * Everything is drawn from two bitmaps that are baked once (tube rim and the
 * complete glow composite), so a frame costs two additive texture blits and one
 * alpha-mask blit: no allocations, no shader fills in onDraw, no GC hits. That
 * is what holds 60fps on the 7862, whose Mali-G52 saturates if the same layers
 * are re-evaluated as gradients every frame.
 */
public class GlowView extends View {

    /* ---- overlay window geometry, px (768x1024 @160dpi, so 1px == 1dp) ----
       The window is wider than the capsule on purpose: the bloom around the
       head needs room. Whatever still runs into the border is dissolved by the
       EDGE_FADE_PX mask, so nothing ends in a straight cut. */
    public static final int WIN_X = 175;
    public static final int WIN_Y = 968;
    public static final int WIN_W = 420;
    public static final int WIN_H = 56;

    /* ---- glass capsule inside the window (measured on device: track x199..570
       y982..1014, plus 8px of bleed so the bloom can leave the capsule) ------ */
    private static final float CAP_L = 24f;
    private static final float CAP_T = 14f;
    private static final float CAP_R = 25f;
    private static final float CAP_B = 9f;
    private static final float CAP_RADIUS = 16f;

    /* ---- ballistics ------------------------------------------------------- */
    private static final float ATTACK = 24f;       // 1/s, rising energy
    private static final float RELEASE = 5.0f;     // 1/s, falling energy (eased)
    private static final float FOLLOW = 1.8f;      // 1/s, slow follower (transients)
    private static final float FLASH_DECAY = 5.5f; // 1/s, transient accent decay
    private static final float FADE_RATE = 7f;     // 1/s, master fade in/out
    private static final long SILENCE_MS = 650;    // fade out after this much quiet

    /* ---- light geometry ---------------------------------------------------
       Sizes are px at the capsule scale of this 160dpi panel (1px == 1dp).
       The core stays tiny on purpose: a big white centre is what made the old
       version look washed out. Depth comes from the ratio between the small hot
       core and the long, very dark tail around it. */
    private static final float DRIFT_X = 0.20f;    // +/- fraction of the capsule
    private static final float DRIFT_Y = 0.26f;    // +/- fraction of half height
    private static final float CORE_R = 8f;        // px at rest, grows with energy
    private static final float HALO_R = 24f;
    private static final float HALO_STRETCH = 1.25f; // wider along the tube
    private static final float SPILL_R = 1.95f;    // x halo radius
    private static final float HALO_SQUASH = 0.78f; // vertical squash (ellipse)
    private static final float CORE_SQUASH = 0.92f;
    private static final float SPILL_SQUASH = 0.68f;

    /** Width of the soft border fade inside the overlay window, px. */
    private static final int EDGE_FADE_PX = 14;

    /* ---- falloff ramps ----------------------------------------------------
       Steep hot centre plus a long dark tail: that combination is what reads as
       a real, deep glow. A near-linear ramp of medium alphas is what made the
       earlier build look vague, so the tail stops drop to 0x00 long before the
       gradient radius is reached. */
    private static final int[] HALO_COLORS = {
            0xFFFF7A38, 0xB4FF3E10, 0x5CFF2A08, 0x22FF1E04, 0x00FF1A00};
    private static final float[] HALO_STOPS = {0f, 0.12f, 0.30f, 0.60f, 1f};
    private static final int[] CORE_COLORS = {
            0xFFFFFFFF, 0xFFFFD6AC, 0xCCFF8A44, 0x55FF3A10, 0x00FF1A00};
    private static final float[] CORE_STOPS = {0f, 0.16f, 0.36f, 0.66f, 1f};
    private static final int[] TUBE_COLORS = {
            0xFFFF6E38, 0x88FF3C10, 0x14FF2406, 0x00FF1A00};
    private static final float[] TUBE_STOPS = {0f, 0.18f, 0.45f, 1f};

    /** Radius the radial shaders are built with; draw scales it to size. */
    private static final float SHADER_R = 100f;

    /* ---- baked reference levels ------------------------------------------
       The whole layer stack is pre-rendered once into two bitmaps (see
       bakeLayers) at these reference alphas. Per frame only the paint alpha and
       the size of the glow blit are modulated, which turns 6 large gradient
       fills per frame into 2 texture blits - that is what keeps the 7862's
       Mali-G52 at 60fps instead of saturating it at ~10fps. */
    private static final float TUBE_MAX = 42f;     // 8 + 34 * 1
    private static final float GLOW_MAX = 208f;    // 88 + 120 * 1 (nominal full scale;
                                                   // a flash may push past it, alpha() clamps)
    private static final float GLOW_SCALE_MIN = 0.74f;  // glow size at rest
    private static final float GLOW_SCALE_RANGE = 0.26f;

    private final Paint mAmbientPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mTubePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mSpillPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mHaloPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mCorePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mProbePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    /* soft window border: DST_OUT fade so a bloom that runs into the window edge
       dissolves instead of ending in a straight line */
    private final Paint mFadePaint = new Paint();
    private final RectF mCap = new RectF();
    private final Choreographer mChoreo = Choreographer.getInstance();

    /* pre-baked layers: static tube rim, and the whole glow composite around
       the head. Two blits per frame instead of six shader fills. */
    private Bitmap mTubeBmp;
    private Bitmap mGlowBmp;
    private final Paint mTubeBlit = new Paint();
    private final Paint mGlowBlit = new Paint();
    private final RectF mGlowDst = new RectF();
    private final Paint mWaveBloomPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mWaveMidPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mWaveCorePaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Paint mTipPaint = new Paint(Paint.ANTI_ALIAS_FLAG);
    private final Path mWavePath = new Path();
    private final AudioManager mAudioMgr;
    private float mVol = 0.5f;
    private int mVolTick = 0;

    private AudioMeter mMeter;
    private boolean mProbe;      // solid rect: proves the window sits on top
    private boolean mDebug;      // logs the measured frame interval
    private float mFrameMs;      // rolling sum of real frame intervals, ms
    private int mFrameN;
    private float mDrawMs;       // rolling sum of our own onDraw cost, ms
    private int mDrawN;
    private float mEnergy;       // smoothed audio energy, 0..1
    private float mFlash;        // transient accent, 0..1, decays fast
    private float mSlow;         // slow follower of the level, for the accent
    private float mPhase;        // drift phase, radians
    private float mAlpha;        // master fade, 0..1
    private long mLastNs;

    public GlowView(Context context) {
        super(context);
        setClickable(false);
        setFocusable(false);

        // only the ramps below matter: every glow layer is a shader, the paint
        // colour is unused (kept at zero so a missing shader cannot paint flat)
        mAmbientPaint.setColor(0);
        mHaloPaint.setShader(new RadialGradient(0f, 0f, SHADER_R,
                HALO_COLORS, HALO_STOPS, Shader.TileMode.CLAMP));
        mSpillPaint.setShader(new RadialGradient(0f, 0f, SHADER_R,
                HALO_COLORS, HALO_STOPS, Shader.TileMode.CLAMP));
        mCorePaint.setShader(new RadialGradient(0f, 0f, SHADER_R,
                CORE_COLORS, CORE_STOPS, Shader.TileMode.CLAMP));
        // the ambient pool uses the same ramp, only much wider: that is what
        // makes the ends of the track fall away into black instead of a flat fill
        mAmbientPaint.setShader(new RadialGradient(0f, 0f, SHADER_R,
                HALO_COLORS, HALO_STOPS, Shader.TileMode.CLAMP));
        mProbePaint.setColor(0xB000FF88);

        // additive light: the glow has to add brightness to the ticks instead of
        // covering them with paint, that is what makes it read as "light"
        mAmbientPaint.setBlendMode(BlendMode.PLUS);
        mTubePaint.setBlendMode(BlendMode.PLUS);
        mSpillPaint.setBlendMode(BlendMode.PLUS);
        mHaloPaint.setBlendMode(BlendMode.PLUS);
        mCorePaint.setBlendMode(BlendMode.PLUS);

        // alpha mask that erases the outer 14px of the window, built once
        mFadePaint.setBlendMode(BlendMode.DST_OUT);
        mFadePaint.setShader(new BitmapShader(fadeMask(WIN_W, WIN_H, EDGE_FADE_PX),
                Shader.TileMode.CLAMP, Shader.TileMode.CLAMP));

        // the baked layers already contain the additive sum of their own layers,
        // so they are blitted additively as well: light on the ticks, no paint
        mTubeBlit.setFilterBitmap(true);
        mTubeBlit.setBlendMode(BlendMode.PLUS);
        mGlowBlit.setFilterBitmap(true);
        mGlowBlit.setBlendMode(BlendMode.PLUS);

        mAudioMgr = (AudioManager) context.getSystemService(Context.AUDIO_SERVICE);

        mWaveBloomPaint.setStyle(Paint.Style.STROKE);
        mWaveBloomPaint.setStrokeCap(Paint.Cap.ROUND);
        mWaveBloomPaint.setStrokeJoin(Paint.Join.ROUND);
        mWaveBloomPaint.setStrokeWidth(11f);
        mWaveBloomPaint.setColor(0x88FF0000);
        mWaveBloomPaint.setBlendMode(BlendMode.PLUS);

        mWaveMidPaint.setStyle(Paint.Style.STROKE);
        mWaveMidPaint.setStrokeCap(Paint.Cap.ROUND);
        mWaveMidPaint.setStrokeJoin(Paint.Join.ROUND);
        mWaveMidPaint.setStrokeWidth(4.2f);
        mWaveMidPaint.setColor(0xFFFF1A1A);
        mWaveMidPaint.setBlendMode(BlendMode.PLUS);

        mWaveCorePaint.setStyle(Paint.Style.STROKE);
        mWaveCorePaint.setStrokeCap(Paint.Cap.ROUND);
        mWaveCorePaint.setStrokeJoin(Paint.Join.ROUND);
        mWaveCorePaint.setStrokeWidth(1.6f);
        mWaveCorePaint.setColor(0xFFFFE8D0);
        mWaveCorePaint.setBlendMode(BlendMode.PLUS);

        mTipPaint.setShader(new RadialGradient(0f, 0f, 36f,
                new int[]{0xFFFFFFFF, 0xCCFF2200, 0x44FF0000, 0x00FF0000},
                new float[]{0f, 0.25f, 0.6f, 1f}, Shader.TileMode.CLAMP));
        mTipPaint.setBlendMode(BlendMode.PLUS);
    }

    /**
     * Pre-render the static tube rim and the composite glow into bitmaps.
     *
     * Called from onSizeChanged (once) and lazily from onDraw. The glow bitmap
     * is rendered around the window centre with full energy, so per frame it
     * only has to be blitted scaled about the light centre: brightness and size
     * carry the energy, the internal falloff is baked and stays identical.
     */
    private void bakeLayers(int w, int h) {
        if (w <= 0 || h <= 0) return;
        releaseBitmaps();

        mTubeBmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        drawTube(new Canvas(mTubeBmp), 1f, 1f);

        mGlowBmp = Bitmap.createBitmap(w, h, Bitmap.Config.ARGB_8888);
        drawGlow(new Canvas(mGlowBmp), w * 0.5f, mCap.centerY(), 1f, 1f, 0f);
    }

    /** Drop the baked layers; GC reclaims them (never recycle: HWUI may still
     *  hold a reference from the display list of the last frame). */
    private void releaseBitmaps() {
        mTubeBmp = null;
        mGlowBmp = null;
    }

    /** Black mask whose alpha ramps from 0 (inside) to 255 (window border). */
    private static Bitmap fadeMask(int w, int h, int fade) {
        final int[] px = new int[w * h];
        for (int y = 0; y < h; y++) {
            int dy = Math.min(y, h - 1 - y);
            int ay = dy >= fade ? 0 : (fade - dy) * 255 / fade;
            for (int x = 0; x < w; x++) {
                int dx = Math.min(x, w - 1 - x);
                int ax = dx >= fade ? 0 : (fade - dx) * 255 / fade;
                int a = ax > ay ? ax : ay;
                px[y * w + x] = a << 24;
            }
        }
        return Bitmap.createBitmap(px, w, h, Bitmap.Config.ARGB_8888);
    }

    public void setMeter(AudioMeter meter) {
        mMeter = meter;
    }

    /** Debug aid: paint a flat translucent block instead of the glow. */
    public void setProbe(boolean probe) {
        mProbe = probe;
    }

    public boolean isProbe() {
        return mProbe;
    }

    /** Debug aid: log the real frame interval, proves the 60fps pacing. */
    public void setDebug(boolean debug) {
        mDebug = debug;
        mFrameMs = 0f;
        mFrameN = 0;
    }

    @Override
    protected void onSizeChanged(int w, int h, int oldw, int oldh) {
        super.onSizeChanged(w, h, oldw, oldh);
        mCap.set(CAP_L, CAP_T, w - CAP_R, h - CAP_B);
        // vertical ramp: bright on the top rim, gone at the bottom. That single
        // gradient is what turns a flat coloured bar into a lit glass tube.
        mTubePaint.setShader(new LinearGradient(0f, mCap.top, 0f, mCap.bottom,
                TUBE_COLORS, TUBE_STOPS, Shader.TileMode.CLAMP));
        bakeLayers(w, h);
    }

    @Override
    protected void onAttachedToWindow() {
        super.onAttachedToWindow();
        mLastNs = 0L;
        mChoreo.postFrameCallback(mFrame);
    }

    @Override
    protected void onDetachedFromWindow() {
        mChoreo.removeFrameCallback(mFrame);
        super.onDetachedFromWindow();
    }

    private final Choreographer.FrameCallback mFrame = new Choreographer.FrameCallback() {
        @Override
        public void doFrame(long frameTimeNanos) {
            step(frameTimeNanos);
            invalidate();
            mChoreo.postFrameCallback(this);
        }
    };

    /** One frame of ballistics; dt keeps it identical at 60 and 30 fps. */
    private void step(long ns) {
        float dt = mLastNs == 0L ? 1f / 60f : (ns - mLastNs) / 1e9f;
        final float raw = dt;
        final boolean first = mLastNs == 0L;
        mLastNs = ns;
        if (dt < 0.002f) dt = 0.002f;
        if (dt > 0.05f) dt = 0.05f;

        if (mDebug && !first) {
            mFrameMs += raw * 1000f;
            if (++mFrameN >= 60) {
                float avg = mFrameMs / mFrameN;
                float draw = mDrawN == 0 ? 0f : mDrawMs / mDrawN;
                Log.i("VuGlow", String.format(Locale.US,
                        "frame %.1f ms = %.1f fps, draw %.2f ms, energy=%.2f flash=%.2f",
                        avg, 1000f / avg, draw, mEnergy, mFlash));
                mFrameMs = 0f;
                mFrameN = 0;
                mDrawMs = 0f;
                mDrawN = 0;
            }
        }
        float level = mProbe ? 0.62f : (mMeter == null ? 0f : mMeter.level());
        long quietFor = (mMeter == null || mProbe)
                ? 0L : SystemClock.uptimeMillis() - mMeter.lastHit();

        /* energy: fast attack, slow release - the light snaps up with the music
           and eases back down instead of flickering sample by sample */
        float rate = level > mEnergy ? ATTACK : RELEASE;
        mEnergy += (level - mEnergy) * (1f - (float) Math.exp(-rate * dt));

        /* transient accent: how far the level sits above its slow follower. A
           kick gives a short bright pulse, sustained loudness does not. */
        mSlow += (level - mSlow) * (1f - (float) Math.exp(-FOLLOW * dt));
        float accent = level - mSlow;
        if (accent > mFlash) mFlash = accent;
        mFlash *= (float) Math.exp(-FLASH_DECAY * dt);

        /* drift: the light centre wanders on its own, faster when it is loud. It
           never encodes the level, so the bar cannot be read as a meter. */
        mPhase += dt * (0.34f + 0.62f * mEnergy);
        if (mPhase > 10000f) mPhase -= 10000f;

        float want = (mProbe || quietFor < SILENCE_MS) ? 1f : 0.28f;
        mAlpha += (want - mAlpha) * (1f - (float) Math.exp(-FADE_RATE * dt));

        // Smoothly track STREAM_MUSIC volume so the waveform & glow fill up to the exact volume level
        if (mAudioMgr != null && (++mVolTick % 3 == 0)) {
            int maxV = mAudioMgr.getStreamMaxVolume(AudioManager.STREAM_MUSIC);
            int curV = mAudioMgr.getStreamVolume(AudioManager.STREAM_MUSIC);
            float targetVol = maxV > 0 ? Math.max(0.06f, Math.min(1f, curV / (float) maxV)) : 0.5f;
            mVol += (targetVol - mVol) * (1f - (float) Math.exp(-14f * dt));
        }
    }

    /** Clamped paint alpha: no layer can overflow the 0..255 range. */
    private static int alpha(float v) {
        int i = (int) v;
        return i < 0 ? 0 : (i > 255 ? 255 : i);
    }

    @Override
    protected void onDraw(Canvas c) {
        final float a = mAlpha;
        if (a <= 0.004f) return;

        if (mProbe) {
            c.drawRect(mCap, mProbePaint);
            return;
        }

        if (mTubeBmp == null || mGlowBmp == null
                || mTubeBmp.getWidth() != getWidth()
                || mTubeBmp.getHeight() != getHeight()) {
            bakeLayers(getWidth(), getHeight());
            if (mTubeBmp == null) return;
        }

        final long t0 = mDebug ? System.nanoTime() : 0L;

        final float e = mEnergy;
        final float f = mFlash;
        final float cy = mCap.centerY();
        final float halfH = (mCap.bottom - mCap.top) * 0.5f;
        final float w = mCap.right - mCap.left;
        final float activeRight = mCap.left + w * mVol;

        // Clip intense glow + 60fps waveform strictly up to the current volume level
        c.save();
        c.clipRect(mCap.left - 8f, 0f, activeRight + 4f, getHeight());

        /* 1. tube rim up to volume level */
        mTubeBlit.setAlpha(alpha(255f * a * (14f + 36f * e) / TUBE_MAX));
        c.drawBitmap(mTubeBmp, 0f, 0f, mTubeBlit);

        /* 2. intense reactive glow sweeping inside the volume bar */
        final float hx = mCap.left + (activeRight - mCap.left) * (0.55f + 0.35f * (float) Math.sin(mPhase * 1.4f));
        final float hy = cy + halfH * DRIFT_Y * (float) Math.sin(mPhase * 1.7f + 0.4f) * (0.3f + 0.7f * e);
        final float s = GLOW_SCALE_MIN + GLOW_SCALE_RANGE * (e + 0.45f * f);
        final float dw = mTubeBmp.getWidth() * s * 0.5f;
        final float dh = mTubeBmp.getHeight() * s * 0.5f;
        mGlowDst.set(hx - dw, hy - dh, hx + dw, hy + dh);
        mGlowBlit.setAlpha(alpha(255f * a * (110f + 130f * e + 55f * f) / GLOW_MAX));
        c.drawBitmap(mGlowBmp, null, mGlowDst, mGlowBlit);

        /* 3. 60fps reactive multi-harmonic waveform inside the active volume region */
        float span = activeRight - mCap.left - 6f;
        if (span > 12f) {
            mWavePath.rewind();
            final int pts = 28;
            final float amp = halfH * (0.18f + 0.68f * Math.min(1f, e + 0.4f * f));
            final float p = mPhase * 11f;
            for (int i = 0; i <= pts; i++) {
                float u = i / (float) pts;
                float x = mCap.left + 3f + span * u;
                float env = (float) Math.sin(u * Math.PI);
                float wave = 0.55f * (float) Math.sin(u * 14f - p)
                        + 0.30f * (float) Math.sin(u * 27f + p * 1.3f)
                        + 0.15f * (float) Math.cos(u * 41f - p * 0.7f);
                float y = cy + wave * amp * env;
                if (i == 0) mWavePath.moveTo(x, y);
                else mWavePath.lineTo(x, y);
            }
            mWaveBloomPaint.setAlpha(alpha(255f * a * (0.45f + 0.55f * e)));
            mWaveMidPaint.setAlpha(alpha(255f * a * (0.65f + 0.35f * e)));
            mWaveCorePaint.setAlpha(alpha(255f * a * (0.40f + 0.60f * Math.min(1f, e + f))));
            c.drawPath(mWavePath, mWaveBloomPaint);
            c.drawPath(mWavePath, mWaveMidPaint);
            c.drawPath(mWavePath, mWaveCorePaint);
        }
        c.restore();

        /* 4. glowing volume-level tip orb */
        c.save();
        c.translate(activeRight, cy);
        float tipScale = 0.65f + 0.45f * Math.min(1f, e + f);
        c.scale(tipScale, tipScale);
        mTipPaint.setAlpha(alpha(255f * Math.max(0.45f, a)));
        c.drawCircle(0f, 0f, 36f, mTipPaint);
        c.restore();

        /* 5. soft border fade */
        c.drawRect(0f, 0f, Math.min(getWidth(), WIN_W), Math.min(getHeight(), WIN_H),
                mFadePaint);

        if (mDebug) {
            mDrawMs += (System.nanoTime() - t0) / 1e6f;
            mDrawN++;
        }
    }

    /** Vertical falloff from the top rim downwards: depth, not fill. */
    private void drawTube(Canvas c, float a, float e) {
        mTubePaint.setAlpha(alpha(a * (8f + 34f * e)));
        c.drawRoundRect(mCap, CAP_RADIUS, CAP_RADIUS, mTubePaint);
    }

    /** The light itself: ambient pool, spill, halo and hot core around (hx,hy). */
    private void drawGlow(Canvas c, float hx, float hy, float a, float e, float f) {
        final float cy = mCap.centerY();
        final float w = mCap.right - mCap.left;

        /* 1. ambient: a wide, very soft pool of light inside the glass. It uses
              the capsule shape but a radial ramp, so the ends of the track fall
              away into black - a flat fill is what made it look washed out. */
        final float ambR = w * 0.48f;
        final float ambSy = 0.46f;
        c.save();
        c.translate(hx, cy);
        c.scale(ambR / SHADER_R, ambSy);
        mAmbientPaint.setAlpha(alpha(a * (6f + 24f * e * e)));
        c.drawRoundRect((mCap.left - hx) * SHADER_R / ambR, (mCap.top - cy) / ambSy,
                (mCap.right - hx) * SHADER_R / ambR, (mCap.bottom - cy) / ambSy,
                CAP_RADIUS * SHADER_R / ambR, CAP_RADIUS / ambSy, mAmbientPaint);
        c.restore();

        /* 2. spill: wide and very faint; it leaves the capsule and dies in the
              window margin, where the border mask dissolves the cut */
        final float spillR = (HALO_R + 26f * e) * SPILL_R;
        c.save();
        c.translate(hx, hy);
        c.scale(spillR / SHADER_R, spillR * SPILL_SQUASH / SHADER_R);
        mSpillPaint.setAlpha(alpha(a * (10f + 30f * e * e + 20f * f)));
        c.drawCircle(0f, 0f, SHADER_R, mSpillPaint);
        c.restore();

        /* 3. halo: the actual bloom around the core, stretched along the tube so
              the light pools sideways like it would inside a glass channel */
        final float haloR = HALO_R + 22f * e + 8f * f;
        c.save();
        c.translate(hx, hy);
        c.scale(haloR * HALO_STRETCH / SHADER_R, haloR * HALO_SQUASH / SHADER_R);
        mHaloPaint.setAlpha(alpha(a * (52f + 92f * e + 44f * f)));
        c.drawCircle(0f, 0f, SHADER_R, mHaloPaint);
        c.restore();

        /* 4. core: small white-hot centre, the only part that goes bright */
        final float coreR = CORE_R + 10f * e + 4f * f;
        c.save();
        c.translate(hx, hy);
        c.scale(coreR / SHADER_R, coreR * CORE_SQUASH / SHADER_R);
        mCorePaint.setAlpha(alpha(a * (88f + 120f * e + 46f * f)));
        c.drawCircle(0f, 0f, SHADER_R, mCorePaint);
        c.restore();
    }
}
