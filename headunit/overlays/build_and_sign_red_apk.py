import os, zipfile, struct, hashlib, base64, subprocess

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
SRC_APK = os.path.join(ROOT, "preloadapp", "QF_NavigationBar_GongBanVS.apk")
RED_DAY = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_day")
RED_NIGHT = os.path.join(ROOT, "custom_bars_only", "design_assets", "red_night")
KEY_DIR = os.path.join(ROOT, "custom_bars_only", "signing_key")
os.makedirs(KEY_DIR, exist_ok=True)

OPENSSL = r"C:\Program Files\Git\usr\bin\openssl.exe"
ZIPALIGN = os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\build-tools\36.1.0\zipalign.exe")

KEY_PEM = os.path.join(KEY_DIR, "testkey.pem")
CERT_PEM = os.path.join(KEY_DIR, "testcert.pem")

if not os.path.exists(KEY_PEM):
    subprocess.run([
        OPENSSL, "req", "-x509", "-newkey", "rsa:2048", "-nodes",
        "-keyout", KEY_PEM, "-out", CERT_PEM, "-days", "3650",
        "-subj", "/CN=CustomNavBar/O=AstraJ/C=NL"
    ], check=True)

OUT_RAW = os.path.join(ROOT, "custom_bars_only", "QF_Nav_ROOD_raw.apk")
OUT_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_GongBanVS_ROOD.apk")

OLD_COLOR = struct.pack("<I", 0xFFCD3700)
NEW_COLOR = struct.pack("<I", 0xFFFF0000)

# Step 1: Collect all entries (excluding old META-INF/* signature files)
entries = []
with zipfile.ZipFile(SRC_APK, "r") as zin:
    for info in zin.infolist():
        fn = info.filename
        if fn.startswith("META-INF/") and (fn.endswith(".SF") or fn.endswith(".RSA") or fn.endswith(".DSA") or fn.endswith(".EC") or fn == "META-INF/MANIFEST.MF"):
            continue
        data = zin.read(fn)
        base = os.path.basename(fn)
        if fn.startswith("res/drawable-mdpi-v4/") and os.path.exists(os.path.join(RED_DAY, base)):
            with open(os.path.join(RED_DAY, base), "rb") as f:
                data = f.read()
        elif fn.startswith("res/drawable-night-mdpi-v8/") and os.path.exists(os.path.join(RED_NIGHT, base)):
            with open(os.path.join(RED_NIGHT, base), "rb") as f:
                data = f.read()
        elif fn in ("res/layout/volume_view.xml", "res/layout/air_condition_view.xml"):
            data = data.replace(OLD_COLOR, NEW_COLOR)
        entries.append((info, data))

# Step 2: Generate MANIFEST.MF (SHA-256)
def wrap_line(line):
    # JAR manifest max 72 bytes per line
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
manifest_header = "Manifest-Version: 1.0\r\nCreated-By: 1.0 (CustomNavBar)\r\n\r\n"
sf_sections = []

for info, data in entries:
    if info.filename.endswith("/"):
        continue
    sha = base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
    sec = wrap_line(f"Name: {info.filename}") + wrap_line(f"SHA-256-Digest: {sha}") + "\r\n"
    manifest_sections.append(sec)
    sec_sha = base64.b64encode(hashlib.sha256(sec.encode("utf-8")).digest()).decode("ascii")
    sf_sections.append(wrap_line(f"Name: {info.filename}") + wrap_line(f"SHA-256-Digest: {sec_sha}") + "\r\n")

manifest_bytes = (manifest_header + "".join(manifest_sections)).encode("utf-8")
manifest_sha = base64.b64encode(hashlib.sha256(manifest_bytes).digest()).decode("ascii")

# Notice: NO "X-Android-APK-Signed: 2" header, so Android accepts clean v1 signature!
sf_header = (
    "Signature-Version: 1.0\r\n"
    "Created-By: 1.0 (CustomNavBar)\r\n"
    f"SHA-256-Digest-Manifest: {manifest_sha}\r\n\r\n"
)
sf_bytes = (sf_header + "".join(sf_sections)).encode("utf-8")

# Step 3: Sign CERT.SF -> CERT.RSA (DER PKCS#7 detached signature) using openssl
sf_tmp = os.path.join(KEY_DIR, "CERT.SF")
rsa_tmp = os.path.join(KEY_DIR, "CERT.RSA")
with open(sf_tmp, "wb") as f:
    f.write(sf_bytes)

subprocess.run([
    OPENSSL, "smime", "-sign", "-binary",
    "-in", sf_tmp, "-out", rsa_tmp, "-outform", "DER",
    "-signer", CERT_PEM, "-inkey", KEY_PEM,
    "-md", "sha256", "-noattr"
], check=True)

with open(rsa_tmp, "rb") as f:
    rsa_bytes = f.read()

# Step 4: Write signed APK + zipalign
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
print("Successfully built & v1-signed APK:", OUT_APK, os.path.getsize(OUT_APK), "bytes")
