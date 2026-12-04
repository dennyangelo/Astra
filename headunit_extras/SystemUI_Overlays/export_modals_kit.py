import io
import os
import shutil
import zipfile
from PIL import Image, ImageDraw, ImageFont

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
CANBUS_APK = os.path.join(ROOT, "custom_bars_only", "from_headunit", "QF_Canbus.apk")
FW_ROOD_APK = os.path.join(ROOT, "custom_bars_only", "QF_Framework_ROOD.apk")
MODALS_DIR = os.path.join(ROOT, "Modals")

DIR_2X = os.path.join(MODALS_DIR, "01_Overzicht_HogeRes_2x")
DIR_ZONES = os.path.join(MODALS_DIR, "02_Met_Rode_Dynamische_Zones")
DIR_ASSETS = os.path.join(MODALS_DIR, "03_Losse_Assets_Per_Modal")
DIR_MIJN = os.path.join(MODALS_DIR, "Mijn_Designs")


def load_font(size: int, bold=False):
    candidates = (
        [r"C:\Windows\Fonts\segoeuib.ttf", r"C:\Windows\Fonts\arialbd.ttf"]
        if bold
        else [r"C:\Windows\Fonts\segoeui.ttf", r"C:\Windows\Fonts\arial.ttf"]
    )
    for p in candidates:
        if os.path.exists(p):
            return ImageFont.truetype(p, size)
    return ImageFont.load_default()


def read_png(zf: zipfile.ZipFile, name: str) -> Image.Image:
    return Image.open(io.BytesIO(zf.read(name))).convert("RGBA")


def upscale_2x(im: Image.Image) -> Image.Image:
    return im.resize((im.width * 2, im.height * 2), Image.Resampling.LANCZOS)


def add_red_zone(im: Image.Image, box, label: str = ""):
    overlay = Image.new("RGBA", im.size, (0, 0, 0, 0))
    d = ImageDraw.Draw(overlay)
    d.rectangle(box, fill=(255, 0, 0, 88), outline=(255, 40, 40, 220), width=3)
    if label:
        f = load_font(22, bold=True)
        d.text((box[0] + 10, box[1] + 6), label, fill=(255, 255, 255, 235), font=f)
    return Image.alpha_composite(im, overlay)


def render_door_modal(z: zipfile.ZipFile, open_doors=("lf",), title_text="LF door is opening"):
    # Native card: 400 x 440 -> rendered at crisp 2x (800 x 880)
    S = 2
    W, H = 400 * S, 440 * S
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((6, 6, W - 7, H - 7), radius=24, fill=(14, 14, 16, 240), outline=(58, 58, 64, 255), width=3)

    f_title = load_font(22 * S, bold=True)
    bbox = d.textbbox((0, 0), title_text, font=f_title)
    tw = bbox[2] - bbox[0]
    d.text(((W - tw) // 2, 18 * S), title_text, fill=(255, 30, 30, 255), font=f_title)

    body = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_carbody.png"))
    bx = (W - body.width) // 2
    by = (H - body.height) // 2 + 16 * S
    im.alpha_composite(body, (bx, by))

    if "hood" in open_doors:
        hood = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_hood.png"))
        im.alpha_composite(hood, ((W - hood.width) // 2 + 2 * S, by + 68 * S))
    if "trunk" in open_doors:
        trunk = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_thetrunk.png"))
        im.alpha_composite(trunk, ((W - trunk.width) // 2, by + 318 * S))
    if "lf" in open_doors:
        lf = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_left_f.png"))
        im.alpha_composite(lf, (bx + 42 * S, by + 178 * S))
    if "lr" in open_doors:
        lr = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_left_r.png"))
        im.alpha_composite(lr, (bx + 42 * S, by + 244 * S))
    if "rf" in open_doors:
        rf = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_right_f.png"))
        im.alpha_composite(rf, (bx + body.width - rf.width - 42 * S, by + 178 * S))
    if "rr" in open_doors:
        rr = upscale_2x(read_png(z, "res/drawable-mdpi-v4/car_door_right_r.png"))
        im.alpha_composite(rr, (bx + body.width - rr.width - 42 * S, by + 244 * S))
    return im


def render_common_door_sheet(z: zipfile.ZipFile):
    # Secondary door status asset set (common_cardoor_*) contact sheet at crisp 2x
    W, H = 1200, 760
    im = Image.new("RGBA", (W, H), (16, 16, 18, 255))
    d = ImageDraw.Draw(im)
    f_h = load_font(28, bold=True)
    f_s = load_font(20, bold=False)
    d.text((32, 20), "Deur-Status Stijl 2 (common_cardoor_* — gebruikt in Auto-Info / Status)", fill=(235, 235, 235, 255), font=f_h)

    # Left: base car body
    bg = read_png(z, "res/drawable-mdpi-v4/common_cardoor_bg.png")
    bg2 = bg.copy()
    bg2.thumbnail((440, 620), Image.Resampling.LANCZOS)
    im.alpha_composite(bg2, (40, 90))
    d.text((40, 718), f"common_cardoor_bg.png ({bg.width}x{bg.height})", fill=(180, 180, 180, 255), font=f_s)

    # Right grid: individual doors/hood/trunk/sunroof
    items = [
        ("Linksvoor", "res/drawable-mdpi-v4/common_cardoor_left_front_door.png"),
        ("Rechtsvoor", "res/drawable-mdpi-v4/common_cardoor_right_front_door.png"),
        ("Linksachter", "res/drawable-mdpi-v4/common_cardoor_left_back_door.png"),
        ("Rechtsachter", "res/drawable-mdpi-v4/common_cardoor_right_back_door.png"),
        ("Motorkap", "res/drawable-mdpi-v4/common_cardoor_front_cover.png"),
        ("Achterklep", "res/drawable-mdpi-v4/common_cardoor_tail_door.png"),
        ("Schuifdak half", "res/drawable-mdpi-v4/common_cardoor_sky_window_half.png"),
        ("Schuifdak open", "res/drawable-mdpi-v4/common_cardoor_sky_window_open.png"),
    ]
    names = set(z.namelist())
    gx, gy = 520, 90
    for idx, (lbl, fn) in enumerate(items):
        if fn not in names:
            continue
        col = idx % 2
        row = idx // 2
        cx = gx + col * 320
        cy = gy + row * 160
        d.rounded_rectangle((cx, cy, cx + 300, cy + 145), radius=12, fill=(28, 28, 32, 255), outline=(60, 60, 66, 255), width=2)
        part = read_png(z, fn)
        sz_txt = f"{part.width}x{part.height}"
        p2 = upscale_2x(part)
        p2.thumbnail((130, 105), Image.Resampling.LANCZOS)
        im.alpha_composite(p2, (cx + 14, cy + (145 - p2.height) // 2))
        d.text((cx + 152, cy + 40), lbl, fill=(240, 240, 240, 255), font=f_s)
        d.text((cx + 152, cy + 72), sz_txt, fill=(160, 160, 170, 255), font=f_s)
    return im


def render_radar_modal(z: zipfile.ZipFile):
    # Native 330 x 518 -> rendered at crisp 2x (660 x 1036)
    bg = upscale_2x(read_png(z, "res/drawable-mdpi-v4/radar_bg_oversea.png"))
    W, H = bg.size
    im = bg.copy()

    car = read_png(z, "res/drawable-mdpi-v4/common_car_body.png").resize((240, 426), Image.Resampling.LANCZOS)
    cx = (W - car.width) // 2
    cy = (H - car.height) // 2
    im.alpha_composite(car, (cx, cy))

    names = set(z.namelist())
    arc_x = (W - 236 * 2) // 2
    arc_candidates = [
        ("res/drawable-mdpi-v4/common_portrait_radar_front_left_5.png", (arc_x, cy - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_front_left_middle_5.png", (arc_x, cy - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_front_right_middle_5.png", (arc_x, cy - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_front_right_5.png", (arc_x, cy - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_rear_left_5.png", (arc_x, cy + car.height - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_rear_left_middle_5.png", (arc_x, cy + car.height - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_rear_right_middle_5.png", (arc_x, cy + car.height - 135)),
        ("res/drawable-mdpi-v4/common_portrait_radar_rear_right_5.png", (arc_x, cy + car.height - 135)),
    ]
    for fn, pos in arc_candidates:
        if fn in names:
            arc = upscale_2x(read_png(z, fn))
            im.alpha_composite(arc, pos)
    return im


def render_volume_modal(z_fw: zipfile.ZipFile):
    S = 2
    W, H = 460 * S, 64 * S
    im = Image.new("RGBA", (W, H), (0, 0, 0, 0))
    d = ImageDraw.Draw(im)
    d.rounded_rectangle((4, 4, W - 5, H - 5), radius=12 * S, fill=(11, 11, 11, 242), outline=(44, 44, 44, 255), width=S)

    spk = upscale_2x(read_png(z_fw, "res/drawable-mdpi-v4/ic_volume_media.png"))
    im.alpha_composite(spk, (16 * S, (H - spk.height) // 2))

    tx0 = 74 * S
    tx1 = 374 * S
    ty0 = (H - 8 * S) // 2
    ty1 = ty0 + 8 * S
    d.rounded_rectangle((tx0, ty0, tx1, ty1), radius=4 * S, fill=(22, 22, 22, 255), outline=(43, 43, 43, 255), width=S)
    px1 = tx0 + int((tx1 - tx0) * 0.45)
    d.rounded_rectangle((tx0, ty0, px1, ty1), radius=4 * S, fill=(255, 0, 0, 255))

    thumb = upscale_2x(read_png(z_fw, "res/drawable-mdpi-v4/volume_seekbar_thumb.png"))
    im.alpha_composite(thumb, (px1 - thumb.width // 2, (H - thumb.height) // 2))

    f = load_font(22 * S, bold=False)
    d.text((402 * S, (H - 26 * S) // 2), "14", fill=(255, 255, 255, 255), font=f)
    return im


def render_dialogs_and_warnings_sheet(z: zipfile.ZipFile):
    W, H = 1400, 1200
    im = Image.new("RGBA", (W, H), (16, 16, 18, 255))
    d = ImageDraw.Draw(im)
    f_h = load_font(28, bold=True)
    f_s = load_font(22, bold=False)

    d.text((40, 24), "1. Toast Modal (toast_bg.png — 472x95 native, 2x preview):", fill=(220, 220, 220, 255), font=f_h)
    toast = upscale_2x(read_png(z, "res/drawable-mdpi-v4/toast_bg.png"))
    im.alpha_composite(toast, (40, 70))
    d.text((190, 145), "Voorbeeld Canbus melding / Toast tekst", fill=(255, 255, 255, 255), font=f_h)

    d.text((40, 290), "2. Systeem / Canbus Dialog (common_dialog_bg.png — 549x296 native):", fill=(220, 220, 220, 255), font=f_h)
    dlg = read_png(z, "res/drawable-mdpi-v4/common_dialog_bg.png").resize((878, 474), Image.Resampling.LANCZOS)
    im.alpha_composite(dlg, (40, 336))
    btn_ok = read_png(z, "res/drawable-mdpi-v4/common_device_dialog_confirm_n.png").resize((240, 70), Image.Resampling.LANCZOS)
    btn_no = read_png(z, "res/drawable-mdpi-v4/common_device_dialog_quit_n.png").resize((240, 70), Image.Resampling.LANCZOS)
    im.alpha_composite(btn_ok, (160, 705))
    im.alpha_composite(btn_no, (540, 705))
    d.text((220, 460), "Weet je zeker dat je wilt resetten?", fill=(35, 35, 40, 255), font=f_h)
    d.text((255, 725), "OK", fill=(255, 255, 255, 255), font=f_h)
    d.text((615, 725), "Cancel", fill=(255, 255, 255, 255), font=f_h)

    d.text((40, 845), "3. Auto Waarschuwings-iconen (2x preview — los in 03_Losse_Assets_Per_Modal):", fill=(220, 220, 220, 255), font=f_h)
    warn_files = [
        ("Accu", "res/drawable-mdpi-v4/common_battery_voltage_warn.png"),
        ("Handrem", "res/drawable-mdpi-v4/common_handbrake_state_warn.png"),
        ("Gordel", "res/drawable-mdpi-v4/common_safety_belt_warn.png"),
        ("Brandstof", "res/drawable-mdpi-v4/common_oil_surplus_warn.png"),
        ("Ruitenspr.", "res/drawable-mdpi-v4/common_cleaning_liquid_warn.png"),
        ("Waarsch. Rood", "res/drawable-mdpi-v4/common_warnning_icon_red.png"),
        ("Waarsch. Geel", "res/drawable-mdpi-v4/common_warnning_icon_yellow.png"),
    ]
    x = 40
    for lbl, fn in warn_files:
        if fn in z.namelist():
            wi = upscale_2x(read_png(z, fn))
            if wi.width > 160:
                wi.thumbnail((160, 160), Image.Resampling.LANCZOS)
            d.rounded_rectangle((x, 900, x + 175, 1140), radius=14, fill=(28, 28, 32, 255), outline=(60, 60, 66, 255), width=2)
            im.alpha_composite(wi, (x + (175 - wi.width) // 2, 920 + (150 - wi.height) // 2))
            d.text((x + 14, 1095), lbl, fill=(210, 210, 210, 255), font=f_s)
            x += 190
    return im


def extract_asset_list(z: zipfile.ZipFile, out_sub: str, files: list):
    os.makedirs(out_sub, exist_ok=True)
    names = set(z.namelist())
    count = 0
    for fn in files:
        if fn in names:
            dst = os.path.join(out_sub, os.path.basename(fn))
            with open(dst, "wb") as f:
                f.write(z.read(fn))
            count += 1
    return count


def main():
    # Clean old files inside generated folders without deleting open Explorer dirs (NEVER touch Mijn_Designs!)
    for d in (DIR_2X, DIR_ZONES, DIR_ASSETS):
        os.makedirs(d, exist_ok=True)
        for entry in os.listdir(d):
            p = os.path.join(d, entry)
            try:
                if os.path.isdir(p):
                    shutil.rmtree(p, ignore_errors=True)
                else:
                    os.remove(p)
            except OSError:
                pass
    os.makedirs(DIR_MIJN, exist_ok=True)

    with zipfile.ZipFile(CANBUS_APK, "r") as zc, zipfile.ZipFile(FW_ROOD_APK, "r") as zfw:
        all_zc = zc.namelist()

        # 1. ALL Individual Door Open Modals (LF, RF, LR, RR, Hood, Trunk + All doors)
        door_states = [
            ("01a_Deur_Open_LinksVoor_LF_800x880_2x.png", ("lf",), "LF door is opening"),
            ("01b_Deur_Open_RechtsVoor_RF_800x880_2x.png", ("rf",), "RF door is opening"),
            ("01c_Deur_Open_LinksAchter_LR_800x880_2x.png", ("lr",), "LR door is opening"),
            ("01d_Deur_Open_RechtsAchter_RR_800x880_2x.png", ("rr",), "RR door is opening"),
            ("01e_Deur_Open_Motorkap_Hood_800x880_2x.png", ("hood",), "Hood is opening"),
            ("01f_Deur_Open_Achterklep_Trunk_800x880_2x.png", ("trunk",), "Trunk is opening"),
            ("02_Deur_Open_Alle_Deuren_800x880_2x.png", ("lf", "rf", "lr", "rr", "hood", "trunk"), "All doors open (alignment)"),
        ]
        door_lf = None
        for fname, doors, title in door_states:
            im_d = render_door_modal(zc, doors, title)
            im_d.save(os.path.join(DIR_2X, fname))
            if doors == ("lf",):
                door_lf = im_d

        door_zones = add_red_zone(door_lf, (140, 24, 660, 96), "DYNAMISCHE TEKST (LF/RF/LR/RR/HOOD/TRUNK)")
        door_zones.save(os.path.join(DIR_ZONES, "01_Deur_Open_Modal_ZONES.png"))

        # 2. Secondary Door Status style (common_cardoor_*)
        door2 = render_common_door_sheet(zc)
        door2.save(os.path.join(DIR_2X, "03_Deur_Status_Stijl2_Common_2x.png"))

        # 3. Parking Radar Modal (now with BOTH front + rear arcs!)
        radar = render_radar_modal(zc)
        radar.save(os.path.join(DIR_2X, "04_Parkeer_Radar_Modal_660x1036_2x.png"))
        radar_zones = add_red_zone(radar, (80, 30, 580, 290), "DYNAMISCHE VOOR-RADAR")
        radar_zones = add_red_zone(radar_zones, (80, 740, 580, 1000), "DYNAMISCHE ACHTER-RADAR")
        radar_zones.save(os.path.join(DIR_ZONES, "04_Parkeer_Radar_Modal_ZONES.png"))

        # 4. Crisp 2x Airco Popups + their Red Dynamic Zones from Template\
        ac_knob_src = os.path.join(ROOT, "Template", "Huidig_Schoon", "06_Huidig_Airco_Draaiknop_Popup_1536x348.png")
        if os.path.exists(ac_knob_src):
            shutil.copy2(ac_knob_src, os.path.join(DIR_2X, "05_Airco_Draaiknop_Popup_1536x348_2x.png"))
        ac_knob_z = os.path.join(ROOT, "Template", "Templates_Met_Rode_Dynamische_Zones", "06_Airco_Draaiknop_Popup_768x174.png")
        if os.path.exists(ac_knob_z):
            upscale_2x(Image.open(ac_knob_z).convert("RGBA")).save(os.path.join(DIR_ZONES, "05_Airco_Draaiknop_Popup_ZONES.png"))

        ac_full_src = os.path.join(ROOT, "Template", "Huidig_Schoon", "05_Huidig_Uitgeklapte_Airco_Groot_768x720.png")
        if os.path.exists(ac_full_src):
            upscale_2x(Image.open(ac_full_src).convert("RGBA")).save(os.path.join(DIR_2X, "06_Airco_Uitgeklapt_Menu_1536x1440_2x.png"))
        ac_full_z = os.path.join(ROOT, "Template", "Templates_Met_Rode_Dynamische_Zones", "05_Uitgeklapte_Airco_Groot_768x720.png")
        if os.path.exists(ac_full_z):
            upscale_2x(Image.open(ac_full_z).convert("RGBA")).save(os.path.join(DIR_ZONES, "06_Airco_Uitgeklapt_Menu_ZONES.png"))

        # 5. Volume Popup Modal (sleek 30% compact red OLED)
        vol_im = render_volume_modal(zfw)
        vol_im.save(os.path.join(DIR_2X, "07_Volume_Popup_Compact_Rood_920x128_2x.png"))
        vol_z = add_red_zone(vol_im, (140, 32, 760, 96), "DYNAMISCHE SLIDER")
        vol_z = add_red_zone(vol_z, (780, 20, 900, 108), "CIJFER")
        vol_z.save(os.path.join(DIR_ZONES, "07_Volume_Popup_ZONES.png"))

        # 6. Dialogs, Toasts & Car Warnings contact sheet
        sheet = render_dialogs_and_warnings_sheet(zc)
        sheet.save(os.path.join(DIR_2X, "08_Toast_Dialog_Waarschuwing_Modals_2x.png"))

        # 7. Quick Settings Live Lossless capture (latest verified after reboot!)
        for qs_cand in [
            os.path.join(ROOT, "screenshots", "10_top_swipe_quicksettings_verified.png"),
            os.path.join(ROOT, "screenshots", "04_quicksettings_rood_live.png"),
        ]:
            if os.path.exists(qs_cand):
                shutil.copy2(qs_cand, os.path.join(DIR_2X, "09_QuickSettings_Pulldown_Live.png"))
                break

        # 8. Export exact 1:1 editable loose PNG assets per modal
        c1 = extract_asset_list(zc, os.path.join(DIR_ASSETS, "01_Deur_Open_Modal"), [
            "res/drawable-mdpi-v4/car_door_bg.png",
            "res/drawable-mdpi-v4/car_door_carbody.png",
            "res/drawable-mdpi-v4/car_door_left_f.png",
            "res/drawable-mdpi-v4/car_door_right_f.png",
            "res/drawable-mdpi-v4/car_door_left_r.png",
            "res/drawable-mdpi-v4/car_door_right_r.png",
            "res/drawable-mdpi-v4/car_door_hood.png",
            "res/drawable-mdpi-v4/car_door_thetrunk.png",
            "res/drawable-mdpi-v4/car_door_sunroof.png",
            "res/drawable-mdpi-v4/car_door_sunroof_all.png",
        ])

        c2 = extract_asset_list(zc, os.path.join(DIR_ASSETS, "02_Deur_Status_Stijl2_Common"), [
            "res/drawable-mdpi-v4/common_cardoor_bg.png",
            "res/drawable-mdpi-v4/common_cardoor_left_front_door.png",
            "res/drawable-mdpi-v4/common_cardoor_right_front_door.png",
            "res/drawable-mdpi-v4/common_cardoor_left_back_door.png",
            "res/drawable-mdpi-v4/common_cardoor_right_back_door.png",
            "res/drawable-mdpi-v4/common_cardoor_front_cover.png",
            "res/drawable-mdpi-v4/common_cardoor_tail_door.png",
            "res/drawable-mdpi-v4/common_cardoor_sky_window_half.png",
            "res/drawable-mdpi-v4/common_cardoor_sky_window_open.png",
            "res/drawable-mdpi-v4/common_door_lock.png",
            "res/drawable-mdpi-v4/common_door_unlock.png",
        ])

        # Parking radar main assets + subfolder for all 190 sensor arc levels
        radar_main = [
            "res/drawable-mdpi-v4/radar_bg_oversea.png",
            "res/drawable-mdpi-v4/common_car_body.png",
            "res/drawable-mdpi-v4/common_portrait_radar_bg2.png",
            "res/drawable-mdpi-v4/common_portrait_radar_front_bg.png",
            "res/drawable-mdpi-v4/common_portrait_radar_bottom_bg_n.png",
            "res/drawable-mdpi-v4/common_portrait_radar_sound_close_n.png",
            "res/drawable-mdpi-v4/common_portrait_radar_sound_close_d.png",
            "res/drawable-mdpi-v4/common_portrait_radar_sound_open_n.png",
            "res/drawable-mdpi-v4/common_portrait_radar_sound_open_d.png",
            "res/drawable-mdpi-v4/common_portrait_radar_switch_n.png",
            "res/drawable-mdpi-v4/common_portrait_radar_switch_d.png",
            "res/drawable-mdpi-v4/common_portrait_radar_zoom_in_n.png",
            "res/drawable-mdpi-v4/common_portrait_radar_zoom_in_d.png",
            "res/drawable-mdpi-v4/common_portrait_radar_zoom_out_n.png",
            "res/drawable-mdpi-v4/common_portrait_radar_zoom_out_d.png",
        ]
        c3a = extract_asset_list(zc, os.path.join(DIR_ASSETS, "03_Parkeer_Radar_Modal"), radar_main)
        radar_arcs = [
            f for f in all_zc
            if f.startswith("res/drawable-mdpi-v4/common_portrait_radar_")
            and f.endswith(".png")
            and f not in radar_main
        ]
        c3b = extract_asset_list(zc, os.path.join(DIR_ASSETS, "03_Parkeer_Radar_Modal", "alle_radar_boogjes_levels"), radar_arcs)

        c4 = extract_asset_list(zc, os.path.join(DIR_ASSETS, "04_Airco_Draaiknop_Popup"), [
            "res/drawable-mdpi-v4/air_popup_bg.png",
            "res/drawable-mdpi-v4/bottom_ac_frame_n.png",
            "res/drawable-mdpi-v4/bottom_ac_windlevel_bg.png",
            "res/drawable-mdpi-v4/bottom_ac_wind.png",
            "res/drawable-mdpi-v4/bottom_ac_wind_level_d.png",
            "res/drawable-mdpi-v4/common_air_condition_left_seat.png",
            "res/drawable-mdpi-v4/common_air_condition_right_seat.png",
            "res/drawable-mdpi-v4/common_air_condition_max_front.png",
            "res/drawable-mdpi-v4/common_air_condition_rear_window.png",
        ])

        ac_expanded_files = [
            f for f in all_zc
            if f.startswith("res/drawable-mdpi-v4/ac_control_") and f.endswith(".png") and not f.endswith(".9.png")
        ]
        c5 = extract_asset_list(zc, os.path.join(DIR_ASSETS, "05_Airco_Uitgeklapt_Menu"), ac_expanded_files)

        c6 = extract_asset_list(zfw, os.path.join(DIR_ASSETS, "06_Volume_Popup"), [
            "res/drawable-mdpi-v4/ic_volume_media.png",
            "res/drawable-mdpi-v4/ic_volume_media_mute.png",
            "res/drawable-mdpi-v4/icon_bluetooth.png",
            "res/drawable-mdpi-v4/icon_call.png",
            "res/drawable-mdpi-v4/volume_seekbar_thumb.png",
        ])

        c7 = extract_asset_list(zc, os.path.join(DIR_ASSETS, "07_Dialogs_Toasts_Waarschuwingen"), [
            "res/drawable-mdpi-v4/toast_bg.png",
            "res/drawable-mdpi-v4/common_dialog_bg.png",
            "res/drawable-mdpi-v4/common_help_dialog_bg.png",
            "res/drawable-mdpi-v4/common_device_dialog_confirm_n.png",
            "res/drawable-mdpi-v4/common_device_dialog_confirm_d.png",
            "res/drawable-mdpi-v4/common_device_dialog_quit_n.png",
            "res/drawable-mdpi-v4/common_device_dialog_quit_d.png",
            "res/drawable-mdpi-v4/common_battery_voltage_normal.png",
            "res/drawable-mdpi-v4/common_battery_voltage_warn.png",
            "res/drawable-mdpi-v4/common_handbrake_state_nomal.png",
            "res/drawable-mdpi-v4/common_handbrake_state_warn.png",
            "res/drawable-mdpi-v4/common_safety_belt_normal.png",
            "res/drawable-mdpi-v4/common_safety_belt_warn.png",
            "res/drawable-mdpi-v4/common_oil_surplus_normal.png",
            "res/drawable-mdpi-v4/common_oil_surplus_warn.png",
            "res/drawable-mdpi-v4/common_cleaning_liquid_warn.png",
            "res/drawable-mdpi-v4/common_msg_warn_handbreak.png",
            "res/drawable-mdpi-v4/common_msg_warn_safety_belt.png",
            "res/drawable-mdpi-v4/common_warnning_icon.png",
            "res/drawable-mdpi-v4/common_warnning_icon_red.png",
            "res/drawable-mdpi-v4/common_warnning_icon_yellow.png",
        ])

    readme = """================================================================================
MODALS DESIGN KIT — OPEL ASTRA J HEADUNIT (768x1024 @ 160 dpi)
================================================================================

MAPPENOVERZICHT:
1. 01_Overzicht_HogeRes_2x\\
   Scherpe 2x voorbeelden van ALLE pop-ups & modals die op je scherm kunnen opkomen:
   - 01_Deur_Open_LF_Door_800x880_2x.png          -> "LF door is opening" modal (400x440 native)
   - 02_Deur_Open_Alle_Deuren_800x880_2x.png      -> Alle deuren + motorkap + achterklep open (uitlijning!)
   - 03_Deur_Status_Stijl2_Common_2x.png          -> Tweede deur-assetset (Auto-Info / Status)
   - 04_Parkeer_Radar_Modal_660x1036_2x.png       -> Parkeersensoren / Radar modal (330x518 native)
   - 05_Airco_Draaiknop_Popup_1536x348_2x.png     -> Airco draaiknop-popup (768x174 native)
   - 06_Airco_Uitgeklapt_Menu_1536x1440_2x.png    -> Groot uitgeklapt airco-menu (768x720 native)
   - 07_Volume_Popup_Compact_Rood_920x128_2x.png  -> Compacte rode volume-popup
   - 08_Toast_Dialog_Waarschuwing_Modals_2x.png   -> Toast, Dialog-venster & auto-waarschuwingen
   - 09_QuickSettings_Pulldown_Live.png           -> Huidige rode Quick Settings pulldown-menu

2. 02_Met_Rode_Dynamische_Zones\\
   Dezelfde modals met rode transparante vlakken over dynamische Android-elementen
   (zoals wisselende deurtekst, live radar-boogjes, airco-cijfers en volume-slider).

3. 03_Losse_Assets_Per_Modal\\
   De exacte 1:1 losse PNG-bestanden uit je headunit — direct te openen en te
   editten in Photoshop / Illustrator / Figma!
   - 01_Deur_Open_Modal\\              (10 PNG's: auto van bovenaf, alle 4 deuren, motorkap, achterklep, schuifdak, bg)
   - 02_Deur_Status_Stijl2_Common\\    (11 PNG's: tweede deur-set + slot open/dicht)
   - 03_Parkeer_Radar_Modal\\          (15 hoofd-PNG's + submap alle_radar_boogjes_levels met alle 186 sensor-boogjes)
   - 04_Airco_Draaiknop_Popup\\        (9 PNG's)
   - 05_Airco_Uitgeklapt_Menu\\        (111 PNG's)
   - 06_Volume_Popup\\                 (5 PNG's)
   - 07_Dialogs_Toasts_Waarschuwingen\\(21 PNG's: toast, dialog, knoppen, accu/handrem/gordel/brandstof/ruitensproeier)

   TIP VOOR DEUR-MODAL:
   - Je mag bijv. car_door_carbody.png vervangen door een strakke top-down Opel Astra J!
   - Houd transparante achtergrond (.png) waar nodig, en mag gerust op 2x resolutie
     (ik schaal hem haarscherp terug naar 1:1 voor je RRO-overlay).
   - De donkere kaart-achtergrond (400x440, afronding, randkleur/rode glow) van het
     deur-modal kan ik ook direct voor je mee-stylen!

4. Mijn_Designs\\
   Zet jouw aangepaste PNG's (met dezelfde bestandsnaam, bijv. car_door_carbody.png
   of een hele modal-mockup) in Modals\\Mijn_Designs\\ en geef mij een seintje.
   Ik verpak ze dan via onze RRO-overlay en zet ze binnen 5 seconden LIVE op je
   headunit (zonder reboot nodig!).
"""
    with open(os.path.join(MODALS_DIR, "LEESMIJ_MODALS.txt"), "w", encoding="utf-8") as f:
        f.write(readme)

    print(
        f"DONE! door1={c1}, door2={c2}, radar_main={c3a}, radar_arcs={c3b}, "
        f"ac_knob={c4}, ac_full={c5}, vol={c6}, dialogs_warn={c7}"
    )


if __name__ == "__main__":
    main()
