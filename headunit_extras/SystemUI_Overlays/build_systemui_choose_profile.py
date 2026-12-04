import hashlib
import os
import struct
import subprocess
import tempfile
import zipfile
import zlib

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
IN_APK = os.path.join(ROOT, "custom_bars_only", "from_headunit", "SystemUIWithLegacyRecents.apk")
OUT_APK = os.path.join(ROOT, "custom_bars_only", "SystemUI_ChooseProfile.apk")
DEXDUMP = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\dexdump.exe"
ZIPALIGN = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\zipalign.exe"


def w_be(hex_str: str) -> bytes:
    """Convert dexdump-style big-endian 16-bit word hex (e.g. '5430 3e42') to raw DEX bytes."""
    raw = bytearray()
    for tok in hex_str.split():
        b = bytes.fromhex(tok)
        assert len(b) == 2
        raw.extend(b)
    return bytes(raw)


def u16le(val: int) -> bytes:
    return struct.pack("<H", val & 0xFFFF)


class Asm:
    def __init__(self):
        self.words: list[bytes] = []
        self.labels = {}
        self.fixups = []

    def label(self, name):
        self.labels[name] = len(self.words)

    def raw(self, hex_str: str):
        for tok in hex_str.split():
            b = bytes.fromhex(tok)
            assert len(b) == 2
            self.words.append(b)

    def op_u16(self, byte0: int, byte1: int, idx: int):
        self.words.append(bytes([byte0 & 0xFF, byte1 & 0xFF]))
        self.words.append(u16le(idx))

    def invoke(self, op_byte: int, arg_count: int, method_idx: int, v_c=0, v_d=0, v_e=0, v_f=0, v_g=0):
        b1 = ((arg_count & 0xF) << 4) | (v_g & 0xF)
        w2 = (v_c & 0xF) | ((v_d & 0xF) << 4) | ((v_e & 0xF) << 8) | ((v_f & 0xF) << 12)
        self.words.append(bytes([op_byte & 0xFF, b1]))
        self.words.append(u16le(method_idx))
        self.words.append(u16le(w2))

    def if_eqz(self, reg: int, target: str):
        pos = len(self.words)
        self.words.append(bytes([0x38, reg & 0xFF]))
        self.words.append(b"\x00\x00")
        self.fixups.append((pos, pos + 1, target))

    def goto(self, target: str):
        pos = len(self.words)
        self.words.append(b"\x28\x00")
        self.fixups.append((pos, pos, target))

    def build(self) -> bytes:
        for ins_pos, off_pos, target in self.fixups:
            rel = self.labels[target] - ins_pos
            if ins_pos == off_pos:
                assert -128 <= rel <= 127
                self.words[off_pos] = bytes([0x28, rel & 0xFF])
            else:
                assert -32768 <= rel <= 32767
                self.words[off_pos] = struct.pack("<h", rel)
        return b"".join(self.words)


def patch_method_bytes(dex: bytearray, code_off: int, expected_size: int, payload: bytes):
    insns_size = struct.unpack_from("<I", dex, code_off + 12)[0]
    assert insns_size == expected_size, f"Expected {expected_size} words at 0x{code_off:x}, got {insns_size}"
    assert len(payload) % 2 == 0
    n_words = len(payload) // 2
    assert n_words <= insns_size, f"Payload {n_words} words > {insns_size}"
    padded = payload + (b"\x00\x00" * (insns_size - n_words))
    dex[code_off + 16 : code_off + 16 + insns_size * 2] = padded


def fix_dex_hashes(dex: bytearray):
    sha1 = hashlib.sha1(dex[32:]).digest()
    dex[12:32] = sha1
    adler = zlib.adler32(dex[12:]) & 0xFFFFFFFF
    struct.pack_into("<I", dex, 8, adler)


def main():
    with zipfile.ZipFile(IN_APK, "r") as zin:
        dex = bytearray(zin.read("classes.dex"))

    # 1. CellularTile.isAvailable()Z @ 0x2b54f4 (registers=1, ins=1, outs=1, insns_size=7)
    a1 = Asm()
    a1.raw("1210")  # const/4 v0, #1
    a1.raw("0f00")  # return v0
    patch_method_bytes(dex, 0x2B54F4, 7, a1.build())

    # 2. CellularTile.handleClick()V @ 0x2b59b0 (registers=4, ins=1, outs=2, insns_size=140)
    a2 = Asm()
    a2.op_u16(0x54, 0x30, 0x423E)               # iget-object v0, v3, QSTileImpl.mHost
    a2.invoke(0x72, 1, 0x7009, v_c=0)           # invoke-interface {v0}, QSHost.collapsePanels()V
    a2.op_u16(0x54, 0x30, 0x423B)               # iget-object v0, v3, QSTileImpl.mContext
    a2.invoke(0x6E, 1, 0x048A, v_c=0)           # Context.getResources()
    a2.raw("0c01")                              # move-result-object v1
    a2.op_u16(0x60, 0x02, 0x33D8)               # sget v2, R$string.cell_data_off_content_description
    a2.invoke(0x6E, 2, 0x05B5, v_c=1, v_d=2)    # Resources.getString(v2)
    a2.raw("0c01")                              # move-result-object v1
    a2.op_u16(0x22, 0x02, 0x00D5)               # new-instance v2, Intent
    a2.invoke(0x70, 2, 0x04BD, v_c=2, v_d=1)    # Intent.<init>(v1)
    a2.op_u16(0x15, 0x01, 0x1000)               # const/high16 v1, 0x10000000
    a2.invoke(0x6E, 2, 0x04C0, v_c=2, v_d=1)    # Intent.addFlags(v1)
    a2.invoke(0x6E, 2, 0x04A3, v_c=0, v_d=2)    # Context.startActivity(v2)
    a2.raw("0e00")                              # return-void
    patch_method_bytes(dex, 0x2B59B0, 140, a2.build())

    # 3. CellularTile.handleUpdateState(SignalState v7, Object v8)V @ 0x2b5cac (registers=9, ins=3, outs=3, insns_size=231)
    a3 = Asm()
    a3.op_u16(0x54, 0x60, 0x423B)               # iget-object v0, v6, mContext
    a3.invoke(0x6E, 1, 0x048A, v_c=0)           # getResources()
    a3.raw("0c01")                              # move-result-object v1
    a3.op_u16(0x60, 0x02, 0x347D)               # sget v2, R$string.mobile_data ("Choose profile")
    a3.invoke(0x6E, 2, 0x05B5, v_c=1, v_d=2)    # getString
    a3.raw("0c02")                              # move-result-object v2
    a3.op_u16(0x5B, 0x72, 0x3EEA)               # iput-object v2, v7, State.label
    a3.op_u16(0x60, 0x02, 0x3480)               # sget v2, R$string.mobile_data_disable_title ("qf_active_profile_name")
    a3.invoke(0x6E, 2, 0x05B5, v_c=1, v_d=2)    # getString
    a3.raw("0c02")                              # move-result-object v2
    a3.invoke(0x6E, 1, 0x0479, v_c=0)           # getContentResolver()
    a3.raw("0c03")                              # move-result-object v3
    a3.invoke(0x71, 2, 0x0BE6, v_c=3, v_d=2)    # Settings$Global.getString(v3, v2)
    a3.raw("0c02")                              # move-result-object v2
    a3.if_eqz(2, "fallback")
    a3.invoke(0x6E, 1, 0xB1D7, v_c=2)           # String.isEmpty()
    a3.raw("0a03")                              # move-result v3
    a3.if_eqz(3, "has_profile")
    a3.label("fallback")
    a3.raw("1213")                              # const/4 v3, 1
    a3.op_u16(0x59, 0x73, 0x3EEE)               # iput v3, v7, State.state
    a3.op_u16(0x60, 0x02, 0x33D7)               # sget v2, R$string.cell_data_off ("Tap to select")
    a3.invoke(0x6E, 2, 0x05B5, v_c=1, v_d=2)    # getString
    a3.raw("0c02")                              # move-result-object v2
    a3.op_u16(0x5B, 0x72, 0x3EEB)               # iput-object v2, v7, State.secondaryLabel
    a3.goto("set_icon")
    a3.label("has_profile")
    a3.raw("1223")                              # const/4 v3, 2
    a3.op_u16(0x59, 0x73, 0x3EEE)               # iput v3, v7, State.state
    a3.op_u16(0x5B, 0x72, 0x3EEB)               # iput-object v2, v7, State.secondaryLabel
    a3.label("set_icon")
    a3.op_u16(0x60, 0x02, 0x2FC7)               # sget v2, R$drawable.ic_qs_mobile_data_on_ex
    a3.invoke(0x71, 1, 0x72E1, v_c=2)           # ResourceIcon.get(v2)
    a3.raw("0c02")                              # move-result-object v2
    a3.op_u16(0x5B, 0x72, 0x3EE7)               # iput-object v2, v7, State.icon
    a3.raw("0e00")                              # return-void
    patch_method_bytes(dex, 0x2B5CAC, 231, a3.build())

    fix_dex_hashes(dex)

    with tempfile.TemporaryDirectory() as td:
        dex_path = os.path.join(td, "classes.dex")
        with open(dex_path, "wb") as f:
            f.write(dex)
        subprocess.run([DEXDUMP, "-c", dex_path], check=True)

        unsigned = os.path.join(td, "unsigned.apk")
        aligned = os.path.join(td, "aligned.apk")
        with zipfile.ZipFile(IN_APK, "r") as zin, zipfile.ZipFile(unsigned, "w") as zout:
            for info in zin.infolist():
                if info.filename.startswith("META-INF/"):
                    continue
                if info.filename == "classes.dex":
                    zout.writestr(info, dex)
                else:
                    zi = zipfile.ZipInfo(info.filename, info.date_time)
                    zi.compress_type = info.compress_type
                    zout.writestr(zi, zin.read(info.filename))
        subprocess.run([ZIPALIGN, "-f", "4", unsigned, aligned], check=True)
        sign_apk_v1(aligned, OUT_APK)

    print(f"BUILT {OUT_APK} ({os.path.getsize(OUT_APK)} bytes)")


if __name__ == "__main__":
    main()
