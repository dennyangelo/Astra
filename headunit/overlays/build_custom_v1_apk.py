import os, zipfile, struct, hashlib, base64, subprocess

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
SRC_APK = os.path.join(ROOT, "preloadapp", "QF_NavigationBar_GongBanVS.apk")
RED_DAY = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_day")
RED_NIGHT = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_night")
CUSTOM_DIR = os.path.join(ROOT, "custom_bars_only", "design_assets", "custom_v1")
KEY_DIR = os.path.join(ROOT, "custom_bars_only", "signing_key")

OPENSSL = r"C:\Program Files\Git\usr\bin\openssl.exe"
ZIPALIGN = os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\build-tools\36.1.0\zipalign.exe")
KEY_PEM = os.path.join(KEY_DIR, "testkey.pem")
CERT_PEM = os.path.join(KEY_DIR, "testcert.pem")

OUT_RAW = os.path.join(ROOT, "custom_bars_only", "QF_Nav_CUSTOM_V1_raw.apk")
OUT_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_GongBanVS_CUSTOM_V1.apk")

def patch_volume_view_xml(data):
    """In-place patch:
    1) textColor #ffcd3700 -> #ffff1e1e (razor-sharp bright red, zero subpixel pixelation on 160dpi!)
    2) textStyle=1 (bold) -> textStyle=0 (clean regular) on tv_volume!
    """
    b = bytearray(data)
    old_col = struct.pack("<I", 0xFFCD3700)
    new_col = struct.pack("<I", 0xFFFF1E1E)
    idx = b.find(old_col)
    assert idx != -1, "Could not find #ffcd3700 in volume_view.xml"
    b[idx:idx+4] = new_col

    # In AXML, each attribute is 20 bytes: (ns, name, rawValue, size(H), res0(B), dataType(B), data(I))
    # Right before textColor (#ffcd3700) in volume_view.xml is textStyle="1" (type=0x11 flags, data=1)
    # Search within 60 bytes before idx for (size=8, res0=0, type=0x11, data=1)
    target_style = struct.pack("<HBBI", 8, 0, 0x11, 1)
    sidx = b.find(target_style, max(0, idx - 80), idx)
    if sidx != -1:
        b[sidx:sidx+8] = struct.pack("<HBBI", 8, 0, 0x11, 0) # regular!
        print("Patched textStyle bold(1) -> regular(0) in volume_view.xml")
    return bytes(b)

def patch_arsc_volume_text_size(arsc):
    """In-place patch of @dimen/volume_text_size (30sp -> 24sp) in resources.arsc for crisp non-blocky look."""
    b = bytearray(arsc)
    sp30 = struct.pack("<HBBI", 8, 0, 0x05, (30 << 8) | 0x02)
    sp24 = struct.pack("<HBBI", 8, 0, 0x05, (24 << 8) | 0x02)
    cnt = b.count(sp30)
    if cnt > 0:
        b = bytearray(bytes(b).replace(sp30, sp24))
        print(f"Patched {cnt} dimen entries from 30sp -> 24sp in resources.arsc")
    return bytes(b)

entries = []
replaced_custom = 0
replaced_red = 0
with zipfile.ZipFile(SRC_APK, "r") as zin:
    for info in zin.infolist():
        fn = info.filename
        if fn.startswith("META-INF/") and (fn.endswith((".SF", ".RSA", ".DSA", ".EC")) or fn == "META-INF/MANIFEST.MF"):
            continue
        data = zin.read(fn)
        base = os.path.basename(fn)

        if fn.startswith(("res/drawable-mdpi-v4/", "res/drawable-night-mdpi-v8/")):
            custom_p = os.path.join(CUSTOM_DIR, base)
            if os.path.exists(custom_p):
                with open(custom_p, "rb") as f:
                    data = f.read()
                replaced_custom += 1
            else:
                red_dir = RED_DAY if "drawable-mdpi-v4" in fn else RED_NIGHT
                red_p = os.path.join(red_dir, base)
                if os.path.exists(red_p):
                    with open(red_p, "rb") as f:
                        data = f.read()
                    replaced_red += 1
        elif fn == "res/layout/volume_view.xml":
            data = patch_volume_view_xml(data)
        elif fn == "res/layout/air_condition_view.xml":
            data = data.replace(struct.pack("<I", 0xFFCD3700), struct.pack("<I", 0xFFFF1E1E))
        elif fn == "resources.arsc":
            data = patch_arsc_volume_text_size(data)

        entries.append((info, data))

print(f"Replaced {replaced_custom} custom_v1 PNGs + {replaced_red} red-themed PNGs")

def wrap_line(line):
    b = line.encode("utf-8")
    out = []
    first = True
    while len(b) > (70 if first else 69):
        cut = 70 if first else 69
        out.append(("" if first else " ") + b[:cut].decode("utf-8", errors="ignore"))
        b = b[cut:]
        first = False
    out.append(("" if first else " ") + b.decode("utf-8", errors="ignore"))
    return "\r\n".join(out) + "\r\n"

manifest_sections = []
sf_sections = []
for info, data in entries:
    if info.filename.endswith("/"):
        continue
    sha = base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
    sec = wrap_line(f"Name: {info.filename}") + wrap_line(f"SHA-256-Digest: {sha}") + "\r\n"
    manifest_sections.append(sec)
    sec_sha = base64.b64encode(hashlib.sha256(sec.encode("utf-8")).digest()).decode("ascii")
    sf_sections.append(wrap_line(f"Name: {info.filename}") + wrap_line(f"SHA-256-Digest: {sec_sha}") + "\r\n")

manifest_bytes = ("Manifest-Version: 1.0\r\nCreated-By: 1.0 (CustomNavBar)\r\n\r\n" + "".join(manifest_sections)).encode("utf-8")
manifest_sha = base64.b64encode(hashlib.sha256(manifest_bytes).digest()).decode("ascii")
sf_bytes = (f"Signature-Version: 1.0\r\nCreated-By: 1.0 (CustomNavBar)\r\nSHA-256-Digest-Manifest: {manifest_sha}\r\n\r\n" + "".join(sf_sections)).encode("utf-8")

sf_tmp = os.path.join(KEY_DIR, "CERT_v1.SF")
rsa_tmp = os.path.join(KEY_DIR, "CERT_v1.RSA")
with open(sf_tmp, "wb") as f: f.write(sf_bytes)
subprocess.run([OPENSSL, "smime", "-sign", "-binary", "-in", sf_tmp, "-out", rsa_tmp, "-outform", "DER", "-signer", CERT_PEM, "-inkey", KEY_PEM, "-md", "sha256", "-noattr"], check=True)
with open(rsa_tmp, "rb") as f: rsa_bytes = f.read()

with zipfile.ZipFile(OUT_RAW, "w") as zout:
    zout.writestr("META-INF/MANIFEST.MF", manifest_bytes, compress_type=zipfile.ZIP_DEFLATED)
    zout.writestr("META-INF/CERT.SF", sf_bytes, compress_type=zipfile.ZIP_DEFLATED)
    zout.writestr("META-INF/CERT.RSA", rsa_bytes, compress_type=zipfile.ZIP_DEFLATED)
    for info, data in entries:
        zi = zipfile.ZipInfo(info.filename, date_time=info.date_time)
        zi.compress_type = info.compress_type
        zi.external_attr = info.external_attr
        zout.writestr(zi, data)

if os.path.exists(OUT_APK):
    os.remove(OUT_APK)
subprocess.run([ZIPALIGN, "-f", "4", OUT_RAW, OUT_APK], check=True)
os.remove(OUT_RAW)
print("Ready:", OUT_APK, os.path.getsize(OUT_APK), "bytes")
