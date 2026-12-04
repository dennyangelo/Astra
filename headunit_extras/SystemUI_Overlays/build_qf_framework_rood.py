import base64
import hashlib
import io
import os
import struct
import subprocess
import tempfile
import zipfile
import zlib
from PIL import Image, ImageDraw, ImageFilter

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
SRC_APK = os.path.join(ROOT, "custom_bars_only", "from_headunit", "QF_Framework.apk")
OUT_APK = os.path.join(ROOT, "custom_bars_only", "QF_Framework_ROOD.apk")
KEY_PEM = os.path.join(ROOT, "custom_bars_only", "signing_key", "testkey.pem")
CERT_PEM = os.path.join(ROOT, "custom_bars_only", "signing_key", "testcert.pem")
OPENSSL = r"C:\Program Files\Git\usr\bin\openssl.exe"
ZIPALIGN = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\zipalign.exe"


def patch_axml_u32(data: bytes, offset: int, expected: int, new_val: int, label: str) -> bytes:
    actual = struct.unpack_from("<I", data, offset)[0]
    assert actual == expected, f"{label}: at {offset} expected 0x{expected:08x}, got 0x{actual:08x}"
    b = bytearray(data)
    struct.pack_into("<I", b, offset, new_val)
    return bytes(b)


def patch_volume_bg(data: bytes) -> bytes:
    # corners radius 10dp -> 12dp
    data = patch_axml_u32(data, 356, 0x00000A01, 0x00000C01, "volume_bg.radius")
    # stroke width 2dp -> 1dp
    data = patch_axml_u32(data, 436, 0x00000201, 0x00000101, "volume_bg.stroke_w")
    # stroke color #ff999999 -> #ff2c2c2c
    data = patch_axml_u32(data, 456, 0xFF999999, 0xFF2C2C2C, "volume_bg.stroke_color")
    # solid fill #ff333333 -> #f20b0b0b (matte OLED black)
    data = patch_axml_u32(data, 536, 0xFF333333, 0xF20B0B0B, "volume_bg.solid_color")
    return data


def patch_volume_seekbar(data: bytes) -> bytes:
    data = patch_axml_u32(data, 572, 0xFF808080, 0xFF2B2B2B, "seekbar.bg_stroke")
    data = patch_axml_u32(data, 972, 0xFF808080, 0xFF2B2B2B, "seekbar.sec_stroke")
    for off, lbl in [(652, "seekbar.bg_solid"), (1052, "seekbar.sec_solid")]:
        assert data[off - 1] == 0x1D, f"{lbl}: expected type 0x1d at {off-1}, got 0x{data[off-1]:02x}"
        data = patch_axml_u32(data, off, 0xFF000000, 0xFF161616, lbl)
    # Progress gradient: pure blazing red (#FF0000 -> #CC0000)
    data = patch_axml_u32(data, 1468, 0xFF00F5FE, 0xFFFF0000, "seekbar.progress_start")
    data = patch_axml_u32(data, 1488, 0xFF2295DA, 0xFFCC0000, "seekbar.progress_end")
    return data


def patch_volume_layout(data: bytes) -> bytes:
    # ~30% sleeker popup dimensions:
    # speaker icon margins 20dp -> 14dp
    data = patch_axml_u32(data, 1056, 0x00001401, 0x00000E01, "vlay.icon_mStart")
    data = patch_axml_u32(data, 1076, 0x00001401, 0x00000E01, "vlay.icon_mEnd")
    # seekbar track maxHeight/minHeight 12dp -> 8dp
    data = patch_axml_u32(data, 1256, 0x00000C01, 0x00000801, "vlay.sb_maxH")
    data = patch_axml_u32(data, 1316, 0x00000C01, 0x00000801, "vlay.sb_minH")
    # tv_volume width 120dp -> 72dp, height 80dp -> 56dp (~30% shorter popup)
    data = patch_axml_u32(data, 1596, 0x00007801, 0x00004801, "vlay.tv_w")
    data = patch_axml_u32(data, 1616, 0x00005001, 0x00003801, "vlay.tv_h")
    return data


def patch_arsc_dimens(data: bytes) -> bytes:
    # seekbar_height 34dp -> 26dp
    data = patch_axml_u32(data, 7316, 0x00002201, 0x00001A01, "arsc.seekbar_height")
    # seekbar_width 416dp -> 300dp
    data = patch_axml_u32(data, 7332, 0x0001A001, 0x00012C01, "arsc.seekbar_width")
    # tv_volume_textsize 30sp -> 22sp
    data = patch_axml_u32(data, 7348, 0x00001E02, 0x00001602, "arsc.tv_volume_textsize")
    return data


def make_red_thumb(size=(26, 26)) -> bytes:
    scale = 4
    w, h = size[0] * scale, size[1] * scale
    cx, cy = w / 2.0, h / 2.0

    glow = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    dg = ImageDraw.Draw(glow)
    r_glow = 9.8 * scale
    dg.ellipse((cx - r_glow, cy - r_glow, cx + r_glow, cy + r_glow), fill=(255, 0, 0, 185))
    glow = glow.filter(ImageFilter.GaussianBlur(radius=1.8 * scale))

    fg = Image.new("RGBA", (w, h), (0, 0, 0, 0))
    df = ImageDraw.Draw(fg)
    r_outer = 8.8 * scale
    df.ellipse((cx - r_outer, cy - r_outer, cx + r_outer, cy + r_outer), fill=(255, 0, 0, 255))
    r_inner = 5.6 * scale
    df.ellipse((cx - r_inner, cy - r_inner, cx + r_inner, cy + r_inner), fill=(255, 255, 255, 255))

    combined = Image.alpha_composite(glow, fg)
    out = combined.resize(size, Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def restyle_icon_alpha(png_bytes: bytes, rgb=(255, 255, 255), scale_factor=0.70) -> bytes:
    im = Image.open(io.BytesIO(png_bytes)).convert("RGBA")
    out = Image.new("RGBA", im.size, (0, 0, 0, 0))
    src = im.load()
    dst = out.load()
    w, h = im.size
    for y in range(h):
        for x in range(w):
            r, g, b, a = src[x, y]
            if a > 0:
                dst[x, y] = (rgb[0], rgb[1], rgb[2], a)
    nw = max(16, int(round(w * scale_factor)))
    nh = max(16, int(round(h * scale_factor)))
    out = out.resize((nw, nh), Image.Resampling.LANCZOS)
    buf = io.BytesIO()
    out.save(buf, format="PNG", optimize=True)
    return buf.getvalue()


def sign_apk_v1(unsigned_apk: str, final_apk: str):
    entries = []
    with zipfile.ZipFile(unsigned_apk, "r") as zin:
        for info in zin.infolist():
            if info.filename.startswith("META-INF/"):
                continue
            entries.append((info, zin.read(info.filename)))

    manifest_lines = [
        "Manifest-Version: 1.0",
        "Created-By: 1.0 (QF Red Theme)",
        "",
    ]
    sf_sections = []
    for info, data in entries:
        digest = base64.b64encode(hashlib.sha256(data).digest()).decode("ascii")
        sec = f"Name: {info.filename}\r\nSHA-256-Digest: {digest}\r\n\r\n"
        manifest_lines.append(f"Name: {info.filename}")
        manifest_lines.append(f"SHA-256-Digest: {digest}")
        manifest_lines.append("")
        sf_sec_digest = base64.b64encode(hashlib.sha256(sec.encode("utf-8")).digest()).decode("ascii")
        sf_sections.append(f"Name: {info.filename}\r\nSHA-256-Digest: {sf_sec_digest}\r\n\r\n")

    manifest_bytes = ("\r\n".join(manifest_lines)).encode("utf-8")
    manifest_full_digest = base64.b64encode(hashlib.sha256(manifest_bytes).digest()).decode("ascii")

    sf_header = (
        "Signature-Version: 1.0\r\n"
        "Created-By: 1.0 (QF Red Theme)\r\n"
        f"SHA-256-Digest-Manifest: {manifest_full_digest}\r\n"
        "\r\n"
    )
    sf_bytes = (sf_header + "".join(sf_sections)).encode("utf-8")

    with tempfile.TemporaryDirectory() as td:
        sf_path = os.path.join(td, "CERT.SF")
        rsa_path = os.path.join(td, "CERT.RSA")
        signed_unaligned = os.path.join(td, "signed_unaligned.apk")

        with open(sf_path, "wb") as f:
            f.write(sf_bytes)

        subprocess.run(
            [
                OPENSSL, "smime", "-sign", "-binary",
                "-in", sf_path,
                "-signer", CERT_PEM,
                "-inkey", KEY_PEM,
                "-outform", "DER",
                "-out", rsa_path,
                "-md", "sha256",
                "-noattr",
            ],
            check=True,
        )
        with open(rsa_path, "rb") as f:
            rsa_bytes = f.read()

        with zipfile.ZipFile(signed_unaligned, "w") as zout:
            for info, data in entries:
                zi = zipfile.ZipInfo(info.filename)
                zi.compress_type = info.compress_type
                zi.date_time = info.date_time
                zout.writestr(zi, data)
            for name, payload in [
                ("META-INF/MANIFEST.MF", manifest_bytes),
                ("META-INF/CERT.SF", sf_bytes),
                ("META-INF/CERT.RSA", rsa_bytes),
            ]:
                zi = zipfile.ZipInfo(name)
                zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, payload)

        if os.path.exists(final_apk):
            os.remove(final_apk)
        subprocess.run([ZIPALIGN, "-f", "4", signed_unaligned, final_apk], check=True)


def patch_miscservice_dex(dex_bytes: bytes) -> bytes:
    """Speed up steering wheel volume hold response:
       - Initial hold delay: 500ms -> 140ms (0x64b64)
       - Repeat interval up/down: 200ms -> 70ms (0x64290 & 0x6432c)
       Stops immediately on button release!
    """
    buf = bytearray(dex_bytes)
    for off, exp_op, exp_val, new_val, lbl in [
        (0x64B64, 0x0016, 500, 140, "processVolumeRunnable.initialDelay(500->140ms)"),
        (0x64290, 0x0216, 200, 70,  "increaseVolumeRunnable.repeatDelay(200->70ms)"),
        (0x6432C, 0x0216, 200, 70,  "decreaseVolumeRunnable.repeatDelay(200->70ms)"),
    ]:
        op, val = struct.unpack_from("<HH", buf, off)
        assert op == exp_op and val == exp_val, f"{lbl}: at 0x{off:x} expected (0x{exp_op:04x}, {exp_val}), got (0x{op:04x}, {val})"
        struct.pack_into("<H", buf, off + 2, new_val)
        print("Patched DEX:", lbl)

    sha1 = hashlib.sha1(buf[32:]).digest()
    buf[12:32] = sha1
    adler = zlib.adler32(buf[12:]) & 0xFFFFFFFF
    struct.pack_into("<I", buf, 8, adler)
    return bytes(buf)


def main():
    with tempfile.TemporaryDirectory() as td:
        unsigned = os.path.join(td, "unsigned.apk")
        with zipfile.ZipFile(SRC_APK, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
            for info in zin.infolist():
                if info.filename.startswith("META-INF/"):
                    continue
                data = zin.read(info.filename)
                if info.filename == "classes.dex":
                    data = patch_miscservice_dex(data)
                elif info.filename == "resources.arsc":
                    data = patch_arsc_dimens(data)
                    print("Patched:", info.filename)
                elif info.filename == "res/drawable/volume_bg.xml":
                    data = patch_volume_bg(data)
                    print("Patched:", info.filename)
                elif info.filename == "res/drawable/volume_seekbar.xml":
                    data = patch_volume_seekbar(data)
                    print("Patched:", info.filename)
                elif info.filename == "res/layout/volume_layout.xml":
                    data = patch_volume_layout(data)
                    print("Patched:", info.filename)
                elif info.filename == "res/drawable-mdpi-v4/volume_seekbar_thumb.png":
                    data = make_red_thumb((26, 26))
                    print("Replaced:", info.filename, len(data), "bytes")
                elif info.filename == "res/drawable-mdpi-v4/ic_volume_media.png":
                    data = restyle_icon_alpha(data, (255, 255, 255), 0.70)
                elif info.filename == "res/drawable-mdpi-v4/ic_volume_media_mute.png":
                    data = restyle_icon_alpha(data, (255, 0, 0), 0.70)
                elif info.filename in ("res/drawable-mdpi-v4/icon_bluetooth.png", "res/drawable-mdpi-v4/icon_call.png"):
                    data = restyle_icon_alpha(data, (255, 255, 255), 0.70)

                zi = zipfile.ZipInfo(info.filename)
                zi.compress_type = info.compress_type
                zi.date_time = info.date_time
                zout.writestr(zi, data)

        sign_apk_v1(unsigned, OUT_APK)
        print(f"SUCCESS -> {OUT_APK} ({os.path.getsize(OUT_APK)} bytes)")


if __name__ == "__main__":
    main()
