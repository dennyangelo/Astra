import hashlib
import os
import shutil
import struct
import tempfile
import zipfile
import zlib

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
SRC_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_GongBanVS_CUSTOM_V1.apk")
CLEAN_CFG = os.path.join(ROOT, "custom_bars_only", "clean_project.config")
LAUNCHER_INI = os.path.join(ROOT, "custom_bars_only", "project_files", "etc", "launcher_name.ini")

OUT_BASE = os.path.join(ROOT, "USB_FIX_BOTTOMBAR")
OUT_APK = os.path.join(OUT_BASE, "QF_NavigationBar_GongBanVS.apk")
OUT_QF_ZIP = os.path.join(OUT_BASE, "QF", "auto", "project.zip")
OUT_UPDATE_ZIP = os.path.join(OUT_BASE, "update.zip")


def build_nohide_custom_v1(out_apk: str):
    """Take rock-solid CUSTOM_V1.apk (zero bytecode edits, keeps all custom black+red styling)
       and change 1 ASCII byte in string constant 'com.qf.action.HIDE_NAVIBAR' -> 'com.qf.action.XIDE_NAVIBAR'
       so swipe_navbar.sh can NEVER hide the normal bottom bar!
    """
    with tempfile.TemporaryDirectory() as td:
        unsigned = os.path.join(td, "unsigned.apk")
        with zipfile.ZipFile(SRC_APK, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
            for info in zin.infolist():
                if info.filename.startswith("META-INF/"):
                    continue
                data = zin.read(info.filename)
                if info.filename == "classes.dex":
                    buf = bytearray(data)
                    needle = b"com.qf.action.HIDE_NAVIBAR"
                    repl = b"com.qf.action.XIDE_NAVIBAR"
                    count = buf.count(needle)
                    assert count >= 1, "HIDE_NAVIBAR string not found in classes.dex"
                    idx = 0
                    while True:
                        pos = buf.find(needle, idx)
                        if pos < 0:
                            break
                        buf[pos:pos + len(needle)] = repl
                        idx = pos + len(needle)
                    # Recompute DEX SHA-1 + Adler-32 checksum
                    buf[12:32] = hashlib.sha1(buf[32:]).digest()
                    struct.pack_into("<I", buf, 8, zlib.adler32(buf[12:]) & 0xFFFFFFFF)
                    data = bytes(buf)
                    print(f"Patched {count}x HIDE_NAVIBAR string in classes.dex (0 bytecode changes!)")

                zi = zipfile.ZipInfo(info.filename)
                zi.compress_type = info.compress_type
                zi.date_time = info.date_time
                zout.writestr(zi, data)

        os.makedirs(os.path.dirname(out_apk), exist_ok=True)
        sign_apk_v1(unsigned, out_apk)
        print(f"Built rock-solid APK: {out_apk} ({os.path.getsize(out_apk)} bytes)")


def build_usb_zips():
    os.makedirs(os.path.dirname(OUT_QF_ZIP), exist_ok=True)

    status_cfg = (
        "# Topbar hoogte = 0 (geen zwarte/lege topbar)\n"
        "720x1280=0\n1280x720=0\n768x1024=0\n1024x768=0\n"
        "1200x1920=0\n1920x1200=0\n1200x2000=0\n2000x1200=0\n"
    ).encode("utf-8")

    nav_cfg = (
        "# Onderbalk hoogte = 108 (30% compacter dan 154, altijd zichtbaar)\n"
        "720x1280=108\n1280x720=108\n768x1024=108\n1024x768=108\n"
        "1200x1920=216\n1920x1200=216\n1200x2000=216\n2000x1200=216\n"
    ).encode("utf-8")

    with open(CLEAN_CFG, "rb") as f:
        proj_cfg = f.read()
    # Bump prj_version so QF_PackageUpgrade always recognizes it as a newer update!
    proj_cfg = proj_cfg.replace(b"prj_version=APP.20250506.194849", b"prj_version=APP.20261204.015000")
    assert b"\r" not in proj_cfg and b"prj_type=navi4" in proj_cfg and b"prj_version=APP.20261204.015000" in proj_cfg

    with open(LAUNCHER_INI, "rb") as f:
        launcher_data = f.read()

    for zip_path in (OUT_QF_ZIP, OUT_UPDATE_ZIP):
        with zipfile.ZipFile(zip_path, "w", zipfile.ZIP_DEFLATED) as zf:
            zf.writestr("etc/", "")
            zf.writestr("preloadapp/", "")
            zf.writestr("DisableApps.ini", b"")
            zf.writestr("HideApps.ini", b"")
            zf.writestr("project.config", proj_cfg)
            zf.writestr("etc/status_bar_height.config", status_cfg)
            zf.writestr("etc/navigation_bar_height.config", nav_cfg)
            zf.writestr("etc/launcher_name.ini", launcher_data)
            zf.write(OUT_APK, "preloadapp/QF_NavigationBar_GongBanVS.apk", compress_type=zipfile.ZIP_STORED)
        print(f"Built ZIP: {zip_path} ({os.path.getsize(zip_path)} bytes)")

    readme = """================================================================================
USB FIX — NORMALE 30% COMPACTE ONDERBALK TERUGBRENGEN (ZONDER SWIPE-HIDE)
================================================================================

WAT DOET DEZE USB-UPDATE?
- Brengt direct de normale, altijd zichtbare onderbalk terug (GEEN swipe-hide!).
- Negeert het oude swipe-hide signaal volledig, dus de balk blijft 100% zichtbaar.
- Behoudt AL je styling: mat-zwarte Illustrator design, heldere witte iconen,
  puur #FF0000 rood, 30% compact formaat (108 px hoog) en geen topbar (0 px).
- Raakt je apps, OpenAuto Dash, Magisk, rode popups, Wi-Fi of ADB NIET aan.

HOE TE GEBRUIKEN (2 MANIEREN):
Manier 1 (Automatische USB-update — aanbevolen):
  1. Kopieer de map 'QF' (met daarin QF\\auto\\project.zip) naar de hoofdmap van een
     lege FAT32 USB-stick.
  2. Steek de USB-stick in de headunit → hij herkent automatisch QF\\auto\\project.zip
     en installeert de onderbalk + config.

Manier 2 (Handmatig als losse APK via Bestandsbeheer):
  - Kopieer ook 'QF_NavigationBar_GongBanVS.apk' op dezelfde USB-stick.
  - Als auto-update niet popupt: open Bestandsbeheer op de headunit en tik direct
    op QF_NavigationBar_GongBanVS.apk → Installeren / Bijwerken.

(Er staat ook een kopie 'update.zip' in deze map met exact dezelfde inhoud voor het
geval je hem via Systeemupdate wilt kiezen.)
"""
    with open(os.path.join(OUT_BASE, "LEESMIJ_USB.txt"), "w", encoding="utf-8") as f:
        f.write(readme)

    print("\n=== VERIFY CONTENTS OF project.zip ===")
    with zipfile.ZipFile(OUT_QF_ZIP, "r") as zf:
        for info in zf.infolist():
            print(f"  {info.filename:52s} {info.file_size:10d} bytes")


if __name__ == "__main__":
    build_nohide_custom_v1(OUT_APK)
    build_usb_zips()
