import colorsys
import io
import math
import os
import random
import zipfile
from PIL import Image, ImageDraw, ImageFilter

from build_red_rro_overlays import build_rro

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
OUT_DIR = os.path.join(ROOT, "custom_bars_only")
FH_DIR = os.path.join(OUT_DIR, "from_headunit")

CARSETTINGS_APK = os.path.join(FH_DIR, "QF_CarSettings.apk")
CANBUS_APK = os.path.join(FH_DIR, "QF_Canbus.apk")
SYSTEMUI_APK = os.path.join(FH_DIR, "SystemUIWithLegacyRecents.apk")


def png_bytes(im: Image.Image) -> bytes:
    buf = io.BytesIO()
    im.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def jpg_bytes(im: Image.Image, quality=92) -> bytes:
    buf = io.BytesIO()
    im.convert("RGB").save(buf, format="JPEG", quality=quality, optimize=True)
    return buf.getvalue()


def recolor_blue_to_red(raw_png: bytes, min_pixels=8):
    """Recolor blue/cyan highlights, icons, buttons & toggles to pure #FF0000 red."""
    try:
        im = Image.open(io.BytesIO(raw_png)).convert("RGBA")
    except Exception:
        return None, 0
    px = im.load()
    w, h = im.size
    changed = 0
    for y in range(h):
        for x in range(w):
            r, g, b, a = px[x, y]
            if a > 18:
                hu, s, v = colorsys.rgb_to_hsv(r / 255.0, g / 255.0, b / 255.0)
                deg = hu * 360.0
                if 175.0 <= deg <= 258.0 and s >= 0.28 and (b - r) >= 24:
                    # Pure vivid #FF0000 red keeping luminance & anti-aliased softness
                    nr = min(255, int(round(max(v, 0.85 if s > 0.55 else v) * 255)))
                    ng = int(round((1.0 - min(1.0, s * 1.15)) * nr * 0.22))
                    nb = int(round((1.0 - min(1.0, s * 1.15)) * nr * 0.22))
                    px[x, y] = (nr, ng, nb, a)
                    changed += 1
    if changed < min_pixels:
        return None, 0
    return png_bytes(im), changed


def make_oled_crimson_starfield(w: int, h: int, seed: int = 42) -> bytes:
    """Deep OLED pitch-black (#040405) background with minimal dark crimson red stardust."""
    rng = random.Random(seed)
    im = Image.new("RGB", (w, h), (4, 4, 5))
    px = im.load()
    # Very subtle minimal top-left/bottom-right crimson ambient tint (barely perceptible, stays near-OLED black!)
    for y in range(h):
        yn = y / max(1, h - 1)
        for x in range(w):
            xn = x / max(1, w - 1)
            # Minimal soft radial crimson whisper near center-top
            dx = (xn - 0.55)
            dy = (yn - 0.35)
            dist = math.sqrt(dx * dx + dy * dy)
            glow = max(0.0, 1.0 - dist * 1.65) ** 2.6
            r = min(255, int(4 + glow * 26))
            g = 4
            b = 5
            px[x, y] = (r, g, b)

    # Crisp subtle white + crimson pinprick stars (clean dark OLED aesthetic, zero blue!)
    d = ImageDraw.Draw(im)
    num_stars = (w * h) // 3200
    for _ in range(num_stars):
        sx = rng.randint(0, w - 1)
        sy = rng.randint(0, h - 1)
        bright = rng.randint(45, 165)
        if rng.random() < 0.35:
            # Subtle crimson star
            col = (min(255, int(bright * 1.35)), int(bright * 0.12), int(bright * 0.14))
        else:
            # Subtle cool-neutral white/silver star
            col = (bright, int(bright * 0.94), int(bright * 0.94))
        rad = 1 if rng.random() > 0.12 else 2
        if rad == 1:
            d.point((sx, sy), fill=col)
        else:
            d.ellipse((sx - 1, sy - 1, sx + 1, sy + 1), fill=col)
    return jpg_bytes(im, quality=92)


def make_pill_toggle(w: int, h: int, on: bool) -> bytes:
    """Modern iOS/Tesla pill toggle: blazing #FF0000 red when ON, matte dark #141418 when OFF."""
    S = 4
    W, H = w * S, h * S
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = max(2, int(H * 0.12))
    x0, y0, x1, y1 = pad, pad, W - pad, H - pad
    rad = (y1 - y0) // 2

    if on:
        # Subtle outer red glow
        glow = Image.new("RGBA", (W, H), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        dg.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(255, 0, 0, 120))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=3 * S))
        im = Image.alpha_composite(im, glow)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(235, 0, 0, 255), outline=(255, 45, 45, 255), width=S)
        # Pure white thumb on right
        kr = rad - int(3.5 * S)
        kx = x1 - rad
        ky = (y0 + y1) // 2
        d.ellipse((kx - kr, ky - kr, kx + kr, ky + kr), fill=(255, 255, 255, 255))
    else:
        d.rounded_rectangle((x0, y0, x1, y1), radius=rad, fill=(18, 18, 22, 255), outline=(58, 58, 66, 255), width=int(1.5 * S))
        kr = rad - int(4 * S)
        kx = x0 + rad
        ky = (y0 + y1) // 2
        d.ellipse((kx - kr, ky - kr, kx + kr, ky + kr), fill=(118, 118, 128, 255))

    return png_bytes(im.resize((w, h), Image.Resampling.LANCZOS))


def make_selected_tab_card(w: int, h: int, radius_px: int = 10, left_bar: bool = True) -> bytes:
    """Minimal-gradient deep obsidian crimson selected tab with blazing #FF0000 left accent bar."""
    S = 2
    W, H = w * S, h * S
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = 2 * S if radius_px > 0 else 0
    r = radius_px * S
    # Flat ultra-dark crimson card (minimal gradient!)
    d.rounded_rectangle((pad, pad, W - pad - 1, H - pad - 1), radius=r, fill=(36, 5, 6, 245), outline=(220, 0, 0, 210), width=S)
    if left_bar:
        bw = max(4 * S, int(W * 0.025))
        d.rounded_rectangle((pad, pad, pad + bw, H - pad - 1), radius=min(r, bw // 2), fill=(255, 0, 0, 255))
    return png_bytes(im.resize((w, h), Image.Resampling.LANCZOS))


def make_flat_oled_row(w: int, h: int, bg=(8, 8, 10, 255), divider=(26, 26, 32, 255)) -> bytes:
    """Pure deep OLED flat row background with razor-thin bottom hairline (zero ugly gray gradient!)."""
    im = Image.new("RGBA", (w, h), bg)
    d = ImageDraw.Draw(im)
    d.line((0, h - 1, w - 1, h - 1), fill=divider, width=1)
    return png_bytes(im)


def make_oled_card(w: int, h: int, radius_px: int = 24, fill=(10, 10, 13, 245), border=(34, 34, 42, 255)) -> bytes:
    """Modern deep OLED rounded card with crisp 1.5px hairline border."""
    S = 2
    W, H = w * S, h * S
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = 2
    d.rounded_rectangle((pad, pad, W - pad - 1, H - pad - 1), radius=radius_px * S, fill=fill, outline=border, width=2)
    return png_bytes(im.resize((w, h), Image.Resampling.LANCZOS))


# === MODERN MINIMALIST THIN-STROKE QUICK SETTINGS ICONS (4x supersampled) ===
def make_qs_circle_icon(size: int, kind: str, active: bool) -> bytes:
    S = 4
    W = size * S
    im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
    cx = cy = W // 2
    r_outer = int(W * 0.45)

    # Circle backdrop
    if active:
        glow = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        dg = ImageDraw.Draw(glow)
        dg.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), fill=(255, 0, 0, 110))
        glow = glow.filter(ImageFilter.GaussianBlur(radius=3 * S))
        im = Image.alpha_composite(im, glow)
        d = ImageDraw.Draw(im)
        d.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), fill=(242, 0, 0, 255))
        fg = (255, 255, 255, 255)
    else:
        d = ImageDraw.Draw(im)
        d.ellipse(
            (cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer),
            fill=(18, 18, 23, 255),
            outline=(46, 46, 56, 255),
            width=int(1.6 * S),
        )
        fg = (225, 225, 235, 255)

    sw = max(2, int(2.6 * S))  # Clean thin modern stroke

    if kind == "wifi":
        for frac in (0.24, 0.16, 0.085):
            rr = int(W * frac)
            d.arc((cx - rr, cy - rr + int(W * 0.07), cx + rr, cy + rr + int(W * 0.07)), start=225, end=315, fill=fg, width=sw)
        dr = int(W * 0.032)
        dy = cy + int(W * 0.13)
        d.ellipse((cx - dr, dy - dr, cx + dr, dy + dr), fill=fg)
    elif kind == "bt":
        # Clean minimalist Bluetooth rune
        h2 = int(W * 0.19)
        w2 = int(W * 0.11)
        pts = [
            (cx - w2, cy - h2 // 2),
            (cx + w2, cy + h2 // 2),
            (cx, cy + h2),
            (cx, cy - h2),
            (cx + w2, cy - h2 // 2),
            (cx - w2, cy + h2 // 2),
        ]
        d.line(pts, fill=fg, width=sw, joint="curve")
    elif kind == "screen_off":
        # Minimalist crescent/power standby circle + top bar
        rr = int(W * 0.16)
        d.arc((cx - rr, cy - rr, cx + rr, cy + rr), start=300, end=240, fill=fg, width=sw)
        d.line((cx, cy - int(W * 0.20), cx, cy - int(W * 0.03)), fill=fg, width=sw)
    elif kind == "profile":
        # Clean minimalist user profile silhouette (head + shoulders)
        hr = int(W * 0.085)
        hy = cy - int(W * 0.085)
        d.ellipse((cx - hr, hy - hr, cx + hr, hy + hr), outline=fg, width=sw)
        sw_r = int(W * 0.16)
        sy = cy + int(W * 0.16)
        d.arc((cx - sw_r, sy - int(W * 0.12), cx + sw_r, sy + int(W * 0.12)), start=190, end=350, fill=fg, width=sw)
    elif kind == "data":
        # Modern up/down cellular arrows
        off = int(W * 0.07)
        h2 = int(W * 0.15)
        aw = int(W * 0.055)
        # Up arrow left
        lx = cx - off
        d.line((lx, cy + h2, lx, cy - h2), fill=fg, width=sw)
        d.line((lx - aw, cy - h2 + aw, lx, cy - h2, lx + aw, cy - h2 + aw), fill=fg, width=sw)
        # Down arrow right
        rx = cx + off
        d.line((rx, cy - h2, rx, cy + h2), fill=fg, width=sw)
        d.line((rx - aw, cy + h2 - aw, rx, cy + h2, rx + aw, cy + h2 - aw), fill=fg, width=sw)
    elif kind == "no_sim":
        # Minimalist SIM outline with diagonal slash
        x0, y0 = cx - int(W * 0.12), cy - int(W * 0.16)
        x1, y1 = cx + int(W * 0.12), cy + int(W * 0.16)
        cut = int(W * 0.07)
        poly = [(x0 + cut, y0), (x1, y0), (x1, y1), (x0, y1), (x0, y0 + cut), (x0 + cut, y0)]
        d.line(poly, fill=(150, 150, 162, 255), width=sw)
        d.line((x0 - int(W * 0.04), y0 - int(W * 0.02), x1 + int(W * 0.04), y1 + int(W * 0.02)), fill=(255, 50, 50, 255), width=sw)
    elif kind == "dark":
        # Sleek thin crescent moon
        rr = int(W * 0.17)
        d.ellipse((cx - rr, cy - rr, cx + rr, cy + rr), fill=fg)
        cut_col = (242, 0, 0, 255) if active else (18, 18, 23, 255)
        cr = int(W * 0.155)
        d.ellipse((cx - cr + int(W * 0.075), cy - cr - int(W * 0.055), cx + cr + int(W * 0.075), cy + cr - int(W * 0.055)), fill=cut_col)
    elif kind == "screenshot":
        # Clean viewfinder corners
        b = int(W * 0.16)
        l = int(W * 0.075)
        # Top-left, top-right, bottom-left, bottom-right brackets
        d.line((cx - b, cy - b + l, cx - b, cy - b, cx - b + l, cy - b), fill=fg, width=sw)
        d.line((cx + b - l, cy - b, cx + b, cy - b, cx + b, cy - b + l), fill=fg, width=sw)
        d.line((cx - b, cy + b - l, cx - b, cy + b, cx - b + l, cy + b), fill=fg, width=sw)
        d.line((cx + b - l, cy + b, cx + b, cy + b, cx + b, cy + b - l), fill=fg, width=sw)
        # Center small dot
        dr = int(W * 0.03)
        d.ellipse((cx - dr, cy - dr, cx + dr, cy + dr), fill=(255, 40, 40, 255) if not active else fg)
    elif kind == "clear":
        # Minimalist modern sparkle / clean memory icon (4-point star + small accent star)
        r_big = int(W * 0.18)
        r_in = int(W * 0.045)
        pts = [
            (cx, cy - r_big), (cx + r_in, cy - r_in),
            (cx + r_big, cy), (cx + r_in, cy + r_in),
            (cx, cy + r_big), (cx - r_in, cy + r_in),
            (cx - r_big, cy), (cx - r_in, cy - r_in),
        ]
        d.polygon(pts, fill=fg)
        # Tiny corner spark
        sx, sy = cx + int(W * 0.14), cy - int(W * 0.14)
        sr = int(W * 0.045)
        d.line((sx - sr, sy, sx + sr, sy), fill=fg, width=max(2, sw // 2))
        d.line((sx, sy - sr, sx, sy + sr), fill=fg, width=max(2, sw // 2))
    elif kind == "reboot":
        # Clean circular refresh/restart arrow
        rr = int(W * 0.16)
        d.arc((cx - rr, cy - rr, cx + rr, cy + rr), start=40, end=330, fill=fg, width=sw)
        # Arrowhead at top-right
        ax = cx + int(rr * math.cos(math.radians(-30)))
        ay = cy + int(rr * math.sin(math.radians(-30)))
        ah = int(W * 0.06)
        d.line((ax - ah, ay - int(ah * 0.2), ax, ay, ax - int(ah * 0.15), ay - ah), fill=fg, width=sw)

    return png_bytes(im.resize((size, size), Image.Resampling.LANCZOS))


def make_qs_glyph_icon(w: int, h: int, kind: str, red_accent=False) -> bytes:
    """Modern thin-stroke minimalist header/slider icon (no circle bg)."""
    S = 4
    W, H = w * S, h * S
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    cx, cy = W // 2, H // 2
    m = min(W, H)
    sw = max(2, int(2.6 * S))
    fg = (255, 28, 28, 255) if red_accent else (245, 245, 250, 255)

    if kind == "settings":
        # Ultra-clean modern minimalist gear (8 smooth teeth + inner ring)
        r_in = int(m * 0.14)
        r_mid = int(m * 0.27)
        r_out = int(m * 0.36)
        for k in range(8):
            ang = math.radians(k * 45)
            x1 = cx + int(r_mid * math.cos(ang))
            y1 = cy + int(r_mid * math.sin(ang))
            x2 = cx + int(r_out * math.cos(ang))
            y2 = cy + int(r_out * math.sin(ang))
            d.line((x1, y1, x2, y2), fill=fg, width=int(4.2 * S))
        d.ellipse((cx - r_mid, cy - r_mid, cx + r_mid, cy + r_mid), outline=fg, width=int(3.0 * S))
        d.ellipse((cx - r_in, cy - r_in, cx + r_in, cy + r_in), outline=(255, 0, 0, 255) if not red_accent else fg, width=int(2.2 * S))
    elif kind == "brightness":
        # Clean Apple-style sun (ring + 8 crisp short rays)
        r_c = int(m * 0.18)
        d.ellipse((cx - r_c, cy - r_c, cx + r_c, cy + r_c), outline=fg, width=sw)
        for k in range(8):
            ang = math.radians(k * 45)
            x1 = cx + int(m * 0.27 * math.cos(ang))
            y1 = cy + int(m * 0.27 * math.sin(ang))
            x2 = cx + int(m * 0.38 * math.cos(ang))
            y2 = cy + int(m * 0.38 * math.sin(ang))
            d.line((x1, y1, x2, y2), fill=fg, width=sw)
    elif kind in ("volume", "volume_mute"):
        # Clean minimalist speaker silhouette + waves or red X
        sx = cx - int(W * 0.24)
        poly = [
            (sx, cy - int(H * 0.13)),
            (sx + int(W * 0.13), cy - int(H * 0.13)),
            (sx + int(W * 0.30), cy - int(H * 0.30)),
            (sx + int(W * 0.30), cy + int(H * 0.30)),
            (sx + int(W * 0.13), cy + int(H * 0.13)),
            (sx, cy + int(H * 0.13)),
        ]
        d.polygon(poly, fill=fg)
        if kind == "volume":
            wx = sx + int(W * 0.32)
            for rr in (int(H * 0.17), int(H * 0.30)):
                d.arc((wx - rr, cy - rr, wx + rr, cy + rr), start=-45, end=45, fill=fg, width=sw)
        else:
            mx = cx + int(W * 0.20)
            mr = int(H * 0.16)
            d.line((mx - mr, cy - mr, mx + mr, cy + mr), fill=(255, 0, 0, 255), width=sw)
            d.line((mx - mr, cy + mr, mx + mr, cy - mr), fill=(255, 0, 0, 255), width=sw)

    return png_bytes(im.resize((w, h), Image.Resampling.LANCZOS))


def build_carsettings_rro():
    cs_colors = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- Pure deep OLED black backgrounds (minimal gradient, zero dirty gray) -->
    <color name="app_bg">#ff040405</color>
    <color name="app_bg_style2">#ff040405</color>
    <color name="bgcolor">#ff050507</color>
    <color name="dialog_bg_color">#ff0a0a0d</color>
    <color name="fragment_bg_color">#ee060608</color>
    <color name="side_bar_bg">#ff060608</color>
    <color name="left_panel_bg">#ff070709</color>
    <color name="left_panel_bg_style2">#ff060608</color>
    <color name="left_panel_gradient_start_color">#ff070709</color>
    <color name="left_panel_gradient_center_color">#ff070709</color>
    <color name="left_panel_gradient_end_color">#ff0a0a0d</color>
    <color name="left_panel_gradient_start_color_style2">#ff060608</color>
    <color name="left_panel_gradient_center_color_style2">#ff060608</color>
    <color name="left_panel_gradient_end_color_style2">#ff08080b</color>
    <color name="list_item_normal_color">#dd0a0a0d</color>
    <color name="list_item_split_line_color">#ff1b1b21</color>
    <color name="border_line_color">#ff26262f</color>
    <color name="radio_group_bg_color">#ff08080b</color>
    <color name="radio_btn_normal_color">#ff0a0a0d</color>
    <color name="radio_btn_press_color">#ff260505</color>
    <color name="radio_btn_select_color">#ff260505</color>
    <color name="radio_btn_split_line_color">#ff1a1a20</color>
    <color name="btn_settings_common_normal_color">#cc101014</color>
    <color name="btn_settings_common_press_color">#dd3a0505</color>
    <color name="item_two_btn_normal_color">#ff111116</color>
    <color name="seekbar_background_color">#ff1a1a20</color>
    <color name="home_hover_bg_color">#cc09090c</color>

    <!-- Pure #FF0000 red highlights, accents, toggles, sliders & selected states -->
    <color name="accent_material_dark">#ffff0000</color>
    <color name="accent_material_light">#ffff0000</color>
    <color name="gridview_item_select_color">#ffff0000</color>
    <color name="interface_press_color">#88ff0000</color>
    <color name="radio_btn_text_select_color">#ffff1e1e</color>
    <color name="radio_btn_text_select_color_style2">#ffff0000</color>
    <color name="seekbar_progress_color">#ffff0000</color>
    <color name="seekbar_thumb_color">#ffffffff</color>
    <color name="textpresscolor">#ffff0000</color>
    <color name="focus_line_color">#ffff0000</color>
    <color name="highlighted_text_material_dark">#66ff0000</color>
    <color name="highlighted_text_material_light">#66ff0000</color>
</resources>
'''
    # Inline horizontal battery & volume cells: value on the LEFT of the crisp 20dp icon, vertically centered
    battery_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="wrap_content"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:animateLayoutChanges="true"
    android:paddingStart="2dp"
    android:paddingEnd="2dp">

    <TextView
        android:id="@*com.android.systemui:id/tv_battery_power"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginEnd="5dp"
        android:includeFontPadding="false"
        android:singleLine="true"
        android:fontFamily="sans-serif-medium"
        android:textStyle="bold"
        android:textSize="13sp"
        android:textColor="#fff1f5f9" />

    <ImageView
        android:id="@*com.android.systemui:id/iv_battery_power"
        android:layout_width="18dp"
        android:layout_height="18dp"
        android:src="@*com.android.systemui:drawable/ic_battery_power"
        android:scaleType="fitCenter"
        android:contentDescription="@*com.android.systemui:string/app_name" />
</LinearLayout>
'''
    volume_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="wrap_content"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:animateLayoutChanges="true"
    android:paddingStart="12dp"
    android:paddingEnd="8dp">

    <TextView
        android:id="@*com.android.systemui:id/tv_volume"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginEnd="4dp"
        android:includeFontPadding="false"
        android:singleLine="true"
        android:fontFamily="sans-serif-medium"
        android:textStyle="bold"
        android:textSize="13sp"
        android:textColor="#fff1f5f9" />

    <ImageView
        android:id="@*com.android.systemui:id/iv_volume"
        android:layout_width="18dp"
        android:layout_height="18dp"
        android:src="@*com.android.systemui:drawable/ic_volume"
        android:scaleType="fitCenter"
        android:contentDescription="@*com.android.systemui:string/app_name" />
</LinearLayout>
'''
    files = {
        "values/colors.xml": cs_colors,
        "values-night/colors.xml": cs_colors,
    }

    # Replace blue starry sky themes with obsidian OLED black + subtle crimson starfield!
    files["drawable-mdpi/theme_bg1.jpg"] = make_oled_crimson_starfield(1280, 720, seed=11)
    files["drawable-mdpi/theme_bg2.jpg"] = make_oled_crimson_starfield(1280, 720, seed=22)
    files["drawable-mdpi/theme_bg3.jpg"] = make_oled_crimson_starfield(1024, 600, seed=33)
    files["drawable-mdpi/theme_bg4.jpg"] = make_oled_crimson_starfield(1024, 600, seed=44)
    files["drawable-mdpi/theme_bg5.jpg"] = make_oled_crimson_starfield(1024, 600, seed=55)

    # Modern sleek red/dark toggles
    files["drawable-mdpi/check_box_press.png"] = make_pill_toggle(142, 66, on=True)
    files["drawable-mdpi/check_box_normal.png"] = make_pill_toggle(142, 66, on=False)

    # Selected sidebar & radio cards -> deep crimson OLED + #FF0000 left accent bar
    files["drawable-mdpi/ic_settings_btn_s.png"] = make_selected_tab_card(346, 105, radius_px=12)
    files["drawable-sw710dp/ic_settings_btn_s.png"] = make_selected_tab_card(210, 105, radius_px=12)
    files["drawable-sw720dp/ic_settings_btn_s.png"] = make_selected_tab_card(346, 105, radius_px=12)
    files["drawable-mdpi/ic_settings_btn_s_style3.png"] = make_selected_tab_card(860, 60, radius_px=6)
    files["drawable-mdpi/radio_btn_checked.png"] = make_selected_tab_card(335, 108, radius_px=10)
    files["drawable-mdpi/radio_btn_click.png"] = make_selected_tab_card(335, 108, radius_px=10)

    # Recolor ALL remaining blue PNGs in QF_CarSettings.apk (SWC keys, checkboxes, sliders, etc.)
    recolored_cnt = 0
    with zipfile.ZipFile(CARSETTINGS_APK, "r") as z:
        for info in z.infolist():
            fn = info.filename
            if not (fn.startswith("res/drawable") and fn.endswith(".png") and not fn.endswith(".9.png")):
                continue
            bn = os.path.basename(fn)
            if bn.startswith("abc_"):
                continue
            parts = fn.split("/")
            folder = parts[1].replace("-v4", "").replace("-v8", "").replace("-v13", "")
            key = f"{folder}/{bn}"
            if key in files:
                continue
            out, cnt = recolor_blue_to_red(z.read(fn))
            if out:
                files[key] = out
                recolored_cnt += 1

    print(f"CarSettings: {recolored_cnt} extra blue PNGs recolored -> #FF0000")
    build_rro(
        "com.qf.overlay.carsettings.red",
        "com.qf.carsettings",
        "QF CarSettings OLED Black Red",
        files,
        os.path.join(OUT_DIR, "overlay_carsettings_rood.apk"),
    )


def build_canbus_carinfo_rro():
    cb_colors = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- Pure deep OLED black backgrounds (zero dirty gray / zero blue!) -->
    <color name="app_bg">#ff040405</color>
    <color name="app_top_bg">#ff070709</color>
    <color name="app_upgrade_bg_color">#ff09090c</color>
    <color name="border_line_color">#ff1f1f27</color>
    <color name="car_type_item_bg_color">#ff0b0b0e</color>
    <color name="cartype_confirm_color">#ff1c0404</color>
    <color name="common_day_night_bg_color">#ff040405</color>
    <color name="dialog_bg_color">#ff09090c</color>
    <color name="dsp_item_bg_color">#ff0b0b0e</color>
    <color name="left_panel_bg_color">#ff060608</color>
    <color name="list_item_normal_color">#ff09090c</color>
    <color name="list_item_split_line_color">#ff191920</color>
    <color name="media_player_6disk_parent_color">#ff050507</color>

    <!-- Pure #FF0000 red accents & highlights -->
    <color name="bottom_ac_text_color">#ffff0000</color>
    <color name="lightskyblue">#ffff0000</color>
    <color name="navi_blue_shadow">#ffff2222</color>
    <color name="primarydark">#ffcc0000</color>
    <color name="quick_search_text_color">#ffff0000</color>
</resources>
'''
    ac_enter = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:interpolator="@android:interpolator/decelerate_quint">
    <translate android:fromYDelta="100%" android:toYDelta="0%" android:duration="260" />
    <alpha android:fromAlpha="0.0" android:toAlpha="1.0" android:duration="180" />
</set>
'''
    ac_exit = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:interpolator="@android:interpolator/fast_out_slow_in">
    <translate android:fromYDelta="0%" android:toYDelta="100%" android:duration="200" />
    <alpha android:fromAlpha="1.0" android:toAlpha="0.0" android:duration="180" />
</set>
'''
    # Inline horizontal battery & volume cells: value on the LEFT of the crisp 20dp icon, vertically centered
    battery_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="wrap_content"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:animateLayoutChanges="true"
    android:paddingStart="2dp"
    android:paddingEnd="2dp">

    <TextView
        android:id="@*com.android.systemui:id/tv_battery_power"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginEnd="5dp"
        android:includeFontPadding="false"
        android:singleLine="true"
        android:fontFamily="sans-serif-medium"
        android:textStyle="bold"
        android:textSize="13sp"
        android:textColor="#fff1f5f9" />

    <ImageView
        android:id="@*com.android.systemui:id/iv_battery_power"
        android:layout_width="18dp"
        android:layout_height="18dp"
        android:src="@*com.android.systemui:drawable/ic_battery_power"
        android:scaleType="fitCenter"
        android:contentDescription="@*com.android.systemui:string/app_name" />
</LinearLayout>
'''
    volume_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="wrap_content"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:animateLayoutChanges="true"
    android:paddingStart="12dp"
    android:paddingEnd="8dp">

    <TextView
        android:id="@*com.android.systemui:id/tv_volume"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginEnd="4dp"
        android:includeFontPadding="false"
        android:singleLine="true"
        android:fontFamily="sans-serif-medium"
        android:textStyle="bold"
        android:textSize="13sp"
        android:textColor="#fff1f5f9" />

    <ImageView
        android:id="@*com.android.systemui:id/iv_volume"
        android:layout_width="18dp"
        android:layout_height="18dp"
        android:src="@*com.android.systemui:drawable/ic_volume"
        android:scaleType="fitCenter"
        android:contentDescription="@*com.android.systemui:string/app_name" />
</LinearLayout>
'''
    files = {
        "values/colors.xml": cb_colors,
        "values-night/colors.xml": cb_colors,
        "anim/ac_enter_anim.xml": ac_enter,
        "anim/ac_exit_anim.xml": ac_exit,
        "anim/window_enter_anim.xml": ac_enter,
        "anim/window_exit_anim.xml": ac_exit,
        "anim/slide_in_bottom.xml": ac_enter,
        "anim/slide_out_top.xml": ac_exit,
        # Kill dirty gray gradient rows in Car Info!
        "drawable-mdpi/preference_item_bg.png": make_flat_oled_row(1024, 76),
        # Kill bright blue gradient selected tab in Car Info -> deep crimson OLED + #FF0000 left bar!
        "drawable-mdpi/item_selected.png": make_selected_tab_card(860, 60, radius_px=0, left_bar=True),
        # Modern blazing #FF0000 red ON toggle + matte dark OFF toggle in Car Info!
        "drawable-mdpi/common_checkbox_d.png": make_pill_toggle(120, 50, on=True),
        "drawable-mdpi/common_checkbox_n.png": make_pill_toggle(120, 50, on=False),
    }

    recolored_cnt = 0
    with zipfile.ZipFile(CANBUS_APK, "r") as z:
        for info in z.infolist():
            fn = info.filename
            if not (fn.startswith("res/drawable") and fn.endswith(".png") and not fn.endswith(".9.png")):
                continue
            bn = os.path.basename(fn)
            # Keep parking radar distance colors intact; skip abc_
            if bn.startswith("abc_") or "radar_" in bn or "car_door_" in bn:
                continue
            parts = fn.split("/")
            folder = parts[1].replace("-v4", "").replace("-v8", "").replace("-v13", "")
            key = f"{folder}/{bn}"
            if key in files:
                continue
            out, cnt = recolor_blue_to_red(z.read(fn))
            if out:
                files[key] = out
                recolored_cnt += 1

    print(f"Canbus/CarInfo: {recolored_cnt} blue PNGs recolored -> #FF0000")
    build_rro(
        "com.qf.overlay.canbus.red",
        "com.qf.vehicle",
        "QF CarInfo Canbus OLED Black Red",
        files,
        os.path.join(OUT_DIR, "overlay_canbus_rood.apk"),
    )


def build_systemui_modern_rro():
    sysui_colors = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <color name="accent_material_dark">#ffff0000</color>
    <color name="accent_material_light">#ffff0000</color>
    <color name="biometric_dialog_accent">#ffff0000</color>
    <color name="remote_input_accent">#ffff0000</color>
    <color name="typeClockAccentColor">#ffff0000</color>
    <color name="notification_panel_view_color">#ff040405</color>
    <color name="status_bar_clock_color">#ffffffff</color>
    <color name="system_bar_background_opaque">#00000000</color>
    <color name="system_bar_background_semi_transparent">#00000000</color>
</resources>
'''
    sysui_styles = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- Clean modern sans-serif clock: 20sp in top statusbar, 42sp in expanded Quick Settings header -->
    <style name="TextAppearance.StatusBar.Clock" parent="@android:style/TextAppearance.StatusBar.Icon">
        <item name="android:textSize">19sp</item>
        <item name="android:fontFamily">sans-serif-medium</item>
        <item name="android:letterSpacing">-0.01</item>
        <item name="android:textColor">#ffffffff</item>
    </style>
    <style name="TextAppearance.QS.Status" parent="@android:style/TextAppearance.StatusBar.Icon">
        <item name="android:textSize">17sp</item>
        <item name="android:fontFamily">sans-serif-medium</item>
        <item name="android:letterSpacing">0.03</item>
        <item name="android:textColor">#ffa8a8b4</item>
    </style>
</resources>
'''
    sysui_dimens = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <dimen name="status_bar_clock_size">19sp</dimen>
    <dimen name="status_bar_header_clock_size">19sp</dimen>
    <dimen name="status_bar_icon_drawing_size">15dp</dimen>
    <dimen name="status_bar_icon_size">76dp</dimen>
    <dimen name="signal_icon_size">15dp</dimen>
    <dimen name="status_bar_padding_start">14dp</dimen>
    <dimen name="status_bar_padding_end">14dp</dimen>
    <dimen name="status_bar_left_clock_starting_padding">56dp</dimen>
    <dimen name="status_bar_left_clock_end_padding">12dp</dimen>
    <dimen name="qs_tile_text_size">17sp</dimen>
    <dimen name="qs_header_system_icon_height">65dp</dimen>
</resources>
'''
    # Clean uniform 15dp thin-stroke vector icons for top statusbar (mute, volume, battery, wifi, bluetooth)
    ic_mute_xml = '''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="15dp"
    android:height="15dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffffffff"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:strokeLineJoin="round"
        android:pathData="M11,5L6,9H2v6h4l5,4V5z" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffff2a2a"
        android:strokeWidth="2.0"
        android:strokeLineCap="round"
        android:pathData="M21,9.5l-5,5M16,9.5l5,5" />
</vector>
'''
    ic_volume_xml = '''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="15dp"
    android:height="15dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffffffff"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:strokeLineJoin="round"
        android:pathData="M11,5L6,9H2v6h4l5,4V5z" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffffffff"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:pathData="M15.5,8.5c1.3,1.3 1.3,5.7 0,7M18.8,6c2.4,2.8 2.4,9.2 0,12" />
</vector>
'''
    ic_battery_xml = '''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="15dp"
    android:height="15dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffffffff"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:strokeLineJoin="round"
        android:pathData="M4,7h16a2,2 0 0,1 2,2v8a2,2 0 0,1 -2,2H4a2,2 0 0,1 -2,-2V9a2,2 0 0,1 2,-2zM7,4h3v3H7zM14,4h3v3h-3z" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffff2a2a"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:pathData="M12,10.5v5M9.5,13h5" />
</vector>
'''
    def make_wifi_xml(level: int) -> str:
        c1 = "#ffffffff" if level >= 1 else "#40ffffff"
        c2 = "#ffffffff" if level >= 2 else "#40ffffff"
        c3 = "#ffffffff" if level >= 3 else "#40ffffff"
        c4 = "#ffffffff" if level >= 4 else "#40ffffff"
        return f'''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="15dp"
    android:height="15dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="{c1}"
        android:pathData="M12,19.5m-1.5,0a1.5,1.5 0,1 1,3 0a1.5,1.5 0,1 1,-3 0" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="{c2}"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:pathData="M8.5,15.8c2,-1.9 5,-1.9 7,0" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="{c3}"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:pathData="M5.4,12.5c3.7,-3.5 9.5,-3.5 13.2,0" />
    <path
        android:fillColor="#00000000"
        android:strokeColor="{c4}"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:pathData="M2.4,9.2c5.4,-5.1 13.8,-5.1 19.2,0" />
</vector>
'''
    def make_bt_xml(connected: bool) -> str:
        dot = '#ffff2a2a' if connected else '#00000000'
        return f'''<?xml version="1.0" encoding="utf-8"?>
<vector xmlns:android="http://schemas.android.com/apk/res/android"
    android:width="16dp"
    android:height="16dp"
    android:viewportWidth="24"
    android:viewportHeight="24">
    <path
        android:fillColor="#00000000"
        android:strokeColor="#ffffffff"
        android:strokeWidth="1.9"
        android:strokeLineCap="round"
        android:strokeLineJoin="round"
        android:pathData="M6.5,6.5l11,11L12,22V2l5.5,4.5l-11,11" />
    <path
        android:fillColor="{dot}"
        android:pathData="M3.5,12m-1.5,0a1.5,1.5 0,1 1,3 0a1.5,1.5 0,1 1,-3 0M20.5,12m-1.5,0a1.5,1.5 0,1 1,3 0a1.5,1.5 0,1 1,-3 0" />
</vector>
'''
    # Sleek modern blazing #FF0000 red slider on deep matte #17171D track
    qs_seekbar = '''<?xml version="1.0" encoding="utf-8"?>
<layer-list xmlns:android="http://schemas.android.com/apk/res/android">
    <item android:id="@android:id/background">
        <shape>
            <solid android:color="#ff17171d" />
            <corners android:radius="14dp" />
        </shape>
    </item>
    <item android:id="@android:id/secondaryProgress">
        <shape>
            <solid android:color="#ff26262e" />
            <corners android:radius="14dp" />
        </shape>
    </item>
    <item android:id="@android:id/progress">
        <scale android:scaleWidth="100%">
            <shape>
                <solid android:color="#ffff0000" />
                <corners android:radius="14dp" />
            </shape>
        </scale>
    </item>
</layer-list>
'''

        # The gap between a cell's caption and its glyph is tuned here, because these
    # two files are the cells the bar really inflates: the red overlay wins over
    # the topbar overlay for these ids (measured: the voltage text ends at x=88 and
    # the battery ink starts at x=93, i.e. 4px).  5dp on the voltage and 4dp on the
    # volume give both the same ~6px the SSID and device-name captions of
    # com.qf.barlabels use - the 18dp ImageView keeps ~1px of slack around its ink
    # in fitCenter, so margin plus slack is what the eye measures.
# Inline horizontal battery & volume cells: value on the LEFT of the crisp 20dp icon, vertically centered
    battery_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="wrap_content"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:animateLayoutChanges="true"
    android:paddingStart="2dp"
    android:paddingEnd="2dp">

    <TextView
        android:id="@*com.android.systemui:id/tv_battery_power"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginEnd="5dp"
        android:includeFontPadding="false"
        android:singleLine="true"
        android:fontFamily="sans-serif-medium"
        android:textStyle="bold"
        android:textSize="13sp"
        android:textColor="#fff1f5f9" />

    <ImageView
        android:id="@*com.android.systemui:id/iv_battery_power"
        android:layout_width="18dp"
        android:layout_height="18dp"
        android:src="@*com.android.systemui:drawable/ic_battery_power"
        android:scaleType="fitCenter"
        android:contentDescription="@*com.android.systemui:string/app_name" />
</LinearLayout>
'''
    volume_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="wrap_content"
    android:layout_height="match_parent"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:animateLayoutChanges="true"
    android:paddingStart="12dp"
    android:paddingEnd="8dp">

    <TextView
        android:id="@*com.android.systemui:id/tv_volume"
        android:layout_width="wrap_content"
        android:layout_height="wrap_content"
        android:layout_marginEnd="4dp"
        android:includeFontPadding="false"
        android:singleLine="true"
        android:fontFamily="sans-serif-medium"
        android:textStyle="bold"
        android:textSize="13sp"
        android:textColor="#fff1f5f9" />

    <ImageView
        android:id="@*com.android.systemui:id/iv_volume"
        android:layout_width="18dp"
        android:layout_height="18dp"
        android:src="@*com.android.systemui:drawable/ic_volume"
        android:scaleType="fitCenter"
        android:contentDescription="@*com.android.systemui:string/app_name" />
</LinearLayout>
'''
    qs_header_layout_xml = '''<?xml version="1.0" encoding="utf-8"?>
<LinearLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:id="@*com.android.systemui:id/quick_status_bar_system_icons"
    android:layout_width="match_parent"
    android:layout_height="65dp"
    android:orientation="horizontal"
    android:gravity="center_vertical"
    android:background="#ff000000"
    android:clickable="true"
    android:clipChildren="false"
    android:clipToPadding="false"
    android:paddingStart="20dp"
    android:paddingEnd="20dp">

    <LinearLayout
        android:layout_width="0dp"
        android:layout_height="match_parent"
        android:layout_weight="1"
        android:orientation="horizontal"
        android:gravity="start|center_vertical">

        <com.android.systemui.statusbar.policy.DateView
            android:id="@*com.android.systemui:id/date"
            android:layout_width="wrap_content"
            android:layout_height="wrap_content"
            android:visibility="gone" />
    </LinearLayout>

    <com.android.systemui.statusbar.policy.Clock
        android:id="@*com.android.systemui:id/clock"
        android:layout_width="wrap_content"
        android:layout_height="match_parent"
        android:gravity="center"
        android:singleLine="true"
        android:includeFontPadding="false"
        android:textStyle="bold"
        android:textColor="#ffffffff"
        android:textSize="19sp" />

    <LinearLayout
        android:layout_width="0dp"
        android:layout_height="match_parent"
        android:layout_weight="1"
        android:orientation="horizontal"
        android:gravity="end|center_vertical">

        <ImageView
            android:id="@*com.android.systemui:id/iv_settings"
            android:layout_width="36dp"
            android:layout_height="36dp"
            android:src="@*com.android.systemui:drawable/ic_qs_setting_selector"
            android:scaleType="centerInside" />
    </LinearLayout>
</LinearLayout>
'''
    sysui_strings = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <string name="mobile_data">Choose profile</string>
    <string name="cell_data_off">Tap to select</string>
    <string name="cell_data_off_content_description">com.andrerinas.headunitrevived.CHOOSE_PROFILE</string>
    <string name="mobile_data_disable_title">qf_active_profile_name</string>
</resources>
'''
    files = {
        "values/strings.xml": sysui_strings,
        "values/colors.xml": sysui_colors,
        "values-night/colors.xml": sysui_colors,
        "values/styles.xml": sysui_styles,
        "values/dimens.xml": sysui_dimens,
        "values-sw710dp/dimens.xml": sysui_dimens,
        "values-sw720dp/dimens.xml": sysui_dimens,
        "layout/quick_status_bar_header_system_icons.xml": qs_header_layout_xml,
        "layout-sw600dp-port/quick_status_bar_header_system_icons.xml": qs_header_layout_xml,
        "layout-sw710dp-port/quick_status_bar_header_system_icons.xml": qs_header_layout_xml,
        "layout-sw720dp-port/quick_status_bar_header_system_icons.xml": qs_header_layout_xml,
        "layout-sw768dp-port/quick_status_bar_header_system_icons.xml": qs_header_layout_xml,
        "layout/battery_power_view_layout.xml": battery_layout_xml,
        "layout-sw600dp-port/battery_power_view_layout.xml": battery_layout_xml,
        "layout-sw710dp-port/battery_power_view_layout.xml": battery_layout_xml,
        "layout-sw720dp-port/battery_power_view_layout.xml": battery_layout_xml,
        "layout-sw768dp-port/battery_power_view_layout.xml": battery_layout_xml,
        "layout/volume_view_layout.xml": volume_layout_xml,
        "layout-sw600dp-port/volume_view_layout.xml": volume_layout_xml,
        "layout-sw710dp-port/volume_view_layout.xml": volume_layout_xml,
        "layout-sw720dp-port/volume_view_layout.xml": volume_layout_xml,
        "layout-sw768dp-port/volume_view_layout.xml": volume_layout_xml,
        "drawable/ic_mute.xml": ic_mute_xml,
        "drawable/ic_volume.xml": ic_volume_xml,
        "drawable/ic_battery_power.xml": ic_battery_xml,
        "drawable/stat_sys_wifi_signal_0_fully.xml": make_wifi_xml(0),
        "drawable/stat_sys_wifi_signal_1_fully.xml": make_wifi_xml(1),
        "drawable/stat_sys_wifi_signal_2_fully.xml": make_wifi_xml(2),
        "drawable/stat_sys_wifi_signal_3_fully.xml": make_wifi_xml(3),
        "drawable/stat_sys_wifi_signal_4_fully.xml": make_wifi_xml(4),
        "drawable/stat_sys_wifi_signal_0.xml": make_wifi_xml(0),
        "drawable/stat_sys_wifi_signal_1.xml": make_wifi_xml(1),
        "drawable/stat_sys_wifi_signal_2.xml": make_wifi_xml(2),
        "drawable/stat_sys_wifi_signal_3.xml": make_wifi_xml(3),
        "drawable/stat_sys_wifi_signal_4.xml": make_wifi_xml(4),
        "drawable/stat_sys_data_bluetooth.xml": make_bt_xml(False),
        "drawable/stat_sys_data_bluetooth_connected.xml": make_bt_xml(True),
        "drawable/stat_sys_data_bluetooth_net_connected.xml": make_bt_xml(True),
        "drawable/ic_status_bar_bg.xml": '''<?xml version="1.0" encoding="utf-8"?>
<shape xmlns:android="http://schemas.android.com/apk/res/android">
    <solid android:color="#ff050507" />
</shape>
''',
        "drawable/qs_panel_seekbar.xml": qs_seekbar,
        # Deep OLED matte black cards (kills dirty #252527 gray boxes!)
        "drawable-mdpi/system_wifi_bg.png": make_oled_card(350, 135, radius_px=24),
        "drawable-mdpi/system_volume_bg.png": make_oled_card(806, 287, radius_px=28),
        "drawable-mdpi/ic_qs_bg.png": make_oled_card(1180, 237, radius_px=28),
        # Modern minimalist top bar & slider icons
        "drawable-mdpi/ic_qs_setting_n.png": make_qs_glyph_icon(62, 62, "settings", red_accent=False),
        "drawable-mdpi/ic_qs_setting_d.png": make_qs_glyph_icon(62, 62, "settings", red_accent=True),
        "drawable-mdpi/ic_qs_brightness_n.png": make_qs_glyph_icon(56, 56, "brightness", red_accent=False),
        "drawable-mdpi/ic_qs_brightness_d.png": make_qs_glyph_icon(56, 56, "brightness", red_accent=True),
        "drawable-mdpi/ic_qs_volume_n.png": make_qs_glyph_icon(54, 42, "volume", red_accent=False),
        "drawable-mdpi/ic_qs_volume_d.png": make_qs_glyph_icon(54, 42, "volume", red_accent=True),
        "drawable-mdpi/ic_qs_volume_mute_n.png": make_qs_glyph_icon(54, 42, "volume_mute", red_accent=False),
        "drawable-mdpi/ic_qs_volume_mute_d.png": make_qs_glyph_icon(54, 42, "volume_mute", red_accent=True),
        # Modern minimalist 105x105 Quick Settings tile icons
        "drawable-mdpi/ic_qs_wifi_enable.png": make_qs_circle_icon(105, "wifi", active=True),
        "drawable-mdpi/ic_qs_wifi_disabled.png": make_qs_circle_icon(105, "wifi", active=False),
        "drawable-mdpi/ic_qs_bluetooth_on.png": make_qs_circle_icon(105, "bt", active=True),
        "drawable-mdpi/ic_qs_bluetooth_connect.png": make_qs_circle_icon(105, "bt", active=True),
        "drawable-mdpi/ic_qs_bluetooth_off.png": make_qs_circle_icon(105, "bt", active=False),
        "drawable-mdpi/ic_qs_screen_close_n.png": make_qs_circle_icon(105, "screen_off", active=False),
        "drawable-mdpi/ic_qs_screen_close_d.png": make_qs_circle_icon(105, "screen_off", active=True),
        "drawable-mdpi/ic_qs_screenpretotion_n.png": make_qs_circle_icon(105, "screen_off", active=False),
        "drawable-mdpi/ic_qs_screenpretotion_d.png": make_qs_circle_icon(105, "screen_off", active=True),
        "drawable-mdpi/ic_qs_mobile_data_on_ex.png": make_qs_circle_icon(105, "profile", active=True),
        "drawable-mdpi/ic_qs_mobile_data_off_ex.png": make_qs_circle_icon(105, "profile", active=False),
        "drawable-mdpi/ic_qs_no_sim.png": make_qs_circle_icon(105, "profile", active=False),
        "drawable-mdpi/ic_qs_ui_mode_night_n.png": make_qs_circle_icon(105, "dark", active=False),
        "drawable-mdpi/ic_qs_ui_mode_night_d.png": make_qs_circle_icon(105, "dark", active=True),
        "drawable-mdpi/ic_qs_screenshot_n.png": make_qs_circle_icon(105, "screenshot", active=False),
        "drawable-mdpi/ic_qs_screenshot_d.png": make_qs_circle_icon(105, "screenshot", active=True),
        "drawable-mdpi/ic_qs_clearmemory_n.png": make_qs_circle_icon(105, "clear", active=False),
        "drawable-mdpi/ic_qs_clearmemory_d.png": make_qs_circle_icon(105, "clear", active=True),
        "drawable-mdpi/ic_qs_restart_n.png": make_qs_circle_icon(105, "reboot", active=False),
        "drawable-mdpi/ic_qs_restart_d.png": make_qs_circle_icon(105, "reboot", active=True),
    }

    # Solid OLED #050507 StatusBar background
    sb_bg = png_bytes(Image.new("RGBA", (1, 1), (5, 5, 7, 255)))
    for fld in ("drawable-port", "drawable-port-night"):
        for nm in ("ic_status_bar_bg.png", "ic_status_bar_bg_style2.png", "ic_status_bar_bg_style3.png", "ic_status_bar_bg_style4.png"):
            files[f"{fld}/{nm}"] = sb_bg

    # Modern minimalist 60x60 Power icon (~20dp visual height) + 1x1 transparent Recents (hides tabs icon!)
    def make_topbar_icon(sz, kind, pressed=False):
        if kind == "recents":
            return png_bytes(Image.new("RGBA", (1, 1), (0, 0, 0, 0)))
        S = 4
        W = sz * S
        im = Image.new("RGBA", (W, W), (0, 0, 0, 0))
        d = ImageDraw.Draw(im)
        cx = cy = W // 2
        sw = max(2, int(2.2 * S))
        fg = (255, 0, 0, 255) if pressed else (240, 240, 246, 255)
        rr = int(W * 0.16)
        d.arc((cx - rr, cy - rr, cx + rr, cy + rr), start=305, end=235, fill=fg, width=sw)
        d.line((cx, cy - int(W * 0.19), cx, cy - int(W * 0.03)), fill=(255, 25, 25, 255), width=sw)
        return png_bytes(im.resize((sz, sz), Image.Resampling.LANCZOS))

    pwr_n = make_topbar_icon(60, "power", False)
    pwr_d = make_topbar_icon(60, "power", True)
    rec_n = make_topbar_icon(60, "recents", False)
    rec_d = make_topbar_icon(60, "recents", True)
    for fld in ("drawable-mdpi", "drawable-night-mdpi"):
        files[f"{fld}/ic_key_power.png"] = pwr_n
        files[f"{fld}/ic_key_power_d.png"] = pwr_d
        files[f"{fld}/ic_key_recent.png"] = rec_n
        files[f"{fld}/ic_key_recent_d.png"] = rec_d
    for nm in ("ic_key_power_style2.png", "ic_key_power_style4.png"):
        files[f"drawable-mdpi/{nm}"] = pwr_n
    for nm in ("ic_key_power_d_style2.png", "ic_key_power_d_style4.png"):
        files[f"drawable-mdpi/{nm}"] = pwr_d
    for nm in ("ic_key_recent_style2.png", "ic_key_recent_style4.png"):
        files[f"drawable-mdpi/{nm}"] = rec_n
    for nm in ("ic_key_recent_d_style2.png", "ic_key_recent_d_style4.png"):
        files[f"drawable-mdpi/{nm}"] = rec_d

    build_rro(
        "com.qf.overlay.systemui.red",
        "com.android.systemui",
        "QF Modern OLED Red QuickSettings",
        files,
        os.path.join(OUT_DIR, "overlay_systemui_rood.apk"),
        extra_includes=[SYSTEMUI_APK],
    )


if __name__ == "__main__":
    build_carsettings_rro()
    build_canbus_carinfo_rro()
    build_systemui_modern_rro()
