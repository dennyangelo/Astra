import os
import subprocess
import tempfile
import zipfile

from build_canbus_3d_doors import (
    AAPT2,
    ANDROID_JAR,
    ASTRA_DIR,
    DEXDUMP,
    OUT_DIR,
    ZIPALIGN,
    DexBuilder,
)
from build_qf_framework_rood import sign_apk_v1

OUT_OVERLAY_APK = os.path.join(OUT_DIR, "Astra3DModal.apk")


def emit_inv(w, m_idx, op, mkey, *regs):
    cnt = len(regs)
    c, d, e, f, g = (list(regs) + [0, 0, 0, 0, 0])[:5]
    w.extend([op | (cnt << 12) | (g << 8), m_idx[mkey], c | (d << 4) | (e << 8) | (f << 12)])


def build_overlay_dex() -> bytes:
    db = DexBuilder()
    RCV = "Lcom/qf/astra3d/DoorReceiver;"
    BRCV = "Landroid/content/BroadcastReceiver;"
    OBJ = "Ljava/lang/Object;"
    STR = "Ljava/lang/String;"
    CTX = "Landroid/content/Context;"
    INT = "Landroid/content/Intent;"
    WM = "Landroid/view/WindowManager;"
    WMLP = "Landroid/view/WindowManager$LayoutParams;"
    VLP = "Landroid/view/ViewGroup$LayoutParams;"
    VIEW = "Landroid/view/View;"
    WV = "Landroid/webkit/WebView;"
    WS = "Landroid/webkit/WebSettings;"
    VCB = "Landroid/webkit/ValueCallback;"
    SB = "Ljava/lang/StringBuilder;"
    LOG = "Landroid/util/Log;"
    TH = "Ljava/lang/Throwable;"

    for t in (RCV, BRCV, OBJ, STR, CTX, INT, WM, WMLP, VLP, VIEW, WV, WS, VCB, SB, LOG, TH):
        db.add_type(t)

    for s in (
        "astra3d",
        "window",
        "lf",
        "rf",
        "lr",
        "rr",
        "hood",
        "trunk",
        "file:///android_asset/astra3d/index.html#",
        "if(window.__setDoors)window.__setDoors(0,0,0,0,0,0);if(window.__setPaused)window.__setPaused(true);",
        "if(window.__setPaused)window.__setPaused(false);if(window.__playEnter)window.__playEnter();if(window.__setDoors)window.__setDoors(",
        ",",
        ");",
        "fl",
        "fr",
        "rl",
        "rc",
        "rr",
        "file:///android_asset/astra3d/seatbelt.html#",
        "if(window.__setSeatbelts)window.__setSeatbelts(0,0,0,0,0);if(window.__setPaused)window.__setPaused(true);",
        "if(window.__setPaused)window.__setPaused(false);if(window.__playEnter)window.__playEnter();if(window.__setSeatbelts)window.__setSeatbelts(",
    ):
        db.add_str(s)

    F_WV = db.add_field(RCV, WV, "wv")
    F_WM = db.add_field(RCV, WM, "wm")
    F_GRAV = db.add_field(WMLP, "I", "gravity")

    M_RCV_INIT = db.add_method(RCV, "<init>", "V")
    M_SUPER_INIT = db.add_method(BRCV, "<init>", "V")
    M_ONRCV = db.add_method(RCV, "onReceive", "V", (CTX, INT))

    M_APP_CTX = db.add_method(CTX, "getApplicationContext", CTX)
    M_INT_INT = db.add_method(INT, "getIntExtra", "I", (STR, "I"))
    M_GET_SYS = db.add_method(CTX, "getSystemService", OBJ, (STR,))
    M_WV_INIT = db.add_method(WV, "<init>", "V", (CTX,))
    M_WV_BG = db.add_method(WV, "setBackgroundColor", "V", ("I",))
    M_WV_SET = db.add_method(WV, "getSettings", WS)
    M_WV_LOAD = db.add_method(WV, "loadUrl", "V", (STR,))
    M_WV_EVAL = db.add_method(WV, "evaluateJavascript", "V", (STR, VCB))
    M_WV_VIS = db.add_method(WV, "setVisibility", "V", ("I",))
    M_WS_JS = db.add_method(WS, "setJavaScriptEnabled", "V", ("Z",))
    M_WS_FILE = db.add_method(WS, "setAllowFileAccessFromFileURLs", "V", ("Z",))
    M_WMLP_INIT = db.add_method(WMLP, "<init>", "V", ("I", "I", "I", "I", "I"))
    M_WM_ADD = db.add_method(WM, "addView", "V", (VIEW, VLP))
    M_SB_INIT = db.add_method(SB, "<init>", "V")
    M_SB_APP_S = db.add_method(SB, "append", SB, (STR,))
    M_SB_APP_I = db.add_method(SB, "append", SB, ("I",))
    M_SB_STR = db.add_method(SB, "toString", STR)
    M_LOG_STK = db.add_method(LOG, "getStackTraceString", STR, (TH,))
    M_LOG_E = db.add_method(LOG, "e", "I", (STR, STR))

    def asm_init(s_idx, t_idx, f_idx, m_idx):
        return [0x1070, m_idx[M_SUPER_INIT], 0x0000, 0x000E]

    def asm_onrcv(s_idx, t_idx, f_idx, m_idx):
        # regs=15, ins=3 (v12=this, v13=ctx, v14=intent), outs=6
        # locals: v0..v4 scratch, v5=lf, v6=rf, v7=lr, v8=rr, v9=hood, v10=trunk, v11=any
        w = []

        def cstr(reg, s):
            w.extend([0x001A | (reg << 8), s_idx[s]])

        def c4(reg, val):
            w.append(0x0012 | (reg << 8) | ((val & 0xF) << 12))

        def c16(reg, val):
            w.extend([0x0013 | (reg << 8), val & 0xFFFF])

        def c32(reg, val):
            w.extend([0x0014 | (reg << 8), val & 0xFFFF, (val >> 16) & 0xFFFF])

        # if (intent == null) return
        eqz_ret_a = len(w)
        w.extend([0x0038 | (14 << 8), 0])

        # Read 6 extras into v5..v10
        keys = ("lf", "rf", "lr", "rr", "hood", "trunk")
        c4(11, 0)
        for idx, k in enumerate(keys):
            reg = 5 + idx
            cstr(0, k)
            c4(1, 0)
            emit_inv(w, m_idx, 0x6E, M_INT_INT, 14, 0, 1)
            w.append(0x000A | (reg << 8))
            w.extend([0x0096 | (11 << 8), (11 & 0xFF) | (reg << 8)])  # or-int v11, v11, reg

        # Get static wv -> v0
        w.extend([0x0062 | (0 << 8), f_idx[F_WV]])

        # If v11 == 0: hide if wv != null
        nez_show = len(w)
        w.extend([0x0039 | (11 << 8), 0])
        eqz_ret_b = len(w)
        w.extend([0x0038 | (0 << 8), 0])
        c4(1, 8)  # View.GONE
        emit_inv(w, m_idx, 0x6E, M_WV_VIS, 0, 1)
        cstr(1, "if(window.__setDoors)window.__setDoors(0,0,0,0,0,0);if(window.__setPaused)window.__setPaused(true);")
        c4(2, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_EVAL, 0, 1, 2)
        goto_ret_a = len(w)
        w.extend([0x0029, 0])

        # Show branch
        show_off = len(w)
        w[nez_show + 1] = show_off - nez_show

        nez_already = len(w)
        w.extend([0x0039 | (0 << 8), 0])

        # v13 = ctx.getApplicationContext()
        emit_inv(w, m_idx, 0x6E, M_APP_CTX, 13)
        w.append(0x0D0C)  # move-result-object v13

        cstr(1, "window")
        emit_inv(w, m_idx, 0x6E, M_GET_SYS, 13, 1)
        w.append(0x010C)
        w.extend([0x001F | (1 << 8), t_idx[WM]])
        w.extend([0x0069 | (1 << 8), f_idx[F_WM]])

        w.extend([0x0022 | (0 << 8), t_idx[WV]])
        emit_inv(w, m_idx, 0x70, M_WV_INIT, 0, 13)
        w.extend([0x0069 | (0 << 8), f_idx[F_WV]])

        c4(2, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_BG, 0, 2)
        emit_inv(w, m_idx, 0x6E, M_WV_SET, 0)
        w.append(0x020C)
        c4(3, 1)
        emit_inv(w, m_idx, 0x6E, M_WS_JS, 2, 3)
        emit_inv(w, m_idx, 0x6E, M_WS_FILE, 2, 3)

        # Build URL string
        w.extend([0x0022 | (2 << 8), t_idx[SB]])
        emit_inv(w, m_idx, 0x70, M_SB_INIT, 2)
        cstr(3, "file:///android_asset/astra3d/index.html#")
        emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 2, 3)
        for reg in range(5, 11):
            emit_inv(w, m_idx, 0x6E, M_SB_APP_I, 2, reg)
        emit_inv(w, m_idx, 0x6E, M_SB_STR, 2)
        w.append(0x020C)
        emit_inv(w, m_idx, 0x6E, M_WV_LOAD, 0, 2)

        # LayoutParams(430, 470, 2038, 0x01000028, -3)
        w.extend([0x0022 | (2 << 8), t_idx[WMLP]])
        c4(3, -1)
        c4(4, -1)
        c16(5, 2038)
        c32(6, 0x01000028)
        c4(7, -3)
        w.extend([0x0676, m_idx[M_WMLP_INIT], 2])
        c16(3, 17)  # Gravity.CENTER
        w.extend([0x0059 | (3 << 8) | (2 << 12), f_idx[F_GRAV]])
        emit_inv(w, m_idx, 0x72, M_WM_ADD, 1, 0, 2)
        goto_ret_b = len(w)
        w.extend([0x0029, 0])

        # Already created: setVisibility(0) + evaluateJavascript
        already_off = len(w)
        w[nez_already + 1] = already_off - nez_already
        c4(1, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_VIS, 0, 1)
        w.extend([0x0022 | (1 << 8), t_idx[SB]])
        emit_inv(w, m_idx, 0x70, M_SB_INIT, 1)
        cstr(2, "if(window.__setPaused)window.__setPaused(false);if(window.__playEnter)window.__playEnter();if(window.__setDoors)window.__setDoors(")
        emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 1, 2)
        cstr(2, ",")
        for idx, reg in enumerate(range(5, 11)):
            emit_inv(w, m_idx, 0x6E, M_SB_APP_I, 1, reg)
            if idx < 5:
                emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 1, 2)
        cstr(2, ");")
        emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 1, 2)
        emit_inv(w, m_idx, 0x6E, M_SB_STR, 1)
        w.append(0x010C)
        c4(2, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_EVAL, 0, 1, 2)

        ret_off = len(w)
        w[eqz_ret_a + 1] = ret_off - eqz_ret_a
        w[eqz_ret_b + 1] = ret_off - eqz_ret_b
        w[goto_ret_a + 1] = ret_off - goto_ret_a
        w[goto_ret_b + 1] = ret_off - goto_ret_b
        w.append(0x000E)  # return-void

        catch_off = len(w)
        w.append(0x000D)
        emit_inv(w, m_idx, 0x71, M_LOG_STK, 0)
        w.append(0x000C)
        cstr(1, "astra3d")
        emit_inv(w, m_idx, 0x71, M_LOG_E, 1, 0)
        w.append(0x000E)
        return w, (0, ret_off), catch_off

    SBRCV = "Lcom/qf/astra3d/SeatbeltReceiver;"
    db.add_type(SBRCV)
    F_BWV = db.add_field(SBRCV, WV, "wv")
    F_BWM = db.add_field(SBRCV, WM, "wm")
    M_SBRCV_INIT = db.add_method(SBRCV, "<init>", "V")
    M_SB_ONRCV = db.add_method(SBRCV, "onReceive", "V", (CTX, INT))

    dry = asm_onrcv({s: 0 for s in db.strings}, {t: 0 for t in db.types}, {f: 0 for f in db.fields}, {m: 0 for m in db.methods})

    def asm_sb_onrcv(s_idx, t_idx, f_idx, m_idx):
        w = []

        def cstr(reg, s):
            w.extend([0x001A | (reg << 8), s_idx[s]])

        def c4(reg, val):
            w.append(0x0012 | (reg << 8) | ((val & 0xF) << 12))

        def c16(reg, val):
            w.extend([0x0013 | (reg << 8), val & 0xFFFF])

        def c32(reg, val):
            w.extend([0x0014 | (reg << 8), val & 0xFFFF, (val >> 16) & 0xFFFF])

        eqz_ret_a = len(w)
        w.extend([0x0038 | (14 << 8), 0])

        keys = ("fl", "fr", "rl", "rc", "rr")
        c4(11, 0)
        for idx, k in enumerate(keys):
            reg = 5 + idx
            cstr(0, k)
            c4(1, 0)
            emit_inv(w, m_idx, 0x6E, M_INT_INT, 14, 0, 1)
            w.append(0x000A | (reg << 8))
            w.extend([0x0096 | (11 << 8), (11 & 0xFF) | (reg << 8)])

        w.extend([0x0062 | (0 << 8), f_idx[F_BWV]])
        nez_show = len(w)
        w.extend([0x0039 | (11 << 8), 0])
        eqz_ret_b = len(w)
        w.extend([0x0038 | (0 << 8), 0])
        c4(1, 8)
        emit_inv(w, m_idx, 0x6E, M_WV_VIS, 0, 1)
        cstr(1, "if(window.__setSeatbelts)window.__setSeatbelts(0,0,0,0,0);if(window.__setPaused)window.__setPaused(true);")
        c4(2, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_EVAL, 0, 1, 2)
        goto_ret_a = len(w)
        w.extend([0x0029, 0])

        show_off = len(w)
        w[nez_show + 1] = show_off - nez_show
        nez_already = len(w)
        w.extend([0x0039 | (0 << 8), 0])

        emit_inv(w, m_idx, 0x6E, M_APP_CTX, 13)
        w.append(0x0D0C)
        cstr(1, "window")
        emit_inv(w, m_idx, 0x6E, M_GET_SYS, 13, 1)
        w.append(0x010C)
        w.extend([0x001F | (1 << 8), t_idx[WM]])
        w.extend([0x0069 | (1 << 8), f_idx[F_BWM]])

        w.extend([0x0022 | (0 << 8), t_idx[WV]])
        emit_inv(w, m_idx, 0x70, M_WV_INIT, 0, 13)
        w.extend([0x0069 | (0 << 8), f_idx[F_BWV]])

        c4(2, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_BG, 0, 2)
        emit_inv(w, m_idx, 0x6E, M_WV_SET, 0)
        w.append(0x020C)
        c4(3, 1)
        emit_inv(w, m_idx, 0x6E, M_WS_JS, 2, 3)
        emit_inv(w, m_idx, 0x6E, M_WS_FILE, 2, 3)

        w.extend([0x0022 | (2 << 8), t_idx[SB]])
        emit_inv(w, m_idx, 0x70, M_SB_INIT, 2)
        cstr(3, "file:///android_asset/astra3d/seatbelt.html#")
        emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 2, 3)
        for reg in range(5, 10):
            emit_inv(w, m_idx, 0x6E, M_SB_APP_I, 2, reg)
        emit_inv(w, m_idx, 0x6E, M_SB_STR, 2)
        w.append(0x020C)
        emit_inv(w, m_idx, 0x6E, M_WV_LOAD, 0, 2)

        w.extend([0x0022 | (2 << 8), t_idx[WMLP]])
        c4(3, -1)
        c4(4, -1)
        c16(5, 2038)
        c32(6, 0x01000028)
        c4(7, -3)
        w.extend([0x0676, m_idx[M_WMLP_INIT], 2])
        c16(3, 17)
        w.extend([0x0059 | (3 << 8) | (2 << 12), f_idx[F_GRAV]])
        emit_inv(w, m_idx, 0x72, M_WM_ADD, 1, 0, 2)
        goto_ret_b = len(w)
        w.extend([0x0029, 0])

        already_off = len(w)
        w[nez_already + 1] = already_off - nez_already
        c4(1, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_VIS, 0, 1)
        w.extend([0x0022 | (1 << 8), t_idx[SB]])
        emit_inv(w, m_idx, 0x70, M_SB_INIT, 1)
        cstr(2, "if(window.__setPaused)window.__setPaused(false);if(window.__playEnter)window.__playEnter();if(window.__setSeatbelts)window.__setSeatbelts(")
        emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 1, 2)
        cstr(2, ",")
        for idx, reg in enumerate(range(5, 10)):
            emit_inv(w, m_idx, 0x6E, M_SB_APP_I, 1, reg)
            if idx < 4:
                emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 1, 2)
        cstr(2, ");")
        emit_inv(w, m_idx, 0x6E, M_SB_APP_S, 1, 2)
        emit_inv(w, m_idx, 0x6E, M_SB_STR, 1)
        w.append(0x010C)
        c4(2, 0)
        emit_inv(w, m_idx, 0x6E, M_WV_EVAL, 0, 1, 2)

        ret_off = len(w)
        w[eqz_ret_a + 1] = ret_off - eqz_ret_a
        w[eqz_ret_b + 1] = ret_off - eqz_ret_b
        w[goto_ret_a + 1] = ret_off - goto_ret_a
        w[goto_ret_b + 1] = ret_off - goto_ret_b
        w.append(0x000E)

        catch_off = len(w)
        w.append(0x000D)
        emit_inv(w, m_idx, 0x71, M_LOG_STK, 0)
        w.append(0x000C)
        cstr(1, "astra3d")
        emit_inv(w, m_idx, 0x71, M_LOG_E, 1, 0)
        w.append(0x000E)
        return w, (0, ret_off), catch_off

    dry_sb = asm_sb_onrcv({s: 0 for s in db.strings}, {t: 0 for t in db.types}, {f: 0 for f in db.fields}, {m: 0 for m in db.methods})
    class_defs = [
        {
            "type": RCV,
            "super": BRCV,
            "static_fields": [
                {"key": F_WV, "access": 0x000A},
                {"key": F_WM, "access": 0x000A},
            ],
            "methods": [
                {"name": "<init>", "key": M_RCV_INIT, "direct": True, "access": 0x10001, "regs": 1, "ins": 1, "outs": 1, "assemble": asm_init},
                {"name": "onReceive", "key": M_ONRCV, "direct": False, "access": 0x0001, "regs": 15, "ins": 3, "outs": 6, "tries": dry[1], "catch_all": dry[2], "assemble": lambda s, t, f, m: asm_onrcv(s, t, f, m)[0]},
            ],
        },
        {
            "type": SBRCV,
            "super": BRCV,
            "static_fields": [
                {"key": F_BWV, "access": 0x000A},
                {"key": F_BWM, "access": 0x000A},
            ],
            "methods": [
                {"name": "<init>", "key": M_SBRCV_INIT, "direct": True, "access": 0x10001, "regs": 1, "ins": 1, "outs": 1, "assemble": asm_init},
                {"name": "onReceive", "key": M_SB_ONRCV, "direct": False, "access": 0x0001, "regs": 15, "ins": 3, "outs": 6, "tries": dry_sb[1], "catch_all": dry_sb[2], "assemble": lambda s, t, f, m: asm_sb_onrcv(s, t, f, m)[0]},
            ],
        },
    ]
    return db.build(class_defs)


def main():
    dex = build_overlay_dex()
    with tempfile.TemporaryDirectory() as td:
        dex_p = os.path.join(td, "classes.dex")
        with open(dex_p, "wb") as f:
            f.write(dex)
        subprocess.run([DEXDUMP, "-c", dex_p], check=True)
        print(f"overlay classes.dex verified ({len(dex)} bytes)")

        manifest = os.path.join(td, "AndroidManifest.xml")
        with open(manifest, "w", encoding="utf-8") as f:
            f.write(
                '<?xml version="1.0" encoding="utf-8"?>\n'
                '<manifest xmlns:android="http://schemas.android.com/apk/res/android"\n'
                '    package="com.qf.astra3d"\n'
                '    android:versionCode="1"\n'
                '    android:versionName="1.0">\n'
                '    <uses-sdk android:minSdkVersion="29" android:targetSdkVersion="29" />\n'
                '    <uses-permission android:name="android.permission.SYSTEM_ALERT_WINDOW" />\n'
                '    <application android:label="Astra3DModal" android:hardwareAccelerated="true">\n'
                '        <receiver android:name=".DoorReceiver" android:exported="true">\n'
                '            <intent-filter>\n'
                '                <action android:name="com.qf.astra3d.UPDATE_DOORS" />\n'
                '            </intent-filter>\n'
                '        </receiver>\n'
                '        <receiver android:name=".SeatbeltReceiver" android:exported="true">\n'
                '            <intent-filter>\n'
                '                <action android:name="com.qf.astra3d.UPDATE_SEATBELTS" />\n'
                '            </intent-filter>\n'
                '        </receiver>\n'
                '    </application>\n'
                '</manifest>\n'
            )

        assets_dir = os.path.join(td, "assets")
        os.makedirs(os.path.join(assets_dir, "astra3d"), exist_ok=True)
        doors_dir = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849\Nodig_Voor_Deuren_Modal\extracted\astra-3d-modals-main"
        gordels_dir = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849\Nodig_Voor_Deuren_Modal\extracted\gordels\3dmodel_opelastra-main"
        asset_sources = {
            "index.html": os.path.join(doors_dir, "modal.html"),
            "modal.js": os.path.join(doors_dir, "modal.js"),
            "seatbelt.html": os.path.join(gordels_dir, "seatbelt.html"),
            "seatbelt.js": os.path.join(gordels_dir, "seatbelt.js"),
        }
        for fn, src_path in asset_sources.items():
            with open(src_path, "rb") as src, open(os.path.join(assets_dir, "astra3d", fn), "wb") as dst:
                dst.write(src.read())

        unaligned = os.path.join(td, "unaligned.apk")
        aligned = os.path.join(td, "aligned.apk")
        subprocess.run([
            AAPT2, "link", "-I", ANDROID_JAR,
            "--manifest", manifest,
            "-A", assets_dir,
            "-o", unaligned,
        ], check=True)

        with zipfile.ZipFile(unaligned, "r") as zin, zipfile.ZipFile(aligned, "w") as zout:
            for item in zin.infolist():
                zout.writestr(item, zin.read(item.filename))
            zi = zipfile.ZipInfo("classes.dex")
            zi.compress_type = zipfile.ZIP_DEFLATED
            zout.writestr(zi, dex)

        aligned2 = os.path.join(td, "aligned2.apk")
        subprocess.run([ZIPALIGN, "-f", "4", aligned, aligned2], check=True)
        sign_apk_v1(aligned2, OUT_OVERLAY_APK)
        print(f"BUILT {OUT_OVERLAY_APK} ({os.path.getsize(OUT_OVERLAY_APK)} bytes)")


if __name__ == "__main__":
    main()
