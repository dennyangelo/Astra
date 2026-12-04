import hashlib
import os
import struct
import subprocess
import tempfile
import zipfile
import zlib

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
OUT_DIR = os.path.join(ROOT, "custom_bars_only")
CANBUS_IN = os.path.join(OUT_DIR, "from_headunit", "QF_Canbus.apk")
ASTRA_DIR = os.path.join(OUT_DIR, "astra3d_assets")
OUT_APK = os.path.join(OUT_DIR, "QF_Canbus_3D.apk")

AAPT2 = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\aapt2.exe"
ZIPALIGN = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\zipalign.exe"
DEXDUMP = r"C:\Users\denny\AppData\Local\Android\Sdk\build-tools\36.1.0\dexdump.exe"
ANDROID_JAR = r"C:\Users\denny\AppData\Local\Android\Sdk\platforms\android-29\android.jar"


def uleb128(val: int) -> bytes:
    out = bytearray()
    while True:
        b = val & 0x7F
        val >>= 7
        if val:
            out.append(b | 0x80)
        else:
            out.append(b)
            break
    return bytes(out)


def sleb128(val: int) -> bytes:
    out = bytearray()
    more = True
    while more:
        b = val & 0x7F
        val >>= 7
        if (val == 0 and (b & 0x40) == 0) or (val == -1 and (b & 0x40) != 0):
            more = False
        else:
            b |= 0x80
        out.append(b)
    return bytes(out)


def read_uleb(buf: bytes, off: int):
    res, shift = 0, 0
    while True:
        b = buf[off]
        off += 1
        res |= (b & 0x7F) << shift
        if not (b & 0x80):
            break
        shift += 7
    return res, off


def fix_dex_checksums(dex: bytearray) -> bytes:
    struct.pack_into("<I", dex, 32, len(dex))
    dex[12:32] = hashlib.sha1(dex[32:]).digest()
    struct.pack_into("<I", dex, 8, zlib.adler32(dex[12:]) & 0xFFFFFFFF)
    return bytes(dex)


class DexBuilder:
    def __init__(self):
        self.strings = set()
        self.types = set()
        self.protos = set()
        self.fields = set()  # (cls, type, name)
        self.methods = set()  # (cls, ret_type, tuple(param_types), name)

    def add_str(self, s: str):
        self.strings.add(s)

    def add_type(self, t: str):
        self.strings.add(t)
        self.types.add(t)

    def add_proto(self, ret: str, params=()):
        self.add_type(ret)
        for p in params:
            self.add_type(p)
        shorty = ("L" if len(ret) > 1 else ret) + "".join("L" if len(p) > 1 else p for p in params)
        self.add_str(shorty)
        self.protos.add((ret, tuple(params)))

    def add_field(self, cls: str, typ: str, name: str):
        self.add_type(cls)
        self.add_type(typ)
        self.add_str(name)
        fkey = (cls, typ, name)
        self.fields.add(fkey)
        return fkey

    def add_method(self, cls: str, name: str, ret: str, params=()):
        self.add_type(cls)
        self.add_str(name)
        self.add_proto(ret, params)
        mkey = (cls, ret, tuple(params), name)
        self.methods.add(mkey)
        return mkey

    def build(self, class_defs: list) -> bytes:
        s_list = sorted(self.strings)
        s_idx = {s: i for i, s in enumerate(s_list)}

        t_list = sorted(self.types, key=lambda t: s_idx[t])
        t_idx = {t: i for i, t in enumerate(t_list)}

        p_list = sorted(self.protos, key=lambda pr: (t_idx[pr[0]], [t_idx[p] for p in pr[1]]))
        p_idx = {p: i for i, p in enumerate(p_list)}

        f_list = sorted(self.fields, key=lambda f: (t_idx[f[0]], s_idx[f[2]], t_idx[f[1]]))
        f_idx = {f: i for i, f in enumerate(f_list)}

        m_list = sorted(self.methods, key=lambda m: (t_idx[m[0]], s_idx[m[3]], p_idx[(m[1], m[2])]))
        m_idx = {m: i for i, m in enumerate(m_list)}

        def encode_code_item(regs, ins, outs, insns_words, tries=None, catch_all=None):
            buf = bytearray()
            tries_sz = 1 if tries else 0
            buf += struct.pack("<HHHHII", regs, ins, outs, tries_sz, 0, len(insns_words))
            for w in insns_words:
                buf += struct.pack("<H", w & 0xFFFF)
            if tries:
                if len(insns_words) % 2 == 1:
                    buf += b"\x00\x00"
                start_addr, insn_count = tries
                buf += struct.pack("<IHH", start_addr, insn_count, 1)
                buf += uleb128(1)
                buf += sleb128(0)
                buf += uleb128(catch_all)
            while len(buf) % 4 != 0:
                buf += b"\x00"
            return bytes(buf)

        string_ids_off = 0x70
        type_ids_off = string_ids_off + 4 * len(s_list)
        proto_ids_off = type_ids_off + 4 * len(t_list)
        field_ids_off = proto_ids_off + 12 * len(p_list)
        method_ids_off = field_ids_off + 8 * len(f_list)
        class_defs_off = method_ids_off + 8 * len(m_list)
        data_off = class_defs_off + 32 * len(class_defs)

        data = bytearray()

        type_list_offs = {}
        for pr in p_list:
            _, params = pr
            if params:
                while (data_off + len(data)) % 4 != 0:
                    data.append(0)
                type_list_offs[pr] = data_off + len(data)
                data += struct.pack("<I", len(params))
                for p in params:
                    data += struct.pack("<H", t_idx[p])
            else:
                type_list_offs[pr] = 0

        code_offs = {}
        total_methods = 0
        for cdef in class_defs:
            for m in cdef["methods"]:
                total_methods += 1
                while (data_off + len(data)) % 4 != 0:
                    data.append(0)
                code_offs[(cdef["type"], m["name"])] = data_off + len(data)
                insns_words = m["assemble"](s_idx, t_idx, f_idx, m_idx)
                data += encode_code_item(
                    m["regs"], m["ins"], m["outs"], insns_words, m.get("tries"), m.get("catch_all")
                )

        class_data_offs = {}
        for cdef in class_defs:
            class_data_offs[cdef["type"]] = data_off + len(data)
            cd = bytearray()
            sfs = cdef.get("static_fields", [])
            ifs = cdef.get("instance_fields", [])
            dms = [m for m in cdef["methods"] if m["direct"]]
            vms = [m for m in cdef["methods"] if not m["direct"]]
            cd += uleb128(len(sfs)) + uleb128(len(ifs)) + uleb128(len(dms)) + uleb128(len(vms))
            for fgroup in (sfs, ifs):
                prev = 0
                for fld in sorted(fgroup, key=lambda x: f_idx[x["key"]]):
                    idx = f_idx[fld["key"]]
                    cd += uleb128(idx - prev) + uleb128(fld["access"])
                    prev = idx
            for mgroup in (dms, vms):
                prev = 0
                for m in sorted(mgroup, key=lambda x: m_idx[x["key"]]):
                    idx = m_idx[m["key"]]
                    cd += uleb128(idx - prev) + uleb128(m["access"]) + uleb128(code_offs[(cdef["type"], m["name"])])
                    prev = idx
            data += cd

        str_data_offs = {}
        for s in s_list:
            str_data_offs[s] = data_off + len(data)
            data += uleb128(len(s)) + s.encode("utf-8") + b"\x00"

        while (data_off + len(data)) % 4 != 0:
            data.append(0)
        map_off = data_off + len(data)
        map_items = [
            (0x0000, 1, 0),
            (0x0001, len(s_list), string_ids_off),
            (0x0002, len(t_list), type_ids_off),
            (0x0003, len(p_list), proto_ids_off),
            (0x0005, len(m_list), method_ids_off),
            (0x0006, len(class_defs), class_defs_off),
            (0x2002, len(s_list), str_data_offs[s_list[0]]),
            (0x2000, len(class_defs), min(class_data_offs.values())),
            (0x1000, 1, map_off),
        ]
        if f_list:
            map_items.append((0x0004, len(f_list), field_ids_off))
        tl_offs = [v for v in type_list_offs.values() if v]
        if tl_offs:
            map_items.append((0x1001, len(tl_offs), min(tl_offs)))
        map_items.append((0x2001, total_methods, min(code_offs.values())))
        map_items.sort(key=lambda x: x[2])
        map_buf = bytearray(struct.pack("<I", len(map_items)))
        for tcode, cnt, off in map_items:
            map_buf += struct.pack("<HHII", tcode, 0, cnt, off)
        data += map_buf
        while (data_off + len(data)) % 4 != 0:
            data.append(0)

        out = bytearray(data_off)
        out[0:8] = b"dex\n035\x00"
        file_size = data_off + len(data)
        struct.pack_into("<II", out, 32, file_size, 0x70)
        struct.pack_into("<II", out, 40, 0x12345678, 0)
        struct.pack_into("<II", out, 48, 0, map_off)
        struct.pack_into("<II", out, 56, len(s_list), string_ids_off)
        struct.pack_into("<II", out, 64, len(t_list), type_ids_off)
        struct.pack_into("<II", out, 72, len(p_list), proto_ids_off)
        struct.pack_into("<II", out, 80, len(f_list), field_ids_off if f_list else 0)
        struct.pack_into("<II", out, 88, len(m_list), method_ids_off)
        struct.pack_into("<II", out, 96, len(class_defs), class_defs_off)
        struct.pack_into("<II", out, 104, len(data), data_off)

        for i, s in enumerate(s_list):
            struct.pack_into("<I", out, string_ids_off + i * 4, str_data_offs[s])
        for i, t in enumerate(t_list):
            struct.pack_into("<I", out, type_ids_off + i * 4, s_idx[t])
        for i, pr in enumerate(p_list):
            ret, params = pr
            shorty = ("L" if len(ret) > 1 else ret) + "".join("L" if len(p) > 1 else p for p in params)
            struct.pack_into("<III", out, proto_ids_off + i * 12, s_idx[shorty], t_idx[ret], type_list_offs[pr])
        for i, f in enumerate(f_list):
            struct.pack_into("<HHI", out, field_ids_off + i * 8, t_idx[f[0]], t_idx[f[1]], s_idx[f[2]])
        for i, m in enumerate(m_list):
            struct.pack_into("<HHI", out, method_ids_off + i * 8, t_idx[m[0]], p_idx[(m[1], m[2])], s_idx[m[3]])

        for i, cdef in enumerate(class_defs):
            struct.pack_into(
                "<IIIIIIII",
                out,
                class_defs_off + i * 32,
                t_idx[cdef["type"]],
                0x0001,
                t_idx[cdef["super"]],
                0,
                0xFFFFFFFF,
                0,
                class_data_offs[cdef["type"]],
                0,
            )
        out += data
        return fix_dex_checksums(out)


def build_classes3_dex() -> bytes:
    db = DexBuilder()
    CLS = "Lcom/qiyi/Z3D__;"
    RCV = "Lcom/qiyi/Z3DRcv;"
    OBJ = "Ljava/lang/Object;"
    STR = "Ljava/lang/String;"
    CLASS = "Ljava/lang/Class;"
    FIELD = "Ljava/lang/reflect/Field;"
    METHOD = "Ljava/lang/reflect/Method;"
    SB = "Ljava/lang/StringBuilder;"
    ARR_OBJ = "[Ljava/lang/Object;"
    ARR_CLS = "[Ljava/lang/Class;"
    BYTE_TYPE = "Ljava/lang/Byte;"
    CTX = "Landroid/content/Context;"
    INTENT = "Landroid/content/Intent;"
    IFILTER = "Landroid/content/IntentFilter;"
    BRCV = "Landroid/content/BroadcastReceiver;"
    VIEW = "Landroid/view/View;"
    WV = "Landroid/webkit/WebView;"
    WS = "Landroid/webkit/WebSettings;"
    CB = "Landroid/webkit/ValueCallback;"

    for s in [
        "astra3d",
        "mDoorWindowParentView",
        "mDoorWindowBean",
        "mContext",
        "mCurDoorState",
        "mLeftFrontDoor",
        "mRightFrontDoor",
        "mLeftBackDoor",
        "mRightBackDoor",
        "mBonnet",
        "mTrunk",
        "file:///android_asset/astra3d/index.html#",
        "if(window.__setDoors)window.__setDoors(",
        ",",
        ");",
        "com.qf.vehicle.TEST_3D_DOOR",
        "lf",
        "rf",
        "lr",
        "rr",
        "hood",
        "trunk",
        "updateDoorWindow",
        "hide",
        "com.qf.vehicle.entity.DoorWindow",
        "com.qf.vehicle.view.floatview.WindowDoor",
        "com.qf.astra3d.UPDATE_DOORS",
        "com.qf.astra3d",
        "com.qf.astra3d.DoorReceiver",
    ]:
        db.add_str(s)

    F_WD = db.add_field(CLS, OBJ, "wd")
    F_REG = db.add_field(CLS, "Z", "reg")

    M_OBJ_INIT = db.add_method(OBJ, "<init>", "V")
    M_Z3D_INIT = db.add_method(CLS, "<init>", "V")
    M_Z3D_EQ = db.add_method(CLS, "equals", "Z", (OBJ,))
    M_RCV_INIT = db.add_method(RCV, "<init>", "V")
    M_RCV_SUPER_INIT = db.add_method(BRCV, "<init>", "V")
    M_RCV_ONRCV = db.add_method(RCV, "onReceive", "V", (CTX, INTENT))

    M_VIEW_FIND_TAG = db.add_method(VIEW, "findViewWithTag", VIEW, (OBJ,))
    M_WV_EVAL = db.add_method(WV, "evaluateJavascript", "V", (STR, CB))
    M_WV_GET_TAG = db.add_method(WV, "getTag", OBJ, ("I",))
    M_WV_SET_TAG = db.add_method(WV, "setTag", "V", ("I", OBJ))
    M_WV_SET_BG = db.add_method(WV, "setBackgroundColor", "V", ("I",))
    M_WV_GET_SET = db.add_method(WV, "getSettings", WS)
    M_WS_JS = db.add_method(WS, "setJavaScriptEnabled", "V", ("Z",))
    M_WS_FILE = db.add_method(WS, "setAllowFileAccess", "V", ("Z",))
    M_WV_LOAD = db.add_method(WV, "loadUrl", "V", (STR,))
    M_OBJ_CLS = db.add_method(OBJ, "getClass", CLASS)
    M_CLS_FLD = db.add_method(CLASS, "getDeclaredField", FIELD, (STR,))
    M_CLS_METH = db.add_method(CLASS, "getDeclaredMethod", METHOD, (STR, ARR_CLS))
    M_CLS_CTOR = db.add_method(CLASS, "getDeclaredConstructor", "Ljava/lang/reflect/Constructor;", (ARR_CLS,))
    M_CTOR_NEW = db.add_method("Ljava/lang/reflect/Constructor;", "newInstance", OBJ, (ARR_OBJ,))
    M_CLS_NEW = db.add_method(CLASS, "newInstance", OBJ)
    M_CLS_FORNAME = db.add_method(CLASS, "forName", CLASS, (STR,))
    M_FLD_ACC = db.add_method(FIELD, "setAccessible", "V", ("Z",))
    M_FLD_GET = db.add_method(FIELD, "get", OBJ, (OBJ,))
    M_FLD_BYTE = db.add_method(FIELD, "getByte", "B", (OBJ,))
    M_FLD_INT = db.add_method(FIELD, "getInt", "I", (OBJ,))
    M_FLD_SETBYTE = db.add_method(FIELD, "setByte", "V", (OBJ, "B"))
    M_METH_ACC = db.add_method(METHOD, "setAccessible", "V", ("Z",))
    M_METH_INV = db.add_method(METHOD, "invoke", OBJ, (OBJ, ARR_OBJ))
    M_SB_INIT = db.add_method(SB, "<init>", "V")
    M_SB_APP_STR = db.add_method(SB, "append", SB, (STR,))
    M_SB_APP_INT = db.add_method(SB, "append", SB, ("I",))
    M_SB_TOSTR = db.add_method(SB, "toString", STR)
    M_IFILTER_INIT = db.add_method(IFILTER, "<init>", "V", (STR,))
    M_CTX_REG = db.add_method(CTX, "registerReceiver", INTENT, (BRCV, IFILTER))
    M_INT_INT = db.add_method(INTENT, "getIntExtra", "I", (STR, "I"))
    M_INT_INIT_ACT = db.add_method(INTENT, "<init>", "V", (STR,))
    M_INT_SET_CLS = db.add_method(INTENT, "setClassName", INTENT, (STR, STR))
    M_INT_PUT_INT = db.add_method(INTENT, "putExtra", INTENT, (STR, "I"))
    M_CTX_SEND_BC = db.add_method(CTX, "sendBroadcast", "V", (INTENT,))
    M_LOG_E = db.add_method("Landroid/util/Log;", "e", "I", (STR, STR))
    M_LOG_STK = db.add_method("Landroid/util/Log;", "getStackTraceString", STR, ("Ljava/lang/Throwable;",))
    db.add_type(BYTE_TYPE)

    def emit_inv(w, m_idx, op, mkey, *regs):
        cnt = len(regs)
        c = regs[0] if cnt > 0 else 0
        d = regs[1] if cnt > 1 else 0
        e = regs[2] if cnt > 2 else 0
        f = regs[3] if cnt > 3 else 0
        g = regs[4] if cnt > 4 else 0
        w.extend([op | (cnt << 12) | (g << 8), m_idx[mkey], c | (d << 4) | (e << 8) | (f << 12)])

    def asm_init_z3d(s_idx, t_idx, f_idx, m_idx):
        return [0x1070, m_idx[M_OBJ_INIT], 0x0000, 0x000E]

    def asm_init_rcv(s_idx, t_idx, f_idx, m_idx):
        return [0x1070, m_idx[M_RCV_SUPER_INIT], 0x0000, 0x000E]

    def asm_equals(s_idx, t_idx, f_idx, m_idx):
        # v0..v11 locals, v12 = this, v13 = WindowDoor (regs=14, ins=2, outs=3)
        w = []

        def cstr(reg, s):
            w.extend([0x001A | (reg << 8), s_idx[s]])

        def c4(reg, val):
            w.append(0x0012 | (reg << 8) | ((val & 0xF) << 12))

        def c32(reg, val):
            w.extend([0x0014 | (reg << 8), val & 0xFFFF, (val >> 16) & 0xFFFF])

        # If v13 is Context (called from VehicleService.onCreate), just register Z3DRcv & return true!
        w.extend([0x0020 | (0 << 8) | (13 << 12), t_idx[CTX]])  # instance-of v0, v13, Context
        eqz_not_ctx = len(w)
        w.extend([0x0038 | (0 << 8), 0])
        w.extend([0x0063 | (0 << 8), f_idx[F_REG]])
        nez_ctx_done = len(w)
        w.extend([0x0039 | (0 << 8), 0])
        c4(0, 1)
        w.extend([0x006A | (0 << 8), f_idx[F_REG]])
        w.extend([0x001F | (13 << 8), t_idx[CTX]])
        w.extend([0x0022 | (3 << 8), t_idx[RCV]])
        emit_inv(w, m_idx, 0x70, M_RCV_INIT, 3)
        w.extend([0x0022 | (4 << 8), t_idx[IFILTER]])
        cstr(5, "com.qf.vehicle.TEST_3D_DOOR")
        emit_inv(w, m_idx, 0x70, M_IFILTER_INIT, 4, 5)
        emit_inv(w, m_idx, 0x6E, M_CTX_REG, 13, 3, 4)
        goto_ctx_ret = len(w)
        w.extend([0x0029, 0])

        not_ctx_off = len(w)
        w[eqz_not_ctx + 1] = not_ctx_off - eqz_not_ctx

        # Z3D__.wd = v13 (WindowDoor)
        w.extend([0x0069 | (13 << 8), f_idx[F_WD]])
        # v1 = v13.getClass()
        emit_inv(w, m_idx, 0x6E, M_OBJ_CLS, 13)
        w.append(0x010C)

        # Register TEST_3D_DOOR broadcast receiver once if !Z3D__.reg
        w.extend([0x0063 | (0 << 8), f_idx[F_REG]])  # sget-boolean v0, F_REG
        nez_skip_reg = len(w)
        w.extend([0x0039 | (0 << 8), 0])
        c4(0, 1)
        w.extend([0x006A | (0 << 8), f_idx[F_REG]])  # sput-boolean v0, F_REG
        cstr(2, "mContext")
        emit_inv(w, m_idx, 0x6E, M_CLS_FLD, 1, 2)
        w.append(0x020C)
        c4(3, 1)
        emit_inv(w, m_idx, 0x6E, M_FLD_ACC, 2, 3)
        emit_inv(w, m_idx, 0x6E, M_FLD_GET, 2, 13)
        w.append(0x020C)  # v2 = Context
        eqz_skip_reg = len(w)
        w.extend([0x0038 | (2 << 8), 0])
        w.extend([0x001F | (2 << 8), t_idx[CTX]])
        w.extend([0x0022 | (3 << 8), t_idx[RCV]])
        emit_inv(w, m_idx, 0x70, M_RCV_INIT, 3)
        w.extend([0x0022 | (4 << 8), t_idx[IFILTER]])
        cstr(5, "com.qf.vehicle.TEST_3D_DOOR")
        emit_inv(w, m_idx, 0x70, M_IFILTER_INIT, 4, 5)
        emit_inv(w, m_idx, 0x6E, M_CTX_REG, 2, 3, 4)
        skip_reg_off = len(w)
        w[nez_skip_reg + 1] = skip_reg_off - nez_skip_reg
        w[eqz_skip_reg + 1] = skip_reg_off - eqz_skip_reg

        # Get mContext -> v2
        cstr(2, "mContext")
        emit_inv(w, m_idx, 0x6E, M_CLS_FLD, 1, 2)
        w.append(0x020C)
        c4(3, 1)
        emit_inv(w, m_idx, 0x6E, M_FLD_ACC, 2, 3)
        emit_inv(w, m_idx, 0x6E, M_FLD_GET, 2, 13)
        w.append(0x020C)
        eqz_ret1_a = len(w)
        w.extend([0x0038 | (2 << 8), 0])
        w.extend([0x001F | (2 << 8), t_idx[CTX]])

        for reg in range(5, 11):
            c4(reg, 0)
        # If mCurDoorState == 0 (e.g. WindowDoor.hide()), send 0,0,0,0,0,0 immediately
        cstr(0, "mCurDoorState")
        emit_inv(w, m_idx, 0x6E, M_CLS_FLD, 1, 0)
        w.append(0x000C)
        c4(4, 1)
        emit_inv(w, m_idx, 0x6E, M_FLD_ACC, 0, 4)
        emit_inv(w, m_idx, 0x6E, M_FLD_INT, 0, 13)
        w.append(0x000A | (0 << 8))
        eqz_hidden = len(w)
        w.extend([0x0038 | (0 << 8), 0])

        # Get mDoorWindowBean (may be null during initView! If null -> default 0,0,0,0,0,0)
        cstr(3, "mDoorWindowBean")
        emit_inv(w, m_idx, 0x6E, M_CLS_FLD, 1, 3)
        w.append(0x030C)
        c4(4, 1)
        emit_inv(w, m_idx, 0x6E, M_FLD_ACC, 3, 4)
        emit_inv(w, m_idx, 0x6E, M_FLD_GET, 3, 13)
        w.append(0x030C)

        eqz_null_bean = len(w)
        w.extend([0x0038 | (3 << 8), 0])

        emit_inv(w, m_idx, 0x6E, M_OBJ_CLS, 3)
        w.append(0x040C)
        fld_names = ["mLeftFrontDoor", "mRightFrontDoor", "mLeftBackDoor", "mRightBackDoor", "mBonnet", "mTrunk"]
        for idx, fn in enumerate(fld_names):
            reg = 5 + idx
            cstr(0, fn)
            emit_inv(w, m_idx, 0x6E, M_CLS_FLD, 4, 0)
            w.append(0x000C)
            c4(1, 1)
            emit_inv(w, m_idx, 0x6E, M_FLD_ACC, 0, 1)
            emit_inv(w, m_idx, 0x6E, M_FLD_BYTE, 0, 3)
            w.append(0x000A | (reg << 8))

        after_bean_off = len(w)
        w[eqz_hidden + 1] = after_bean_off - eqz_hidden
        w[eqz_null_bean + 1] = after_bean_off - eqz_null_bean

        # Send explicit broadcast to com.qf.astra3d/.DoorReceiver
        w.extend([0x0022 | (0 << 8), t_idx[INTENT]])
        cstr(1, "com.qf.astra3d.UPDATE_DOORS")
        emit_inv(w, m_idx, 0x70, M_INT_INIT_ACT, 0, 1)
        cstr(1, "com.qf.astra3d")
        cstr(3, "com.qf.astra3d.DoorReceiver")
        emit_inv(w, m_idx, 0x6E, M_INT_SET_CLS, 0, 1, 3)
        for idx, k in enumerate(("lf", "rf", "lr", "rr", "hood", "trunk")):
            cstr(1, k)
            emit_inv(w, m_idx, 0x6E, M_INT_PUT_INT, 0, 1, 5 + idx)
        emit_inv(w, m_idx, 0x6E, M_CTX_SEND_BC, 2, 0)

        ret_true_off = len(w)
        w[nez_ctx_done + 1] = ret_true_off - nez_ctx_done
        w[goto_ctx_ret + 1] = ret_true_off - goto_ctx_ret
        w[eqz_ret1_a + 1] = ret_true_off - eqz_ret1_a
        c4(0, 1)
        w.append(0x000F | (0 << 8))

        catch_off = len(w)
        w.append(0x000D | (0 << 8))
        emit_inv(w, m_idx, 0x71, M_LOG_STK, 0)
        w.append(0x000C)
        cstr(1, "astra3d")
        emit_inv(w, m_idx, 0x71, M_LOG_E, 1, 0)
        c4(0, 0)
        w.append(0x000F | (0 << 8))
        return w, (0, ret_true_off), catch_off

    def asm_onreceive(s_idx, t_idx, f_idx, m_idx):
        # v0..v11 locals, v12=this, v13=ctx, v14=intent (regs=15, ins=3, outs=3)
        w = []

        def cstr(reg, s):
            w.extend([0x001A | (reg << 8), s_idx[s]])

        def c4(reg, val):
            w.append(0x0012 | (reg << 8) | ((val & 0xF) << 12))

        # v0 = Z3D__.wd; if null, create new WindowDoor(ctx) and save to Z3D__.wd
        w.extend([0x0062 | (0 << 8), f_idx[F_WD]])
        nez_have_wd = len(w)
        w.extend([0x0039 | (0 << 8), 0])
        cstr(1, "com.qf.vehicle.view.floatview.WindowDoor")
        emit_inv(w, m_idx, 0x71, M_CLS_FORNAME, 1)
        w.append(0x010C)
        c4(2, 1)
        w.extend([0x0023 | (2 << 8) | (2 << 12), t_idx[ARR_CLS]])
        w.extend([0x001C | (3 << 8), t_idx[CTX]])  # const-class v3, Context
        c4(4, 0)
        w.extend([0x004D | (3 << 8), (2 & 0xFF) | (4 << 8)])
        emit_inv(w, m_idx, 0x6E, M_CLS_CTOR, 1, 2)
        w.append(0x010C)
        c4(2, 1)
        w.extend([0x0023 | (2 << 8) | (2 << 12), t_idx[ARR_OBJ]])
        w.extend([0x004D | (13 << 8), (2 & 0xFF) | (4 << 8)])
        emit_inv(w, m_idx, 0x6E, M_CTOR_NEW, 1, 2)
        w.append(0x000C)
        w.extend([0x0069 | (0 << 8), f_idx[F_WD]])
        have_wd_off = len(w)
        w[nez_have_wd + 1] = have_wd_off - nez_have_wd
        eqz_ret = len(w)
        w.extend([0x0038 | (0 << 8), 0])

        # Read 6 ints from intent into v5..v10, v11 = OR sum
        c4(11, 0)
        c4(2, 0)
        for idx, k in enumerate(["lf", "rf", "lr", "rr", "hood", "trunk"]):
            reg = 5 + idx
            cstr(1, k)
            emit_inv(w, m_idx, 0x6E, M_INT_INT, 14, 1, 2)
            w.append(0x000A | (reg << 8))
            w.extend([0x0096 | (11 << 8), (11 & 0xFF) | (reg << 8)])  # or-int v11, v11, reg

        # v1 = Class.forName("com.qf.vehicle.entity.DoorWindow"); v2 = v1.newInstance()
        cstr(1, "com.qf.vehicle.entity.DoorWindow")
        emit_inv(w, m_idx, 0x71, M_CLS_FORNAME, 1)
        w.append(0x010C)
        emit_inv(w, m_idx, 0x6E, M_CLS_NEW, 1)
        w.append(0x020C)  # v2 = new DoorWindow()

        for idx, fn in enumerate(["mLeftFrontDoor", "mRightFrontDoor", "mLeftBackDoor", "mRightBackDoor", "mBonnet", "mTrunk"]):
            reg = 5 + idx
            cstr(3, fn)
            emit_inv(w, m_idx, 0x6E, M_CLS_FLD, 1, 3)
            w.append(0x030C)
            c4(4, 1)
            emit_inv(w, m_idx, 0x6E, M_FLD_ACC, 3, 4)
            w.append(0x008D | (reg << 8) | (reg << 12))  # int-to-byte reg, reg
            emit_inv(w, m_idx, 0x6E, M_FLD_SETBYTE, 3, 2, reg)

        # v3 = wd.getClass()
        emit_inv(w, m_idx, 0x6E, M_OBJ_CLS, 0)
        w.append(0x030C)

        # if (v11 == 0) -> hide(), else updateDoorWindow(bean)
        eqz_hide = len(w)
        w.extend([0x0038 | (11 << 8), 0])

        # updateDoorWindow(DoorWindow)
        cstr(4, "updateDoorWindow")
        c4(5, 1)
        w.extend([0x0023 | (5 << 8) | (5 << 12), t_idx[ARR_CLS]])  # new-array v5, v5, Class[]
        c4(6, 0)
        w.extend([0x004D | (1 << 8), (5 & 0xFF) | (6 << 8)])  # aput-object v1, v5[v6]
        emit_inv(w, m_idx, 0x6E, M_CLS_METH, 3, 4, 5)
        w.append(0x040C)
        c4(5, 1)
        emit_inv(w, m_idx, 0x6E, M_METH_ACC, 4, 5)
        w.extend([0x0023 | (5 << 8) | (5 << 12), t_idx[ARR_OBJ]])  # new-array v5, v5(1), Object[]
        w.extend([0x004D | (2 << 8), (5 & 0xFF) | (6 << 8)])  # aput-object v2, v5[0]
        emit_inv(w, m_idx, 0x6E, M_METH_INV, 4, 0, 5)
        goto_ret = len(w)
        w.extend([0x0029, 0])

        hide_off = len(w)
        w[eqz_hide + 1] = hide_off - eqz_hide
        cstr(4, "hide")
        c4(5, 0)
        w.extend([0x0023 | (5 << 8) | (5 << 12), t_idx[ARR_CLS]])
        emit_inv(w, m_idx, 0x6E, M_CLS_METH, 3, 4, 5)
        w.append(0x040C)
        c4(5, 1)
        emit_inv(w, m_idx, 0x6E, M_METH_ACC, 4, 5)
        c4(5, 0)
        emit_inv(w, m_idx, 0x6E, M_METH_INV, 4, 0, 5)
        w.extend([0x0022 | (4 << 8), t_idx[INTENT]])
        cstr(5, "com.qf.astra3d.UPDATE_DOORS")
        emit_inv(w, m_idx, 0x70, M_INT_INIT_ACT, 4, 5)
        cstr(5, "com.qf.astra3d")
        cstr(6, "com.qf.astra3d.DoorReceiver")
        emit_inv(w, m_idx, 0x6E, M_INT_SET_CLS, 4, 5, 6)
        emit_inv(w, m_idx, 0x6E, M_CTX_SEND_BC, 13, 4)

        ret_off = len(w)
        w[eqz_ret + 1] = ret_off - eqz_ret
        w[goto_ret + 1] = ret_off - goto_ret
        w.append(0x000E)

        catch_off = len(w)
        w.append(0x000D | (0 << 8))
        emit_inv(w, m_idx, 0x71, M_LOG_STK, 0)
        w.append(0x000C)
        cstr(1, "astra3d")
        emit_inv(w, m_idx, 0x71, M_LOG_E, 1, 0)
        w.append(0x000E)
        return w, (0, ret_off), catch_off

    dry_eq = asm_equals({s: 0 for s in db.strings}, {t: 0 for t in db.types}, {f: 0 for f in db.fields}, {m: 0 for m in db.methods})
    dry_rcv = asm_onreceive({s: 0 for s in db.strings}, {t: 0 for t in db.types}, {f: 0 for f in db.fields}, {m: 0 for m in db.methods})

    class_defs = [
        {
            "type": CLS,
            "super": OBJ,
            "static_fields": [
                {"key": F_WD, "access": 0x0009},   # PUBLIC STATIC
                {"key": F_REG, "access": 0x0009},
            ],
            "methods": [
                {"name": "<init>", "key": M_Z3D_INIT, "direct": True, "access": 0x10001, "regs": 1, "ins": 1, "outs": 1, "assemble": asm_init_z3d},
                {"name": "equals", "key": M_Z3D_EQ, "direct": False, "access": 0x0001, "regs": 14, "ins": 2, "outs": 3, "tries": dry_eq[1], "catch_all": dry_eq[2], "assemble": lambda s, t, f, m: asm_equals(s, t, f, m)[0]},
            ],
        },
        {
            "type": RCV,
            "super": BRCV,
            "methods": [
                {"name": "<init>", "key": M_RCV_INIT, "direct": True, "access": 0x10001, "regs": 1, "ins": 1, "outs": 1, "assemble": asm_init_rcv},
                {"name": "onReceive", "key": M_RCV_ONRCV, "direct": False, "access": 0x0001, "regs": 15, "ins": 3, "outs": 3, "tries": dry_rcv[1], "catch_all": dry_rcv[2], "assemble": lambda s, t, f, m: asm_onreceive(s, t, f, m)[0]},
            ],
        },
    ]
    return db.build(class_defs)


def patch_classes2_dex(dex_bytes: bytes) -> bytes:
    dex = bytearray(dex_bytes)
    str_size, str_off = struct.unpack_from("<II", dex, 56)

    def get_str(idx):
        off = struct.unpack_from("<I", dex, str_off + idx * 4)[0]
        _, off = read_uleb(dex, off)
        return dex[off : dex.index(0, off)].decode("utf-8", "replace")

    s_off = struct.unpack_from("<I", dex, str_off + 0x4619 * 4)[0]
    assert get_str(0x4619) == "com.qiyi.video"
    dex[s_off : s_off + 16] = b"\x0ecom.qiyi.Z3D__\x00"

    M_FORNAME, M_NEWINST, M_EQUALS = 0x7144, 0x715D, 0x71AE

    def z3d_call(this_reg: int):
        return [
            0x001A | (0 << 8), 0x4619,
            0x1071, M_FORNAME, 0x0000,
            0x000C | (0 << 8),
            0x106E, M_NEWINST, 0x0000,
            0x000C | (0 << 8),
            0x206E, M_EQUALS, (0 | (this_reg << 4)),
        ]

    # 1. Patch WindowDoor.initView() (coff=0x2AF26C, regs=6, ins=1, outs=3, sz=344) at 211..277 -> jump to 278
    c_init = 0x2AF26C
    regs, ins, outs, tries, dbg, sz = struct.unpack_from("<HHHHII", dex, c_init)
    assert (regs, ins, tries, sz) == (6, 1, 0, 344)
    zc = z3d_call(regs - ins)
    hook_init = zc + [0x0028 | (((278 - (211 + len(zc))) & 0xFF) << 8)]
    for k, w in enumerate(hook_init):
        struct.pack_into("<H", dex, c_init + 16 + (211 + k) * 2, w)
    for k in range(211 + len(hook_init), 278):
        struct.pack_into("<H", dex, c_init + 16 + k * 2, 0x0000)

    # 2. Patch WindowDoor.updateCarDoorView() (coff=0x2AF82C, regs=6, ins=1, outs=2, sz=240) at 145..239
    c_upd = 0x2AF82C
    regs, ins, outs, tries, dbg, sz = struct.unpack_from("<HHHHII", dex, c_upd)
    assert (regs, ins, outs, tries, sz) == (6, 1, 2, 0, 240)
    hook_upd = z3d_call(regs - ins) + [0x000E]
    for k, w in enumerate(hook_upd):
        struct.pack_into("<H", dex, c_upd + 16 + (145 + k) * 2, w)
    for k in range(145 + len(hook_upd), sz):
        struct.pack_into("<H", dex, c_upd + 16 + k * 2, 0x0000)

    # 3. Patch VehicleService.registerBroadcast() (coff=0x26E4CC, regs=4, ins=1, outs=3, tries=0, sz=209) at 183..208 -> Z3D__.equals(v3) + return-void
    c_regb = 0x26E4CC
    regs, ins, outs, tries, dbg, sz = struct.unpack_from("<HHHHII", dex, c_regb)
    assert (regs, ins, outs, tries, sz) == (4, 1, 3, 0, 209)
    hook_regb = z3d_call(regs - ins) + [0x000E]
    for k, w in enumerate(hook_regb):
        struct.pack_into("<H", dex, c_regb + 16 + (183 + k) * 2, w)
    for k in range(183 + len(hook_regb), sz):
        struct.pack_into("<H", dex, c_regb + 16 + k * 2, 0x0000)

    # 4. Patch WindowDoor.hide() (coff=0x2AF21C, regs=5, ins=1, outs=4, tries=0, sz=32) at 18..31 -> Z3D__.equals(v4) + return-void
    c_hide = 0x2AF21C
    regs, ins, outs, tries, dbg, sz = struct.unpack_from("<HHHHII", dex, c_hide)
    assert (regs, ins, outs, tries, sz) == (5, 1, 4, 0, 32)
    hook_hide = z3d_call(regs - ins) + [0x000E]
    assert len(hook_hide) == 14
    for k, w in enumerate(hook_hide):
        struct.pack_into("<H", dex, c_hide + 16 + (18 + k) * 2, w)

    return fix_dex_checksums(dex)


def compile_door_layout_xml() -> bytes:
    id_map = [
        ("dummy_00", 0x7F0808B6),
        ("dummy_01", 0x7F08027F),
        ("dummy_02", 0x7F0807B3),
        ("dummy_03", 0x7F080282),
        ("dummy_04", 0x7F080288),
        ("dummy_05", 0x7F080354),
        ("dummy_06", 0x7F080353),
        ("dummy_07", 0x7F080356),
        ("dummy_08", 0x7F080355),
        ("dummy_09", 0x7F08045B),
        ("dummy_10", 0x7F080426),
        ("dummy_11", 0x7F08045E),
        ("dummy_12", 0x7F080429),
        ("dummy_13", 0x7F080357),
    ]
    hidden_views = "\n        ".join(
        f'<{"TextView" if i == 0 else ("TextSwitcher" if i == 2 else "ImageView")} '
        f'android:id="@id/{name}" android:layout_width="wrap_content" android:layout_height="wrap_content" />'
        for i, (name, _) in enumerate(id_map)
    )
    ids_xml = '<?xml version="1.0" encoding="utf-8"?>\n<resources>\n' + "\n".join(
        f'    <item type="id" name="{name}" />' for name, _ in id_map
    ) + "\n</resources>\n"

    xml_src = f'''<?xml version="1.0" encoding="utf-8"?>
<FrameLayout xmlns:android="http://schemas.android.com/apk/res/android"
    android:layout_width="1dp"
    android:layout_height="1dp"
    android:visibility="gone"
    android:background="@android:color/transparent">
    {hidden_views}
</FrameLayout>
'''
    manifest = '''<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="com.qf.vehicle.doorlayout.tmp">
    <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="29" />
    <application android:hasCode="false" />
</manifest>
'''
    with tempfile.TemporaryDirectory() as td:
        layout_dir = os.path.join(td, "res", "layout")
        val_dir = os.path.join(td, "res", "values")
        os.makedirs(layout_dir, exist_ok=True)
        os.makedirs(val_dir, exist_ok=True)
        with open(os.path.join(layout_dir, "door_window_layer.xml"), "w", encoding="utf-8") as f:
            f.write(xml_src)
        with open(os.path.join(val_dir, "ids.xml"), "w", encoding="utf-8") as f:
            f.write(ids_xml)
        with open(os.path.join(td, "AndroidManifest.xml"), "w", encoding="utf-8") as f:
            f.write(manifest)
        compiled = os.path.join(td, "c.zip")
        out_apk = os.path.join(td, "out.apk")
        r_txt = os.path.join(td, "R.txt")
        subprocess.run([AAPT2, "compile", "--dir", os.path.join(td, "res"), "-o", compiled], check=True)
        subprocess.run(
            [AAPT2, "link", "-I", ANDROID_JAR, "--manifest", os.path.join(td, "AndroidManifest.xml"), "--output-text-symbols", r_txt, "-o", out_apk, compiled],
            check=True,
        )
        sym_to_tmp = {}
        with open(r_txt, "r", encoding="utf-8") as f:
            for line in f:
                parts = line.strip().split()
                if len(parts) == 4 and parts[1] == "id":
                    sym_to_tmp[parts[2]] = int(parts[3], 16)
        with zipfile.ZipFile(out_apk, "r") as z:
            axml = z.read("res/layout/door_window_layer.xml")
        for name, target_id in id_map:
            raw_tmp = struct.pack("<I", sym_to_tmp[name])
            idx = axml.find(raw_tmp)
            prefix = axml[idx - 4 : idx]
            axml = axml.replace(prefix + raw_tmp, prefix + struct.pack("<I", target_id))
        return axml


def main():
    with tempfile.TemporaryDirectory() as td:
        c3 = build_classes3_dex()
        c3_path = os.path.join(td, "classes3.dex")
        open(c3_path, "wb").write(c3)
        subprocess.run([DEXDUMP, "-c", c3_path], check=True, stdout=subprocess.DEVNULL)
        print(f"classes3.dex verified by dexdump ({len(c3)} bytes)")

        with zipfile.ZipFile(CANBUS_IN, "r") as zin:
            c2 = patch_classes2_dex(zin.read("classes2.dex"))
        c2_path = os.path.join(td, "classes2.dex")
        open(c2_path, "wb").write(c2)
        subprocess.run([DEXDUMP, "-c", c2_path], check=True, stdout=subprocess.DEVNULL)
        print(f"classes2.dex patched & verified by dexdump ({len(c2)} bytes)")

        door_xml = compile_door_layout_xml()
        unaligned = os.path.join(td, "unaligned.apk")
        aligned = os.path.join(td, "aligned.apk")
        with zipfile.ZipFile(CANBUS_IN, "r") as zin, zipfile.ZipFile(unaligned, "w") as zout:
            for info in zin.infolist():
                if info.filename.startswith("META-INF/"):
                    continue
                if info.filename == "classes2.dex":
                    zout.writestr("classes2.dex", c2, compress_type=zipfile.ZIP_DEFLATED)
                elif info.filename == "res/layout/door_window_layer.xml":
                    zout.writestr("res/layout/door_window_layer.xml", door_xml, compress_type=zipfile.ZIP_DEFLATED)
                else:
                    zout.writestr(info, zin.read(info.filename))
            zout.writestr("classes3.dex", c3, compress_type=zipfile.ZIP_DEFLATED)
            for fn in ("index.html", "modal.js"):
                zout.write(os.path.join(ASTRA_DIR, fn), f"assets/astra3d/{fn}", compress_type=zipfile.ZIP_DEFLATED)

        subprocess.run([ZIPALIGN, "-f", "4", unaligned, aligned], check=True)
        sign_apk_v1(aligned, OUT_APK)
        print(f"BUILT {OUT_APK} ({os.path.getsize(OUT_APK)} bytes)")


if __name__ == "__main__":
    main()
