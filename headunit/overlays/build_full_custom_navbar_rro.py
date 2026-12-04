import io
import os
import zipfile
from PIL import Image

from build_red_rro_overlays import build_rro, make_compact_capsule, make_compact_navbar_bg, make_led_tick

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
ORIG_APK = os.path.join(ROOT, "preloadapp", "QF_NavigationBar_GongBanVS.apk")
CUST_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_GongBanVS_CUSTOM_V1.apk")
OUT_RRO = os.path.join(ROOT, "custom_bars_only", "overlay_navbar_30pct.apk")

# ---------------------------------------------------------------------------
# Ground truth (verified with `dumpsys window` + `aapt2 dump` on the head unit):
#   nav bar window   = 768x54 px @ y970..1024 (density 160 -> 1dp = 1px)
#   active config    = sw710dp  -> EVERY dimen below is written to values/,
#                      values-sw600dp/, values-sw710dp/ and values-sw720dp/
#   icons (6 ImageViews, layout_width/height = dp_h65)   src = btn_*_selector
#        -> icon_home_n / icon_back_n / icon_volup_bt / icon_volud_bt pngs
#        (130x130 png; the app fixes the 65px box in CODE, so dp_h65 in an RRO
#         has no effect - verified on device: 40dp left the glyph at 53x51 px.
#         Icon size is therefore changed by scaling the png ink, see ICON_SCALE)
#   track  = VolumeBarView 372 x volume_progress_parent_height, centered
#        capsule ImageView = volume_progress_parent_widtdh x volume_progress_height
#        ticks LinearLayout 372 x volume_progress_height, 16 x ImageView styled by
#        style/volume_itme_style (dp_h6 x dp_h28, marginLeft item_marginLeft)
#   number = TextView volume_text_size, marginTop = dp_h6, centered on top
# ---------------------------------------------------------------------------
navbar_dimens = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <!-- Volume read-out: 0sp = hidden. The count was fighting the LED ticks for
         space (its textColor #ffcd3700 is a literal in the layout, so it cannot
         be made transparent via RRO - the size can, and 0sp removes it cleanly). -->
    <dimen name="volume_text_size">0sp</dimen>
    <dimen name="ac_volume_textSize">12sp</dimen>
    <dimen name="temp_textSize">10sp</dimen>

    <!-- Track: same 372px width as stock (no layout shift), but a much lower
         glass pill so the bar reads as one slim line. -->
    <dimen name="volume_progress_parent_widtdh">372dp</dimen>
    <dimen name="volume_progress_parent_height">44dp</dimen>
    <dimen name="volume_progress_height">34dp</dimen>
    <dimen name="volume_progress_item_marginLeft">14dp</dimen>

    <!-- LED ticks: 6px wide, 22px tall, 20px pitch -> 16*6 + 15*14 = 306px,
         centered inside the 372px track (33px breathing room per side). -->
    <dimen name="dp_h6">6dp</dimen>
    <dimen name="dp_h28">22dp</dimen>

    <!-- Icons: NOT driven by dp_h65 here. Measured on device the 6 ImageViews
         stay 65x65 whatever dp_h65 says (the app fixes the box in code), so the
         glyph is shrunk by scaling the *ink* of the 130x130 pngs instead (see
         ICON_SCALE below). Box/hitbox therefore stay exactly 65px. -->
</resources>
'''

# ---------------------------------------------------------------------------
# Icon glyph shrink. 40dp in dp_h65 proved inert on device (visible home glyph
# stayed 53x51 px = 0.8 * 65px box), so the png *content* is scaled down and
# re-centred on the original 130x130 transparent canvas. The drawable keeps its
# intrinsic size -> ImageView box, layout and touch target stay untouched while
# the visible glyph becomes 0.66x (home 53x51 -> 35x34 px).
# ---------------------------------------------------------------------------
ICON_SCALE = 0.66
ICON_PNGS = {
    "icon_home_n", "icon_home_d",
    "icon_back_n", "icon_back_d",
    "icon_volup_bt", "icon_volup_click_bt",
    "icon_volud_bt", "icon_volud_click_bt",  # sic: the apk spells volume-down "volud"
}


def shrink_icon(data, scale):
    im = Image.open(io.BytesIO(data)).convert("RGBA")
    w, h = im.size
    nw, nh = max(1, round(w * scale)), max(1, round(h * scale))
    small = im.resize((nw, nh), Image.LANCZOS)
    canvas = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    canvas.paste(small, ((w - nw) // 2, (h - nh) // 2), small)
    buf = io.BytesIO()
    canvas.save(buf, format="PNG", optimize=True)
    return buf.getvalue()

files = {
    "values/dimens.xml": navbar_dimens,
    "values-sw600dp/dimens.xml": navbar_dimens,
    "values-sw710dp/dimens.xml": navbar_dimens,
    "values-sw720dp/dimens.xml": navbar_dimens,
}

with zipfile.ZipFile(ORIG_APK, "r") as zo, zipfile.ZipFile(CUST_APK, "r") as zc:
    orig_map = {i.filename: zo.read(i.filename) for i in zo.infolist() if i.filename.startswith("res/drawable") and i.filename.endswith(".png")}
    for info in zc.infolist():
        fn = info.filename
        if not (fn.startswith("res/drawable") and fn.endswith(".png") and not fn.endswith(".9.png")):
            continue
        cdata = zc.read(fn)
        if orig_map.get(fn) != cdata:
            parts = fn.split("/")
            folder = parts[1].replace("-v4", "").replace("-v8", "")
            files[f"{folder}/{parts[-1]}"] = cdata

# Override bg, capsule & 3-stage LED ticks. All three tick stages share the exact
# same geometry (6x22) and only differ in brightness/glow, so stepping the volume
# never changes the tick size -> no jumping/growing artefacts between steps.
bg_54 = make_compact_navbar_bg(768, 54)
cap_372 = make_compact_capsule(372, 34)
t0 = make_led_tick(0, 6, 22)
t1 = make_led_tick(1, 6, 22)
t2 = make_led_tick(2, 6, 22)
for fld in ("drawable-mdpi", "drawable-night-mdpi"):
    files[f"{fld}/navigation_bar_bg.png"] = bg_54
    files[f"{fld}/bj_vol.png"] = cap_372
    files[f"{fld}/volume.png"] = t0
    files[f"{fld}/volume_click1.png"] = t1
    files[f"{fld}/volume_click2.png"] = t2

# A few bar icons are byte-identical to stock in CUSTOM_V1, so they never made
# it into `files` above (icon_voldown_*). Pull them from the stock apk so that
# every icon the bar can show is scaled, otherwise the down icon stays huge.
have = {fn.rsplit("/", 1)[-1][:-4] for fn in files if fn.startswith("drawable")}
for fn, data in orig_map.items():
    name = fn.rsplit("/", 1)[-1][:-4]
    if name not in ICON_PNGS or name in have:
        continue
    parts = fn.split("/")
    folder = parts[1].replace("-v4", "").replace("-v8", "")
    files[f"{folder}/{parts[-1]}"] = data
    have.add(name)

# shrink the glyph ink of every bar icon the 6 ImageViews can show
shrunk = []
for fn in sorted(files):
    if not fn.startswith("drawable"):
        continue
    base = fn.rsplit("/", 1)[-1][:-4]
    if base in ICON_PNGS:
        files[fn] = shrink_icon(files[fn], ICON_SCALE)
        shrunk.append(fn)
print(f"icon ink shrunk x{ICON_SCALE}: {', '.join(shrunk) or 'NONE FOUND'}")

build_rro(
    "com.qf.overlay.navbar.compact",
    "com.qf.navigationbar",
    "QF Custom Red 30% Compact NavBar",
    files,
    OUT_RRO,
)
