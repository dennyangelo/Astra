import hashlib
import os
import struct
import tempfile
import zipfile
import zlib

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
SRC_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_GongBanVS_CUSTOM_V1.apk")
OUT_APK = os.path.join(ROOT, "custom_bars_only", "QF_NavigationBar_SLIM_SLIDE.apk")


def patch_words(buf: bytearray, file_off: int, expected: list, replacement: list, label: str):
    assert len(expected) == len(replacement), f"{label}: length mismatch"
    for i, exp in enumerate(expected):
        actual = struct.unpack_from("<H", buf, file_off + i * 2)[0]
        assert actual == exp, f"{label}[{i}] at 0x{file_off+i*2:x}: expected 0x{exp:04x}, got 0x{actual:04x}"
    for i, rep in enumerate(replacement):
        struct.pack_into("<H", buf, file_off + i * 2, rep)
    print(f"Patched {label} ({len(replacement)} words at 0x{file_off:x})")


def patch_dex(dex_bytes: bytes) -> bytes:
    buf = bytearray(dex_bytes)

    # 1. Utils.getNavigationBarHeight(): replace final Log.d (3 words at 0x139a46, right before `return v4`)
    #    with `const/16 v4, 88; nop` -> 100% ART-verifier-clean, always returns 88px!
    patch_words(
        buf, 0x139A46,
        [0x2071, 0x067D, 0x0010],
        [0x0413, 0x0058, 0x0000],  # const/16 v4, 88; nop
        "Utils.getNavigationBarHeight->88px(verifier-clean)",
    )

    # 2. NavigationBarManager.getBarLayoutParamsForRotation():
    #    TYPE_NAVIGATION_BAR (2019 = 0x07e3) -> TYPE_APPLICATION_OVERLAY (2038 = 0x07f6)
    patch_words(
        buf, 0x136832,
        [0x0813, 0x07E3],
        [0x0813, 0x07F6],
        "getBarLayoutParamsForRotation.type->TYPE_APPLICATION_OVERLAY(2038)",
    )

    # 3. Replace QFApi.setNaviLayoutParam (7 words at 0x13687e) with:
    #    const v13, 0x01030056 (android.R.style.Animation_InputMethod -> 60fps bottom slide-up/down!)
    #    iput v13, v12, LayoutParams.windowAnimations (field 0x00e4)
    #    nop; nop
    patch_words(
        buf, 0x13687E,
        [0xBD54, 0x228E, 0x011A, 0x0000, 0x4071, 0x059A, 0x14CD],
        [0x0D14, 0x0056, 0x0103, 0xCD59, 0x00E4, 0x0000, 0x0000],
        "LayoutParams.windowAnimations->Animation_InputMethod(0x01030056)",
    )

    # 4. NOP out later `iput v0, v12, windowAnimations` at 0x1368b8 so it keeps 0x01030056
    patch_words(
        buf, 0x1368B8,
        [0xC059, 0x00E4],
        [0x0000, 0x0000],
        "Keep windowAnimations=0x01030056",
    )

    # 5. NOP out API 30+ setFitInsetsTypes(0) and API 33+ setTrustedOverlay() (6 words at 0x1368c6)
    #    so Android 10 (API 29) never hits NoSuchMethodError!
    patch_words(
        buf, 0x1368C6,
        [0x206E, 0x0979, 0x000C, 0x106E, 0x097B, 0x000C],
        [0x0000, 0x0000, 0x0000, 0x0000, 0x0000, 0x0000],
        "NOP API 30+/33+ setFitInsetsTypes & setTrustedOverlay",
    )

    # 6. Enable getBarLayoutParams() path on Android 10 (API 29) by changing SDK_INT >= 33 -> >= 1
    patch_words(
        buf, 0x136BC2,
        [0x0013, 0x07E3],
        [0x0013, 0x07F6],
        "initLocation.fallback type->TYPE_APPLICATION_OVERLAY(2038)",
    )
    patch_words(
        buf, 0x136BE2,
        [0x0013, 0x0021],
        [0x0013, 0x0001],
        "initLocation SDK_INT>=33 -> >=1",
    )
    patch_words(
        buf, 0x136CE4,
        [0x0213, 0x0021],
        [0x0213, 0x0001],
        "show() SDK_INT>=33 -> >=1",
    )

    # 7. Skip API 31+ LayoutParams.paramsForRotation loop in getBarLayoutParams()
    #    Replace 1-word `const/4 v2, 4` (0x4212) right after `move-result-object v0` with `return-object v0` (0x0011)
    patch_words(
        buf, 0x13673C,
        [0x4212],
        [0x0011],
        "getBarLayoutParams skip API 31+ paramsForRotation -> return v0",
    )

    # Recompute DEX SHA-1 (over bytes 32..end) and Adler-32 checksum (over bytes 12..end)
    sha1 = hashlib.sha1(buf[32:]).digest()
    buf[12:32] = sha1
    adler = zlib.adler32(buf[12:]) & 0xFFFFFFFF
    struct.pack_into("<I", buf, 8, adler)
    print(f"DEX checksum updated: adler32=0x{adler:08x}, sha1={sha1.hex()[:16]}...")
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
                    data = patch_dex(data)
                zi = zipfile.ZipInfo(info.filename)
                zi.compress_type = info.compress_type
                zi.date_time = info.date_time
                zout.writestr(zi, data)

        sign_apk_v1(unsigned, OUT_APK)
        print(f"SUCCESS -> {OUT_APK} ({os.path.getsize(OUT_APK)} bytes)")


if __name__ == "__main__":
    main()
