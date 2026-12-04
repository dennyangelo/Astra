import os
import struct
import subprocess
import tempfile
import zipfile

from build_canbus_3d_doors import DEXDUMP, OUT_DIR, fix_dex_checksums

SERVICES_IN = os.path.join(OUT_DIR, "from_headunit", "services.jar")
SERVICES_OUT = os.path.join(OUT_DIR, "services_fullscreen.jar")


def patch_services_c2(dex_bytes: bytes) -> bytes:
    dex = bytearray(dex_bytes)
    patches = [
        (0x0F671C, 0x00A0, 65),
        (0x0F6720, 0x0366, 970),
        (0x0F730E, 0x0366, 970),
        (0x0F733E, 0x00A0, 65),
        (0x0F3006, 0x00A0, 65),
        (0x0F300E, 0x0366, 970),
    ]
    for off, expected, new_val in patches:
        cur = struct.unpack_from("<H", dex, off)[0]
        assert cur == expected, f"Mismatch at 0x{off:x}: got 0x{cur:04x}, expected 0x{expected:04x}"
        struct.pack_into("<H", dex, off, new_val)
    return fix_dex_checksums(dex)


def main():
    with zipfile.ZipFile(SERVICES_IN, "r") as zin:
        c2 = patch_services_c2(zin.read("classes2.dex"))
        with tempfile.TemporaryDirectory() as td:
            p = os.path.join(td, "classes2.dex")
            with open(p, "wb") as f:
                f.write(c2)
            subprocess.run([DEXDUMP, "-c", p], check=True)
            print(f"services classes2.dex verified ({len(c2)} bytes)")

        with zipfile.ZipFile(SERVICES_IN, "r") as zin, zipfile.ZipFile(SERVICES_OUT, "w") as zout:
            for item in zin.infolist():
                if item.filename == "classes2.dex":
                    zi = zipfile.ZipInfo("classes2.dex")
                    zi.compress_type = item.compress_type
                    zout.writestr(zi, c2)
                else:
                    zout.writestr(item, zin.read(item.filename))
    print(f"BUILT {SERVICES_OUT} ({os.path.getsize(SERVICES_OUT)} bytes)")


if __name__ == "__main__":
    main()
