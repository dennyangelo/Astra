import colorsys
import io
import os
import subprocess
import tempfile
import zipfile
from PIL import Image, ImageDraw, ImageFilter

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
OUT_DIR = os.path.join(ROOT, "custom_bars_only")
SYSTEMUI_APK = os.path.join(OUT_DIR, "from_headunit", "SystemUIWithLegacyRecents.apk")
CANBUS_APK = os.path.join(OUT_DIR, "from_headunit", "QF_Canbus.apk")
NAV_APK = os.path.join(OUT_DIR, "QF_NavigationBar_GongBanVS_CUSTOM_V1.apk")
AAPT2 = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\aapt2.exe"
ANDROID_JAR = r"C:\Users\denny\AppData\Local\Android\Sdk\platforms\android-29\android.jar"


def recolor_blue_png(png_bytes: bytes):
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    px = im.load()
    w, h = im.size
    changed = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 20:
                hu, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                deg = hu * 360.0
                if 185.0 <= deg <= 245.0 and s >= 0.38 and (b - r) >= 42:
                    nr = min(255, int(round(max(v, 0.92) * 255)))
                    ng = int(round((1.0 - s) * nr * 0.25))
                    nb = int(round((1.0 - s) * nr * 0.25))
                    px[x, y] = (nr, ng, nb, a)
                    changed += 1
    if changed < 15:
        return None, 0
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue(), changed


def make_compact_capsule(w=320, h=34) -> bytes:
    """Sleek OLED volume track: dark glass pill, hairline crimson border, soft
    top highlight so the ticks look like they float in the track."""
    scale = 4
    W, H = w * scale, h * scale
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    r = H // 2
    pad = 1 * scale

    # glass base
    d.rounded_rectangle((pad, pad, W - pad - 1, H - pad - 1), radius=r - pad, fill=(16, 10, 10, 232))
    # soft inner top highlight
    hl = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    dh = ImageDraw.Draw(hl)
    dh.rounded_rectangle((3 * scale, 2 * scale, W - 3 * scale, int(H * 0.52)), radius=r // 2, fill=(255, 255, 255, 12))
    hl = hl.filter(ImageFilter.GaussianBlur(radius=1.2 * scale))
    im = Image.alpha_composite(im, hl)
    # hairline crimson border on top
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((pad, pad, W - pad - 1, H - pad - 1), radius=r - pad, outline=(255, 45, 45, 70), width=max(1, scale // 2))

    out = im.resize((w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def make_led_tick(stage: int, w=12, h=44) -> bytes:
    """3-stage volume tick with CONSTANT geometry (identical pixel size for all
    stages) so a volume step never makes the tick jump/grow.  Only brightness
    and glow change, which reads as one continuous smooth volume ramp:

       stage 0 = dim ember (unfilled)
       stage 1 = warm crimson  (mid / easing step)
       stage 2 = blazing #FF0000 neon core + bloom (filled)
    """
    scale = 4
    W, H = w * scale, h * scale
    bw = int(round(3.0 * scale))
    x0 = (W - bw) // 2
    y0 = int(round(1.5 * scale))
    y1 = H - int(round(1.5 * scale))

    if stage == 0:
        im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((x0, y0, x0 + bw, y1), radius=bw // 2, fill=(60, 34, 34, 255))
    elif stage == 1:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        dg.rounded_rectangle((x0 - scale, y0 - scale, x0 + bw + scale, y1 + scale), radius=bw, fill=(210, 0, 0, 120))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=1.5 * scale))
        fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        df = ImageDraw.Draw(fg)
        df.rounded_rectangle((x0, y0, x0 + bw, y1), radius=bw // 2, fill=(178, 32, 32, 255))
        im = Image.alpha_composite(glow, fg)
    else:
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        dg.rounded_rectangle((x0 - 2 * scale, y0 - scale, x0 + bw + 2 * scale, y1 + scale), radius=bw, fill=(255, 0, 0, 185))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=2.0 * scale))
        fg = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        df = ImageDraw.Draw(fg)
        df.rounded_rectangle((x0, y0, x0 + bw, y1), radius=bw // 2, fill=(255, 38, 38, 255))
        # hot inner filament (thin, same footprint -> no size change)
        cw = max(2, int(round(1.0 * scale)))
        cx0 = (W - cw) // 2
        df.rounded_rectangle((cx0, y0 + 2 * scale, cx0 + cw, y1 - 2 * scale), radius=cw // 2, fill=(255, 92, 92, 205))
        im = Image.alpha_composite(glow, fg)

    out = im.resize((w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def make_compact_navbar_bg(w=768, h=108) -> bytes:
    with zipfile.ZipFile(NAV_APK, "r") as z:
        bg_raw = z.read("res/drawable-mdpi-v4/navigation_bar_bg.png")
    im = Image.open(io.BytesIO(bg_raw)).convert("RGBA")
    out = im.resize((w, h), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def build_rro(pkg: str, target_pkg: str, label: str, files: dict, out_apk: str, extra_includes=None):
    with tempfile.TemporaryDirectory() as td:
        res_dir = os.path.join(td, "res")
        os.makedirs(res_dir, exist_ok=True)
        for rel_path, content in files.items():
            full = os.path.join(res_dir, rel_path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            if isinstance(content, bytes):
                with open(full, "wb") as f:
                    f.write(content)
            else:
                with open(full, "w", encoding="utf-8") as f:
                    f.write(content)

        manifest_path = os.path.join(td, "AndroidManifest.xml")
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{pkg}"
    android:versionCode="4"
    android:versionName="4.0">
    <overlay
        android:targetPackage="{target_pkg}"
        android:priority="999"
        android:isStatic="false" />
    <application
        android:hasCode="false"
        android:label="{label}" />
</manifest>
''')

        compiled_zip = os.path.join(td, "compiled.zip")
        unsigned_apk = os.path.join(td, "unsigned.apk")

        subprocess.run([AAPT2, "compile", "--dir", res_dir, "-o", compiled_zip], check=True)
        inc_args = []
        for inc in (extra_includes or ()):
            inc_args.extend(["-I", inc])
        subprocess.run(
            [
                AAPT2, "link",
                "-I", ANDROID_JAR,
                *inc_args,
                "--manifest", manifest_path,
                "-o", unsigned_apk,
                compiled_zip,
            ],
            check=True,
        )
        sign_apk_v1(unsigned_apk, out_apk)
        print(f"BUILT {os.path.basename(out_apk)} ({os.path.getsize(out_apk)} bytes, {len(files)} res files)")


def main():
    # 1. Android system-wide pure red accent RRO
    android_colors = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="accent_device_default">#ffff0000</color>
    <color name="accent_device_default_50">#ffff2222</color>
    <color name="accent_device_default_700">#ffcc0000</color>
    <color name="accent_device_default_dark">#ffff0000</color>
    <color name="accent_device_default_dark_60_percent_opacity">#99ff0000</color>
    <color name="accent_device_default_light">#ffff0000</color>
    <color name="accent_material_dark">#ffff0000</color>
    <color name="accent_material_light">#ffff0000</color>
    <color name="holo_blue_bright">#ffff0000</color>
    <color name="holo_blue_light">#ffff0000</color>
    <color name="holo_blue_dark">#ffcc0000</color>
    <color name="system_notification_accent_color">#ffff0000</color>

    <!-- Android 10 "system_accent1_*" ramp: this is the ramp the Quick Settings
         tiles / switches / sliders use for their active (blue) state.
         Overriding it here turns every blue QS accent into the theme red. -->
    <color name="system_accent1_0">#ff000000</color>
    <color name="system_accent1_10">#ffffffff</color>
    <color name="system_accent1_50">#ffffebee</color>
    <color name="system_accent1_100">#ffffcdd2</color>
    <color name="system_accent1_200">#ffef9a9a</color>
    <color name="system_accent1_300">#ffe57373</color>
    <color name="system_accent1_400">#ffef5350</color>
    <color name="system_accent1_500">#ffff0000</color>
    <color name="system_accent1_600">#ffe53935</color>
    <color name="system_accent1_700">#ffd32f2f</color>
    <color name="system_accent1_800">#ffc62828</color>
    <color name="system_accent1_900">#ffb71c1c</color>
    <color name="system_accent1_1000">#ff000000</color>
</resources>
'''
    android_dimens = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <dimen name="status_bar_height">65dp</dimen>
    <dimen name="status_bar_height_portrait">65dp</dimen>
    <dimen name="status_bar_height_landscape">65dp</dimen>
    <dimen name="navigation_bar_height">54dp</dimen>
    <dimen name="navigation_bar_height_landscape">54dp</dimen>
    <dimen name="navigation_bar_frame_height">54dp</dimen>
</resources>
'''
    build_rro(
        "com.qf.overlay.android.red",
        "android",
        "QF Android Red Accent",
        {"values/colors.xml": android_colors, "values/dimens.xml": android_dimens},
        os.path.join(OUT_DIR, "overlay_android_rood.apk"),
    )

    # 2. SystemUI Quick Settings & accents RRO
    sysui_files = {
        "values/colors.xml": '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="accent_material_dark">#ffff0000</color>
    <color name="accent_material_light">#ffff0000</color>
    <color name="biometric_dialog_accent">#ffff0000</color>
    <color name="remote_input_accent">#ffff0000</color>
    <color name="typeClockAccentColor">#ffff0000</color>
</resources>
'''
    }
    with zipfile.ZipFile(SYSTEMUI_APK, "r") as z:
        for info in z.infolist():
            fn = info.filename
            if fn.startswith("res/drawable-mdpi-v4/ic_qs_") and fn.endswith(".png") and not fn.endswith(".9.png"):
                recolored, cnt = recolor_blue_png(z.read(fn))
                if recolored:
                    sysui_files[f"drawable-mdpi/{os.path.basename(fn)}"] = recolored
    build_rro(
        "com.qf.overlay.systemui.red",
        "com.android.systemui",
        "QF SystemUI Red",
        sysui_files,
        os.path.join(OUT_DIR, "overlay_systemui_rood.apk"),
    )

    # 3. QF_Canbus (com.qf.vehicle) A/C popups Red + Silky Slide-Up Animations RRO
    anim_slide_up_enter = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:interpolator="@android:interpolator/fast_out_slow_in"
    android:shareInterpolator="true">
    <translate
        android:duration="260"
        android:fromYDelta="100%p"
        android:toYDelta="0%p" />
    <alpha
        android:duration="220"
        android:fromAlpha="0.2"
        android:toAlpha="1.0" />
</set>
'''
    anim_slide_down_exit = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:interpolator="@android:interpolator/fast_out_linear_in"
    android:shareInterpolator="true">
    <translate
        android:duration="200"
        android:fromYDelta="0%p"
        android:toYDelta="100%p" />
    <alpha
        android:duration="180"
        android:fromAlpha="1.0"
        android:toAlpha="0.0" />
</set>
'''
    canbus_files = {
        "anim/ac_enter.xml": anim_slide_up_enter,
        "anim/ac_exit.xml": anim_slide_down_exit,
        "anim/window_enter.xml": anim_slide_up_enter,
        "anim/window_exit.xml": anim_slide_down_exit,
        "anim/slide_in_bottom.xml": anim_slide_up_enter,
        "anim/slide_out_top.xml": anim_slide_down_exit,
    }
    with zipfile.ZipFile(CANBUS_APK, "r") as z:
        for info in z.infolist():
            fn = info.filename
            low = fn.lower()
            if not (fn.startswith("res/drawable") and fn.endswith(".png") and not fn.endswith(".9.png")):
                continue
            if any(brand in low for brand in ("ford_", "volkswagen_", "toyota_", "mazda_", "peugeot_", "mini_", "onstar_")):
                continue
            if not any(k in low for k in ("ac_control_", "bottom_ac_", "ic_ac_", "public_air", "air_set_", "air_mode_", "wind_", "seek", "progress_bar_", "amp_volume_", "dialog_")):
                continue
            recolored, cnt = recolor_blue_png(z.read(fn))
            if recolored:
                parts = fn.split("/")
                folder = parts[1].replace("-v4", "")
                canbus_files[f"{folder}/{parts[-1]}"] = recolored
    build_rro(
        "com.qf.overlay.canbus.red",
        "com.qf.vehicle",
        "QF Canbus Popups Red Slide Anim",
        canbus_files,
        os.path.join(OUT_DIR, "overlay_canbus_rood.apk"),
    )

    # 4. QF_NavigationBar (com.qf.navigationbar) compact bar overlay lives in
    #    build_full_custom_navbar_rro.py -- it ships the custom icon set + the
    #    verified dimens (sw710dp bucket!) and writes the same APK name.
    #    Do NOT rebuild the navbar overlay here: a second builders with different
    #    numbers would silently clobber the good one.


if __name__ == "__main__":
    main()
