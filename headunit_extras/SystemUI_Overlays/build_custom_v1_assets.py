import os, zipfile, struct, hashlib, base64, subprocess
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
USER_DESIGN = os.path.join(ROOT, "Template", "Mijn_Designs", "02_BottomBar_Volume_768x154.png")
SRC_APK = os.path.join(ROOT, "preloadapp", "QF_NavigationBar_GongBanVS.apk")
RED_DAY = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_day")
RED_NIGHT = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_night")
CUSTOM_DIR = os.path.join(ROOT, "custom_bars_only", "design_assets", "custom_v1")
os.makedirs(CUSTOM_DIR, exist_ok=True)

# 1. Load user's 1536x308 Illustrator export
src = Image.open(USER_DESIGN).convert("RGBA")
assert src.size == (1536, 308), f"Unexpected size: {src.size}"

def extract_white_icon_on_flat(im, box, bg_rgb, target_size=(130, 130), pad_ratio=0.14):
    """Extract crisp anti-aliased white icon from flat dark background using exact luma matte."""
    crop = im.crop(box).convert("RGBA")
    cw, ch = crop.size
    bg_luma = sum(bg_rgb) / 3.0
    out = Image.new("RGBA", (cw, ch), (0, 0, 0, 0))
    spx = crop.load()
    opx = out.load()
    for y in range(ch):
        for x in range(cw):
            r, g, b, _ = spx[x, y]
            luma = (r + g + b) / 3.0
            a = int(round(max(0.0, min(1.0, (luma - bg_luma) / (255.0 - bg_luma))) * 255))
            if a < 4:
                a = 0
            opx[x, y] = (255, 255, 255, a)

    # Center onto a 130x130 canvas preserving EXACT visual size relative to the 65dp (130px @ 2x) slot!
    # In volume_view.xml, each icon ImageView is 65dp x 65dp (which is 130x130 in 2x space).
    canvas = Image.new("RGBA", target_size, (0, 0, 0, 0))
    tw, th = target_size
    if cw > tw or ch > th:
        sc = min(tw / cw, th / ch)
        out = out.resize((max(1, int(round(cw * sc))), max(1, int(round(ch * sc)))), Image.Resampling.LANCZOS)
        cw, ch = out.size
    canvas.alpha_composite(out, ((tw - cw) // 2, (th - ch) // 2))
    return canvas

def make_pressed_red(icon_white, red_rgb=(255, 0, 0)):
    """Create blazing pure red pressed state with subtle soft red neon glow."""
    w, h = icon_white.size
    _, _, _, a = icon_white.split()
    red_solid = Image.merge("RGBA", (
        Image.new("L", (w, h), red_rgb[0]),
        Image.new("L", (w, h), red_rgb[1]),
        Image.new("L", (w, h), red_rgb[2]),
        a
    ))
    glow = red_solid.filter(ImageFilter.GaussianBlur(radius=4))
    # Tone glow alpha slightly
    gr, gg, gb, ga = glow.split()
    ga = ga.point(lambda v: int(v * 0.65))
    glow = Image.merge("RGBA", (gr, gg, gb, ga))
    res = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    res.alpha_composite(glow)
    res.alpha_composite(red_solid)
    return res

# Exact measured icon boxes from 1536x308:
# HOME: (59,104)..(162,203) on (12,12,12)
# VOL_DOWN: (255,107)..(340,201) on (5,5,5)
# VOL_UP: (1180,107)..(1295,201) on (5,5,5)
# BACK: (1374,126)..(1475,181) on (12,12,12)
home_n = extract_white_icon_on_flat(src, (52, 98, 170, 210), (12, 12, 12), (130, 130))
back_n = extract_white_icon_on_flat(src, (1368, 118, 1484, 190), (12, 12, 12), (130, 130))
vold_n = extract_white_icon_on_flat(src, (248, 100, 348, 208), (5, 5, 5), (130, 130))
volu_n = extract_white_icon_on_flat(src, (1172, 100, 1302, 208), (5, 5, 5), (130, 130))

home_d = make_pressed_red(home_n)
back_d = make_pressed_red(back_n)
vold_d = make_pressed_red(vold_n)
volu_d = make_pressed_red(volu_n)

# 2. Clean background (erase the 4 white icons cleanly, keep exact angled side wings & crisp border!)
bg_2x = src.copy()
bd = ImageDraw.Draw(bg_2x)
bd.rectangle([48, 92, 176, 216], fill=(12, 12, 12, 255))
bd.rectangle([1362, 112, 1490, 196], fill=(12, 12, 12, 255))
bd.rectangle([240, 92, 358, 216], fill=(5, 5, 5, 255))
bd.rectangle([1166, 92, 1308, 216], fill=(5, 5, 5, 255))
bg_1x = bg_2x.resize((768, 154), Image.Resampling.LANCZOS)

# 3. Sleek matching OLED Volume Slider track (bj_vol.png: 372x48)
# Draw at 4x supersampling for razor-sharp curves & hairline border!
def make_vol_track():
    S = 4
    w, h = 372 * S, 48 * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    pad = 2 * S
    # Matte charcoal capsule (#0E0E0E) with crisp hairline border (#262626) matching the wing edges!
    d.rounded_rectangle([pad, pad, w - pad - 1, h - pad - 1], radius=(h - 2*pad)//2, fill=(14, 14, 14, 255), outline=(42, 42, 42, 255), width=S)
    return im.resize((372, 48), Image.Resampling.LANCZOS)

# 4. Sleek matching Volume Segments (check original PNG size first!)
with zipfile.ZipFile(SRC_APK) as z:
    orig_vol_sz = Image.open(z.open("res/drawable-night-mdpi-v8/volume.png")).size
    orig_vol1_sz = Image.open(z.open("res/drawable-night-mdpi-v8/volume_click1.png")).size
    orig_vol2_sz = Image.open(z.open("res/drawable-night-mdpi-v8/volume_click2.png")).size
    print("Original volume segment sizes:", orig_vol_sz, orig_vol1_sz, orig_vol2_sz)

def make_vol_bar(size, mode):
    """Draw sleek rounded vertical LED pill bar at 4x supersampling.
    mode='off'  -> sleek matte dark grey (#222222)
    mode='half' -> smooth easing step: 65% warm glowing red (#C80000) with soft bloom
    mode='full' -> 100% blazing pure red (#FF0000) with bright core & subtle neon glow
    """
    S = 4
    tw, th = size
    w, h = tw * S, th * S
    im = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    # Centered slim sleek pill (leaves breathing room for neon glow)
    bw = max(4 * S, int(w * 0.42))
    bh = max(10 * S, int(h * 0.72))
    x0 = (w - bw) // 2
    y0 = (h - bh) // 2
    rad = bw // 2

    if mode == "off":
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=rad, fill=(34, 34, 38, 255))
    elif mode == "half":
        # Soft easing transition step!
        glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow_layer)
        gd.rounded_rectangle([x0 - S, y0 - S, x0 + bw + S, y0 + bh + S], radius=rad + S, fill=(210, 0, 0, 120))
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=3 * S))
        im.alpha_composite(glow_layer)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=rad, fill=(195, 0, 0, 235))
    else: # full
        glow_layer = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        gd = ImageDraw.Draw(glow_layer)
        gd.rounded_rectangle([x0 - 2*S, y0 - S, x0 + bw + 2*S, y0 + bh + S], radius=rad + S, fill=(255, 0, 0, 175))
        glow_layer = glow_layer.filter(ImageFilter.GaussianBlur(radius=4 * S))
        im.alpha_composite(glow_layer)
        d = ImageDraw.Draw(im)
        d.rounded_rectangle([x0, y0, x0 + bw, y0 + bh], radius=rad, fill=(255, 0, 0, 255))
        # Subtle crisp highlight down the center for glass/LED look
        ix = max(1, bw // 4)
        d.rounded_rectangle([x0 + ix, y0 + 2*S, x0 + bw - ix, y0 + bh - 2*S], radius=max(1, (bw - 2*ix)//2), fill=(255, 60, 60, 110))

    return im.resize((tw, th), Image.Resampling.LANCZOS)

bj_vol = make_vol_track()
vol_off = make_vol_bar(orig_vol_sz, "off")
vol_half = make_vol_bar(orig_vol1_sz, "half")
vol_full = make_vol_bar(orig_vol2_sz, "full")

# Save all custom assets into CUSTOM_DIR for inspection
saves = {
    "navigation_bar_bg.png": bg_1x,
    "navigation_bar_bg_style2.png": bg_1x,
    "navigation_bar_bg_style3.png": bg_1x,
    "icon_home_n.png": home_n,
    "icon_home_d.png": home_d,
    "icon_back_n.png": back_n,
    "icon_back_d.png": back_d,
    "icon_volud_bt.png": vold_n,
    "icon_volud_click_bt.png": vold_d,
    "icon_volup_bt.png": volu_n,
    "icon_volup_click_bt.png": volu_d,
    "bj_vol.png": bj_vol,
    "volume.png": vol_off,
    "volume_click1.png": vol_half,
    "volume_click2.png": vol_full,
}
for name, im in saves.items():
    im.save(os.path.join(CUSTOM_DIR, name))
print(f"Saved {len(saves)} crisp custom_v1 assets to {CUSTOM_DIR}")
