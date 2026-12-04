"""Build the SystemUI status-bar (top bar) RRO overlay.

The overlay targets com.android.systemui and is linked with the original
SystemUI APK as an include (-I), so layout attributes may reference the
target's own @id/@dimen/@drawable resources.  aapt2 marks those references
as dynamic references, which the runtime idmap resolves inside the target.

Usage:
    python build_topbar_rro.py probe    # dimens + 2 small layouts (measure first)
    python build_topbar_rro.py full     # + volume row, far-right recents key hidden
"""
import os
import subprocess
import sys
import tempfile

from build_qf_framework_rood import sign_apk_v1
from topbar_layouts import (
    BATTERY_LAYOUT,
    HIDDEN_RECENT_APPS,
    VOLUME_LAYOUT,
    WIFI_LAYOUT,
)
from topbar_redesign_layouts import (
    QS_HEADER_LAYOUT,
    STATUS_BAR_LAYOUT,
    STATUS_BG_DRAWABLE,
    status_bg_ninepatch,
)

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
OUT_DIR = os.path.join(ROOT, "custom_bars_only")
SYSTEMUI_APK = os.path.join(OUT_DIR, "from_headunit", "SystemUIWithLegacyRecents.apk")
# Link-only copy of the target with every resource marked public; aapt2 refuses
# to resolve the target's @id/@drawable refs otherwise (see make_public_apk.py).
SYSTEMUI_LINK_APK = os.path.join(OUT_DIR, "_pub", "SystemUI_link.apk")
AAPT2 = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\aapt2.exe"
ANDROID_JAR = r"C:\Users\denny\AppData\Local\Android\Sdk\platforms\android-29\android.jar"

PKG = "com.qf.overlay.systemui.topbar"
TARGET = "com.android.systemui"
MIN_SDK = "29"
OUT_APK = os.path.join(OUT_DIR, "overlay_systemui_topbar.apk")
OUT_FULL_APK = os.path.join(OUT_DIR, "overlay_systemui_topbar_full.apk")

# The stock resources ship a sw600dp / sw710dp / sw720dp / sw768dp variant next
# to the default one and the *runtime* configuration decides which one wins.
# `dumpsys window` reports sw710dp for this 768x1024 unit (`sw710dp w768dp
# h905dp 160dpi lrg port`), so only the values-sw710dp-port bucket of the stock
# table is ever selected.  Emit our values into every bucket that could match so
# the overlay wins whatever the unit reports.
VALUE_DIRS = ("values", "values-sw720dp", "values-sw710dp-port", "values-sw768dp-port")

PROBE_DIMENS = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- status bar icon box: 50dp -> 40dp (mute/speaker glyph 40x32 -> 32x26) -->
    <dimen name="status_bar_icon_size">40dp</dimen>
    <!-- battery voltage / volume / temperature text: 18px -> 26px -->
    <dimen name="status_bar_battery_power_size">26px</dimen>
    <dimen name="status_bar_volume_size">26px</dimen>
    <dimen name="status_bar_temp_size">26px</dimen>
    <!-- clock: 18px -> 34px (probe whether the Clock view honours the dimen) -->
    <dimen name="status_bar_clock_size">34px</dimen>
    <!-- wifi glyph: the stock value is a reference to a framework dimen, so the
         rendered glyph size is pinned here (also re-declared in the layout). -->
    <dimen name="status_bar_wifi_signal_size">28dp</dimen>
</resources>
"""





# The redesign replaces the two XML files that *own* the arrangement.  The
# vendor ships both of them in five sibling buckets - the default one plus
# sw600dp / sw710dp / sw720dp / sw768dp port-v13 - and the runtime picks exactly
# one of them.  This unit reports sw710dp, so a sw768dp-only override is simply
# never inflated (that mistake made the first v13 build look "applied" while
# the stock layout was still in use).  Emitting the identical file into every
# bucket guarantees the redesign wins on any unit of this project.
LAYOUT_DIRS = (
    "layout",
    "layout-sw600dp-port-v13",
    "layout-sw710dp-port-v13",
    "layout-sw720dp-port-v13",
    "layout-sw768dp-port-v13",
)

REDESIGN_DIMENS = """<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- One common grid for the whole bar: status_bar_icon_size is the icon
         *pitch*.  StatusIconContainer.onLayout() forces every status icon view's
         frame to this value and calculateIconTranslations() spaces the children
         by getWidth()+paddings.  The right cluster holds the bluetooth rune and
         the wifi glyph in two such cells (558..622 and 622..686) behind a 64dp
         spacer, which puts the wifi ink centre on x=654 - the anchor the SSID
         caption in com.qf.barlabels is measured from (it owns the 81px between
         x=669 and the bar's 18dp end padding).  The two left cells are explicit
         64dp columns behind a 32dp spacer (centres x=82 and x=146). -->
    <dimen name="status_bar_icon_size">64dp</dimen>
    <!-- clock: the stock sw768dp style pins 42sp; the layouts now carry an
         explicit 30sp, this keeps the dimen (and everything else that reads
         it, e.g. TextAppearance.QS.Status) in the same scale -->
    <dimen name="status_bar_clock_size">30px</dimen>
    <dimen name="status_bar_header_clock_size">30px</dimen>
    <!-- Measured twice on the unit: this dimen does NOT reach the vendor's own
         caption TextView (tv_battery_power / tv_volume).  With 0px the text was
         still drawn at 12px, and the leaf layouts battery_power_view_layout.xml /
         volume_view_layout.xml cannot be replaced either (the overlay ships the
         same resource id in all five buckets and the stock file stays in use),
         so the voltage and the volume level keep the vendor's own 12px.  These
         entries are kept at that same 12px for documentation value: the app's
         own captions (SSID, bluetooth name) use 12px as well, so the row has one
         type size. -->
    <dimen name="status_bar_battery_power_size">12px</dimen>
    <dimen name="status_bar_volume_size">12px</dimen>
    <dimen name="status_bar_temp_size">12px</dimen>
    <dimen name="status_bar_wifi_signal_size">28dp</dimen>
    <!-- v15: the framework bluetooth rune is drawn by StatusBarIconView at its
         intrinsic 16x26 px and neither dimen knob moves it:
           status_bar_icon_scale_factor  - a *float* in the stock table, so a
             dimen entry compiles to a string and SystemUI dies on the next
             inflate ("Can't convert value at index 0 to dimension: type=0x3");
             never put this name in the overlay.
           status_bar_icon_drawing_size  - accepted as a dimension but ignored by
             this vendor's StatusBarIconView (26px stayed 26px).
         The rune therefore stays exactly as the vendor draws it, and the bar keeps
         it for as long as the adapter is on: com.qf.barlabels removes it from the
         row with `settings put secure icon_blacklist cast,bluetooth` while the
         adapter is off (BluetoothRune) and puts it back when it is switched on -
         a static blacklist here would hide the rune of a connected phone too. -->
</resources>
"""


# The five wifi level drawables.  SystemUI does NOT set an image level on the
# glyph; StatusBarWifiView.applyWifiState() resolves WifiIconState.resId and calls
# ImageView.setImageDrawable() (see cls_swv.txt), i.e. every signal step is a
# *separate* drawable resource - and the dex references exactly
# stat_sys_wifi_signal_0_fully .. _4_fully for it.  That makes these five files
# the whole wifi glyph: we own the geometry, so no scaleX/scaleY on the view.
WIFI_LEVELS = tuple(f"drawable/stat_sys_wifi_signal_{i}_fully.xml" for i in range(5))
# The *other* half of WifiIcons.WIFI_SIGNAL_STRENGTH: when the unit is connected
# to an access point without internet, WifiSignalController switches the icon to
# this array (both arrays are wired up in WifiIcons.<clinit>).  It is the one the
# stock bar shows on this unit, and it is why replacing only the *_fully files
# had no visible effect.
QS_WIFI_LEVELS = tuple(f"drawable/ic_qs_wifi_{i}.xml" for i in range(5))

# ---------------------------------------------------------------------------
# The wifi glyph itself, authored here instead of patched through the view.
#
# Measured on the unit: the wifi_signal ImageView is a 28x28 dp box (1dp = 1px)
# whose top-left sits at (674, 18); the bar's optical centre is y = 32.5, the
# battery ink is 18x13 at rows 26..38 and the bluetooth rune 8x14 at 26..39.
# The viewport below is 28 units == 28 px and every coordinate is a pixel.
#
# The traffic arrows (wifi_in / wifi_out) are 0x0 and gone in the layout and
# therefore play no part in the alignment: the ink measured below is the glyph
# itself.  At the previous radii the ink was 16x14 (rows 26..39); that read as
# smaller than the 8x14 rune because a 1.4 px arc carries much less ink than the
# rune's solid strokes, so the whole glyph is scaled up ~25% here:
#
#   dot      centre (14, 21.1) r 1.4                      -> bottom of the ink
#   arc 1..3 radii 4.9 / 8.5 / 12.05, stroke 1.5, 90 deg   -> top of the ink
#
# Ink: rows 26..39 (14 px) - the *exact* box of the bluetooth rune, top and
# bottom - and 18 px wide, against the stock 24x20 that hung 5 px too low.
#
# Every level draws all three arcs and the dot; arcs the signal has not reached
# yet are drawn at WIFI_DIM_ALPHA instead of being left out.  That keeps the
# silhouette (and therefore the height) identical at every strength - a level 2
# icon covers the same rows as a level 4 one - while the bright arcs still show
# the real strength.
WIFI_CX = 14.0
WIFI_DOT_Y = 21.1
WIFI_DOT_R = 1.4
WIFI_RADII = (4.9, 8.5, 12.05)
WIFI_STROKE = 1.5

# level -> (alpha of arc 1..3, dot alpha).  At -74 dBm (a real measurement on
# this unit) WifiManager.calculateSignalLevel(rssi, 5) yields 2, i.e. two lit
# arcs and one ghost arc - the level really is the strength of the link.
WIFI_DIM_ALPHA = 0.35
WIFI_LEVEL_ARCS = {
    0: ((WIFI_DIM_ALPHA, WIFI_DIM_ALPHA, WIFI_DIM_ALPHA), 0.55),
    1: ((1.00, WIFI_DIM_ALPHA, WIFI_DIM_ALPHA), 1.00),
    2: ((1.00, 1.00, WIFI_DIM_ALPHA), 1.00),
    3: ((1.00, 1.00, 0.60), 1.00),
    4: ((1.00, 1.00, 1.00), 1.00),
}

WIFI_HEADER = """<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="28dp"
    android:height="28dp"
    android:viewportWidth="28"
    android:viewportHeight="28">
"""


def _wifi_arc_path(radius: float) -> str:
    """90 degree arc (225 -> 315 deg) of the given radius around the dot."""
    d = 0.70710678 * radius
    return (f"M{WIFI_CX - d:.2f},{WIFI_DOT_Y - d:.2f}"
            f"A{radius:.2f},{radius:.2f} 0 0 1 "
            f"{WIFI_CX + d:.2f},{WIFI_DOT_Y - d:.2f}")


def wifi_level_drawable(level: int, dim: bool = False) -> str:
    """One strength level as a vector, in the bar's own 28 px grid.

    dim=True renders the "connected, no internet" variant of the icon (the
    ic_qs_wifi_* array): same geometry, 70% alpha, so the two arrays look like
    one icon set while still telling the two states apart.
    """
    arc_alphas, dot_alpha = WIFI_LEVEL_ARCS[level]
    color = "#B3FFFFFF" if dim else "#FFFFFFFF"
    parts = [WIFI_HEADER]
    for index, radius in enumerate(WIFI_RADII):
        alpha = arc_alphas[index]
        parts.append(
            f'    <path\n'
            f'        android:pathData="{_wifi_arc_path(radius)}"\n'
            f'        android:strokeColor="{color}"\n'
            f'        android:strokeAlpha="{alpha}"\n'
            f'        android:strokeWidth="{WIFI_STROKE}"\n'
            f'        android:strokeLineCap="round"\n'
            f'        android:fillColor="#00000000" />\n')
    r = WIFI_DOT_R
    parts.append(
        f'    <path\n'
        f'        android:pathData="M{WIFI_CX - r:.2f},{WIFI_DOT_Y:.2f}'
        f'a{r:.2f},{r:.2f} 0 1,0 {2 * r:.2f},0'
        f'a{r:.2f},{r:.2f} 0 1,0 -{2 * r:.2f},0Z"\n'
        f'        android:fillColor="{color}"\n'
        f'        android:fillAlpha="{dot_alpha}" />\n')
    parts.append("</vector>\n")
    return "".join(parts)


def _wifi_png(level: int, dim: bool = False) -> bytes:
    """Same art as wifi_level_drawable(), rasterised to a 28x28 px PNG.

    XML vectors shipped by an RRO are not picked up by this vendor's SystemUI
    (measured: layouts and 9-patch PNGs are, drawable/*.xml is not), while a PNG
    in drawable-mdpi-v4 is - status_background.9.png has always worked.  The unit
    runs at 160 dpi, so a 28x28 PNG in that bucket is drawn 1:1 and stays crisp.
    """
    import io

    from PIL import Image, ImageDraw

    scale = 8  # supersample, then LANCZOS down for clean AA edges
    size = 28
    img = Image.new("RGBA", (size * scale, size * scale), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)
    base = 0xB3 if dim else 0xFF
    arc_alphas, dot_alpha = WIFI_LEVEL_ARCS[level]
    cx, cy = WIFI_CX * scale, WIFI_DOT_Y * scale
    width = max(1, int(round(WIFI_STROKE * scale)))
    for index, radius in enumerate(WIFI_RADII):
        r = radius * scale
        draw.arc([cx - r, cy - r, cx + r, cy + r], start=225, end=315,
                 fill=(255, 255, 255, int(round(base * arc_alphas[index]))),
                 width=width)
    r = WIFI_DOT_R * scale
    draw.ellipse([cx - r, cy - r, cx + r, cy + r],
                 fill=(255, 255, 255, int(round(base * dot_alpha))))
    img = img.resize((size, size), Image.LANCZOS)
    buf = io.BytesIO()
    img.save(buf, "PNG", optimize=True)
    return buf.getvalue()


def ensure_link_apk():
    """(Re)generate the all-resources-public copy of the target used for -I."""
    if not os.path.exists(SYSTEMUI_APK):
        raise SystemExit(f"missing target apk: {SYSTEMUI_APK}")
    if (os.path.exists(SYSTEMUI_LINK_APK)
            and os.path.getmtime(SYSTEMUI_LINK_APK) >= os.path.getmtime(SYSTEMUI_APK)):
        return SYSTEMUI_LINK_APK
    os.makedirs(os.path.dirname(SYSTEMUI_LINK_APK), exist_ok=True)
    from make_public_apk import main as make_public  # noqa: PLC0415
    saved = sys.argv
    try:
        sys.argv = ["make_public_apk.py", SYSTEMUI_APK, SYSTEMUI_LINK_APK]
        make_public()
    finally:
        sys.argv = saved
    return SYSTEMUI_LINK_APK


def build_rro(files: dict, out_apk: str):
    ensure_link_apk()
    os.makedirs(os.path.dirname(out_apk), exist_ok=True)
    with tempfile.TemporaryDirectory() as td:
        res_dir = os.path.join(td, "res")
        for rel_path, content in files.items():
            full = os.path.join(res_dir, rel_path)
            os.makedirs(os.path.dirname(full), exist_ok=True)
            mode = "wb" if isinstance(content, bytes) else "w"
            kwargs = {} if isinstance(content, bytes) else {"encoding": "utf-8"}
            with open(full, mode, **kwargs) as f:
                f.write(content)

        manifest_path = os.path.join(td, "AndroidManifest.xml")
        with open(manifest_path, "w", encoding="utf-8") as f:
            f.write(f'''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{PKG}"
    android:versionCode="5"
    android:versionName="1.1">
    <overlay
        android:targetPackage="{TARGET}"
        android:priority="1000"
        android:isStatic="false" />
    <application
        android:hasCode="false"
        android:label="QF Status Bar Layout" />
</manifest>
''')

        compiled_zip = os.path.join(td, "compiled.zip")
        unsigned_apk = os.path.join(td, "unsigned.apk")

        subprocess.run([AAPT2, "compile", "--dir", res_dir, "-o", compiled_zip], check=True)
        subprocess.run(
            [
                AAPT2, "link",
                "-I", ANDROID_JAR,
                "-I", SYSTEMUI_LINK_APK,
                "--extra-packages", TARGET,
                # aapt2 2.20 silently drops EVERY xml attribute (id/width/
                # textSize...) unless an explicit API level is given.
                "--min-sdk-version", MIN_SDK,
                "--auto-add-overlay",
                # The stock table ships status_bar_icon_size as a *reference* with
                # one entry per size bucket (sw600dp-port, sw710dp-port, ...) and
                # the most specific entry wins over the overlay's default-config
                # value, so the overlay must carry the value in every bucket.
                # Without this flag aapt2 collapses the identical per-config
                # values back into the single () config, which silently loses
                # against the target's bucket entry.
                "--no-resource-deduping",
                "--manifest", manifest_path,
                "-o", unsigned_apk,
                "-R", compiled_zip,
            ],
            check=True,
        )
        if os.path.exists(out_apk):
            os.remove(out_apk)
        sign_apk_v1(unsigned_apk, out_apk)
        print(f"BUILT {os.path.basename(out_apk)} ({os.path.getsize(out_apk)} bytes, {len(files)} res files)")


def build_probe():
    files = {}
    for d in VALUE_DIRS:
        files[f"{d}/dimens.xml"] = PROBE_DIMENS
    files["layout/battery_power_view_layout.xml"] = BATTERY_LAYOUT
    files["layout/status_bar_wifi_group.xml"] = WIFI_LAYOUT
    build_rro(files, OUT_APK)


def build_full():
    """Probe + the far-right recents key removed and a uniform volume row.

    Deliberately does *not* replace status_bar.xml: every view id of the stock
    bar stays in place, so SystemUI's findViewById()/casts keep working.  Only
    the leaf layouts that own an icon are swapped out.
    """
    files = {}
    for d in VALUE_DIRS:
        files[f"{d}/dimens.xml"] = PROBE_DIMENS
    files["layout/battery_power_view_layout.xml"] = BATTERY_LAYOUT
    files["layout/volume_view_layout.xml"] = VOLUME_LAYOUT
    files["layout/status_bar_wifi_group.xml"] = WIFI_LAYOUT
    files["layout/recent_apps.xml"] = HIDDEN_RECENT_APPS
    build_rro(files, OUT_FULL_APK)


def build_redesign():
    """v15: one caption+glyph pair per icon, mirrored around the clock.

    Only two files of the target are replaced wholesale (status_bar.xml,
    quick_status_bar_header_system_icons.xml) plus the leaf layouts that own an
    icon block; every id those layouts carry exists in the stock files with the
    same view class, so SystemUI keeps finding them.

    v15 vs v14: all four glyphs are 16px of ink instead of 22px, the left
    cluster starts with a 32dp spacer (room for the voltage caption to the LEFT
    of the battery glyph) and the right cluster ends with a 30dp spacer (room for
    the SSID caption to the RIGHT of the wifi glyph).  The framework bluetooth
    rune stays in the bar (StatusBarIconView draws it) and is *not* blacklisted;
    com.qf.barlabels only adds the device name next to it.
    """
    files = {}
    for d in VALUE_DIRS:
        files[f"{d}/dimens.xml"] = REDESIGN_DIMENS
    for d in LAYOUT_DIRS:
        files[f"{d}/status_bar.xml"] = STATUS_BAR_LAYOUT
        files[f"{d}/quick_status_bar_header_system_icons.xml"] = QS_HEADER_LAYOUT
        # The two leaf layouts that own the battery / speaker cell.  v14 forgot
        # them, which left the *vendor's* own caption ("13.6V", the volume
        # number) inside the cells - on top of the caption the app draws.  Both
        # now mirror the effective design of the red suite (which ships the same
        # ids and wins on the unit): caption LEFT of a 18dp glyph, 6px apart.
        files[f"{d}/battery_power_view_layout.xml"] = BATTERY_LAYOUT
        files[f"{d}/volume_view_layout.xml"] = VOLUME_LAYOUT
    # status_bar_wifi_group only exists in the default bucket.
    files["layout/status_bar_wifi_group.xml"] = WIFI_LAYOUT
    # The two wifi strength arrays (WifiIcons.WIFI_SIGNAL_STRENGTH), as PNGs in
    # the mdpi bucket - the only drawable flavour this SystemUI actually honours
    # (see _wifi_png).  The XML twins are shipped as well so the vector art stays
    # the single source of truth for the geometry.
    for i in range(5):
        files[WIFI_LEVELS[i]] = wifi_level_drawable(i)
        files[QS_WIFI_LEVELS[i]] = wifi_level_drawable(i, dim=True)
        files[f"drawable-mdpi-v4/stat_sys_wifi_signal_{i}_fully.png"] = _wifi_png(i)
        files[f"drawable-mdpi-v4/ic_qs_wifi_{i}.png"] = _wifi_png(i, dim=True)
    # The bar fill BarTransitions paints behind the bar (stock: a 9-patch in
    # drawable-mdpi-v4) is shipped as a real 9-patch in the bar's own near-black
    # and fully opaque.  The bar owns its 65px: the SSID / bluetooth captions of
    # com.qf.barlabels are drawn *on top of* it by an accessibility overlay (type
    # 2032), and the 20px strip under it (its fallback, type 2038) needs the bar
    # to be opaque as well, so no row of the bar may stay transparent.
    for d in ("drawable", "drawable-mdpi-v4"):
        files[f"{d}/status_background.9.png"] = status_bg_ninepatch(
            color=(5, 5, 7), band=(0, 0))
    # The bar fill itself is painted by SystemUI at runtime (#FA050507 over the
    # whole window), so no drawable override can hand the caption band back to
    # the wallpaper: that is why the captions live *below* the bar (y = 65..85)
    # instead of inside it.
    build_rro(files, OUT_FULL_APK)


def main():
    step = sys.argv[1] if len(sys.argv) > 1 else "probe"
    if step == "probe":
        build_probe()
    elif step == "full":
        build_full()
    elif step == "redesign":
        build_redesign()
    else:
        raise SystemExit(f"unknown step {step!r}")


if __name__ == "__main__":
    main()
