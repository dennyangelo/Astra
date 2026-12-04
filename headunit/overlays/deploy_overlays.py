"""Deploy every QF overlay APK to the head unit (192.168.2.25:5555).

Why a *fresh* install instead of `adb install -r`:
  A re-install keeps /data/resource-cache/<apk>@idmap and the cached idmap can
  become stale, which leaves the overlay "enabled but inert" (no red, grey QS
  sliders, ...).  Uninstalling first forces PackageManagerService to recompile
  the idmap against the *current* target resources.

Order matters: install -> enable -> (reboot for framework/SystemUI overlays).

Usage:  python deploy_overlays.py [--no-reboot]
"""
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
DEVICE = "192.168.2.25:5555"
REMOTE = "/data/local/tmp/ol"

# (package, apk file, needs reboot after enabling)
OVERLAYS = [
    ("com.qf.overlay.android.red", "overlay_android_rood.apk", True),
    ("com.qf.overlay.systemui.red", "overlay_systemui_rood.apk", True),
    ("com.qf.overlay.systemui.topbar", "overlay_systemui_topbar_full.apk", True),
    ("com.qf.overlay.systemui.smooth60", "overlay_systemui_smooth60.apk", True),
    ("com.qf.overlay.animations.smooth60", "overlay_animations_smooth60.apk", True),
    ("com.qf.overlay.navbar.compact", "overlay_navbar_30pct.apk", True),
    ("com.qf.overlay.canbus.red", "overlay_canbus_rood.apk", True),
    ("com.qf.overlay.carsettings.red", "overlay_carsettings_rood.apk", True),
]

ADB_CANDIDATES = [
    os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
    r"C:\Users\denny\Desktop\platform-tools\adb.exe",
    os.path.expandvars(r"%USERPROFILE%\Documents\platform-tools\adb.exe"),
    r"C:\Users\denny\Downloads\scrcpy-win64-v5.0.1\adb.exe",
]


def find_adb() -> str:
    for p in ADB_CANDIDATES:
        if os.path.isfile(p):
            return p
    raise SystemExit("adb.exe not found - add it to PATH or edit ADB_CANDIDATES")


ADB = find_adb()


def adb(*args, check=False, quiet=False):
    cmd = [ADB, *args]
    p = subprocess.run(cmd, capture_output=True, text=True, encoding="utf-8", errors="replace")
    out = (p.stdout or "") + (p.stderr or "")
    if not quiet:
        print(f"  $ adb {' '.join(args)}\n    {out.strip()}")
    if check and p.returncode != 0:
        raise SystemExit(f"adb failed: {' '.join(args)}\n{out}")
    return out


def shell(cmd, **kw):
    return adb("shell", cmd, **kw)


def main() -> int:
    reboot = "--no-reboot" not in sys.argv
    only = [a for a in sys.argv[1:] if not a.startswith("--")]
    todo = [o for o in OVERLAYS if not only or any(f in o[0] or f in o[1] for f in only)]
    if not todo:
        raise SystemExit(f"nothing matches {only}; known: {[o[0] for o in OVERLAYS]}")
    adb("connect", DEVICE, quiet=True)
    print(adb("devices"))
    shell(f"mkdir -p {REMOTE}", quiet=True)

    for pkg, apk, _ in todo:
        path = os.path.join(HERE, apk)
        if not os.path.isfile(path):
            raise SystemExit(f"missing build output: {path}")
        print(f"\n== {pkg}")
        adb("push", path, f"{REMOTE}/{apk}", quiet=True)
        shell(f"pm uninstall {pkg}", quiet=True)
        out = shell(f"pm install -r -t {REMOTE}/{apk}", quiet=True)
        if "Success" not in out:
            # one retry: push again (stale /data/local/tmp file is the usual cause)
            adb("push", path, f"{REMOTE}/{apk}", quiet=True)
            out = shell(f"pm install -r -t {REMOTE}/{apk}", quiet=True)
        print("   install:", out.strip().replace("\n", " "))
        if "Success" not in out:
            print("   !! install FAILED for", pkg)
            continue
        print("   enable :", shell(f"cmd overlay enable --user 0 {pkg}", quiet=True).strip() or "ok")

    print("\n== animation scales (0.0 made QS snap instantly)")
    for key, val in (
        ("window_animation_scale", "1.0"),
        ("transition_animation_scale", "1.0"),
        ("animator_duration_scale", "1.0"),
    ):
        shell(f"settings put global {key} {val}", quiet=True)
        print(f"   {key} = {shell(f'settings get global {key}', quiet=True).strip()}")

    print("\n== overlays")
    print(shell("cmd overlay list --user 0", quiet=True))

    print("== idmaps (/data/resource-cache)")
    idmaps = shell("ls /data/resource-cache/", quiet=True).split()
    print(f"   {len(idmaps)} idmap(s)")
    for m in idmaps:
        print("   ", m)

    if reboot:
        print("\n== reboot (framework + SystemUI overlays need it)")
        adb("reboot", quiet=True)
        wait_for_device()

    print("\n== verification hints")
    print("   cmd overlay list | grep qf     -> every 'com.qf.overlay.*' must be '[x]'")
    print("   ls /data/resource-cache/      -> one @idmap per installed overlay")
    return 0


def wait_for_device(timeout=240):
    """The unit is on adb-over-TCP: after `adb reboot` the socket is gone, so we
    have to re-connect instead of `adb wait-for-device`."""
    import time

    t0 = time.time()
    while time.time() - t0 < timeout:
        time.sleep(5)
        adb("connect", DEVICE, quiet=True)
        state = adb("get-state", quiet=True).strip()
        if state == "device":
            print(f"   device back after {int(time.time() - t0)}s")
            return True
    print("   !! device did not come back in time")
    return False


if __name__ == "__main__":
    raise SystemExit(main())
