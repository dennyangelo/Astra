"""Dump the chunk layout of a resources.arsc inside an APK (diagnostic helper).

Usage: python arsc_chunks.py <apk>
"""
import struct
import sys
import zipfile

NAMES = {
    0x0000: "NULL",
    0x0001: "STRING_POOL",
    0x0002: "TABLE",
    0x0003: "XML",
    0x0200: "PKG",
    0x0201: "TYPE",
    0x0202: "TYPE_SPEC",
    0x0203: "LIBRARY",
    0x0204: "OVERLAYABLE",
    0x0205: "OVERLAYABLE_POLICY",
    0x0206: "STAGED_ALIAS",
}


def walk(data, start, end, depth=0):
    off = start
    while off + 8 <= end:
        ctype, hsize, size = struct.unpack_from("<HHI", data, off)
        if size < 8 or off + size > end:
            print("  " * depth + f"[stop] bad chunk @0x{off:x} type=0x{ctype:04x} size={size}")
            return
        name = NAMES.get(ctype, f"0x{ctype:04x}")
        extra = ""
        if ctype == 0x0002:  # table
            pkg_count = struct.unpack_from("<I", data, off + 8)[0]
            extra = f" pkgs={pkg_count}"
        elif ctype == 0x0200:  # package
            pid = struct.unpack_from("<I", data, off + 8)[0]
            tstr, last_pub_type, kstr, last_pub_key = struct.unpack_from("<IIII", data, off + 268)
            extra = (
                f" id=0x{pid:02x} typeStrings=0x{tstr:x} lastPublicType={last_pub_type}"
                f" keyStrings=0x{kstr:x} lastPublicKey={last_pub_key}"
            )
        elif ctype == 0x0202:  # type spec
            tid, res0, res1, count = struct.unpack_from("<BBHI", data, off + 8)
            extra = f" type={tid} count={count}"
        elif ctype == 0x0201:  # type
            tid, flags, res1, count, entries_start = struct.unpack_from("<BBHII", data, off + 8)
            extra = f" type={tid} count={count} entriesStart=0x{entries_start:x}"
        print("  " * depth + f"@0x{off:08x} {name:<18} header={hsize} size={size}{extra}")
        if ctype in (0x0002, 0x0200):
            walk(data, off + hsize, off + size, depth + 1)
        off += size


def main():
    apk = sys.argv[1]
    with zipfile.ZipFile(apk) as z:
        data = z.read("resources.arsc")
    print(f"resources.arsc = {len(data)} bytes")
    walk(data, 0, len(data))


if __name__ == "__main__":
    main()
