import os, zipfile, struct, subprocess

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
SRC_APK = os.path.join(ROOT, "preloadapp", "QF_NavigationBar_GongBanVS.apk")
RED_DAY = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_day")
RED_NIGHT = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_night")
OUT_UNALIGNED = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_ROOD_unaligned.apk")
OUT_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_GongBanVS_ROOD.apk")
ZIPALIGN = os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\build-tools\36.1.0\zipalign.exe")

# Replace only the recolored PNGs + patch volume text color #ffcd3700 -> #ffff0000 in binary XMLs
OLD_COLOR = struct.pack("<I", 0xFFCD3700)
NEW_COLOR = struct.pack("<I", 0xFFFF0000)

replaced = 0
patched_xml = 0
with zipfile.ZipFile(SRC_APK, "r") as zin, zipfile.ZipFile(OUT_UNALIGNED, "w") as zout:
    for info in zin.infolist():
        data = zin.read(info.filename)
        fn = info.filename
        base = os.path.basename(fn)

        if fn.startswith("res/drawable-mdpi-v4/") and os.path.exists(os.path.join(RED_DAY, base)):
            with open(os.path.join(RED_DAY, base), "rb") as f:
                data = f.read()
            replaced += 1
        elif fn.startswith("res/drawable-night-mdpi-v8/") and os.path.exists(os.path.join(RED_NIGHT, base)):
            with open(os.path.join(RED_NIGHT, base), "rb") as f:
                data = f.read()
            replaced += 1
        elif fn in ("res/layout/volume_view.xml", "res/layout/air_condition_view.xml"):
            if OLD_COLOR in data:
                data = data.replace(OLD_COLOR, NEW_COLOR)
                patched_xml += 1

        # Preserve compression type (resources.arsc & PNGs stored/deflated as original)
        zi = zipfile.ZipInfo(fn, date_time=info.date_time)
        zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        zout.writestr(zi, data)

print(f"Built unaligned APK: replaced {replaced} PNGs, patched {patched_xml} XML volume colors (#ffcd3700 -> #ffff0000)")
if os.path.exists(OUT_APK):
    os.remove(OUT_APK)
subprocess.run([ZIPALIGN, "-f", "4", OUT_UNALIGNED, OUT_APK], check=True)
os.remove(OUT_UNALIGNED)
print("Zipaligned APK ready:", OUT_APK, os.path.getsize(OUT_APK), "bytes")
