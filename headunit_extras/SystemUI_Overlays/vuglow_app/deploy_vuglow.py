"""Deploy the VuGlow overlay app to the head unit (192.168.2.25:5555).

Steps that matter for this app:
  * RECORD_AUDIO must be both *granted* and *appop-allowed*, otherwise the
    Visualizer on the output mix silently returns nothing.
  * The accessibility service is appended to the existing list (three other
    services are already enabled on this unit - never overwrite them).
  * Path A (TYPE_APPLICATION_OVERLAY) is probed first: if its window lands
    below the navbar we fall back to path B (TYPE_ACCESSIBILITY_OVERLAY).

usage: python deploy_vuglow.py install|restart|probe|live|a11y|tone|notone|demo|nodemo|debug|nodebug|off|status

  demo/nodemo   silent 122 BPM level generator (bench tuning, no audio needed)
  tone/notone   audible 122 BPM test beat (needs speakers for the mic path)
  debug/nodebug per-frame level lines in logcat (vuglow_debug)
"""
import os
import subprocess
import sys
import time

HERE = os.path.dirname(os.path.abspath(__file__))
APK = os.path.join(os.path.dirname(HERE), "overlay_vuglow.apk")
PKG = "com.qf.overlay.vuglow"
A11Y = f"{PKG}/.GlowA11yService"
DEVICE = "192.168.2.25:5555"
REMOTE = "/data/local/tmp/overlay_vuglow.apk"

ADB_CANDIDATES = [
    os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk\platform-tools\adb.exe"),
    r"C:\Users\denny\Desktop\platform-tools\adb.exe",
    os.path.expandvars(r"%USERPROFILE%\Documents\platform-tools\adb.exe"),
]


def find_adb() -> str:
    for p in ADB_CANDIDATES:
        if os.path.isfile(p):
            return p
    raise SystemExit("adb.exe not found - edit ADB_CANDIDATES")


ADB = find_adb()


def adb(*args, check=True) -> str:
    res = subprocess.run([ADB, "-s", DEVICE] + list(args),
                         capture_output=True, text=True)
    out = (res.stdout or "") + (res.stderr or "")
    if check and res.returncode != 0:
        raise SystemExit(f"adb {args[0]} failed:\n{out}")
    return out.strip()


def shell(cmd: str, check=True) -> str:
    return adb("shell", cmd, check=check)


def install() -> None:
    if not os.path.isfile(APK):
        raise SystemExit("overlay_vuglow.apk missing - run build_vuglow.py first")
    adb("push", APK, REMOTE)
    print(shell(f"pm install -r -d {REMOTE}"))
    print(shell(f"pm grant {PKG} android.permission.RECORD_AUDIO", check=False))
    print(shell(f"appops set {PKG} RECORD_AUDIO allow", check=False))
    print(shell(f"appops set {PKG} SYSTEM_ALERT_WINDOW allow", check=False))
    # verify: a silently failed grant leaves the meter dead (mic runs, -40 dBFS
    # forever) and looks like a rendering bug. Retry once with the package warm.
    if "granted=true" not in shell(
            f"dumpsys package {PKG} | grep 'android.permission.RECORD_AUDIO:'", check=False):
        print("RECORD_AUDIO not granted - retrying")
        shell(f"pm grant {PKG} android.permission.RECORD_AUDIO", check=False)
        print(shell(f"dumpsys package {PKG} | grep 'android.permission.RECORD_AUDIO:'",
                    check=False))
    # the ROM's PowerController (BgClean) keeps a stale autolaunch cache: adding
    # the package to the doze whitelist makes it write an exempt entry, which is
    # only honoured after a reboot
    print(shell(f"cmd deviceidle whitelist +{PKG}", check=False))


def a11y_merge(rebind: bool) -> list:
    """Add our service to the *live* list and verify nothing else was dropped.

    The ROM resets enabled_accessibility_services now and then (it once dropped
    openauto's SplitAccessibilityService together with ours), so the list is
    always merged - never overwritten - and read back to assert the result.
    """

    cur = shell("settings get secure enabled_accessibility_services").strip()
    parts = [p for p in cur.replace("null", "").split(":") if p]
    others = [p for p in parts if p != A11Y]
    if rebind and parts:
        # toggling our own entry off and back on is the only way to force the
        # system to rebind an already-installed accessibility service
        shell(f"settings put secure enabled_accessibility_services "
              f"'{':'.join(others)}'", check=False)
        time.sleep(1.5)
    want = others + [A11Y]
    shell(f"settings put secure enabled_accessibility_services '{':'.join(want)}'")
    shell("settings put secure accessibility_enabled 1")
    time.sleep(2.0)
    now = shell("settings get secure enabled_accessibility_services").strip()
    have = [p for p in now.split(":") if p]
    missing = [p for p in others if p not in have]
    if A11Y not in have or missing:
        raise SystemExit(f"a11y merge failed - missing {missing or ['(self)']}, "
                         f"list is now {now!r}")
    return have


def restart() -> None:
    """Rebind the accessibility service - needed after every re-install."""
    print("a11y services: " + ":".join(a11y_merge(rebind=True)))


def enable_a11y() -> None:
    print("a11y services: " + ":".join(a11y_merge(rebind=False)))


def disable_a11y() -> None:
    cur = shell("settings get secure enabled_accessibility_services").strip()
    parts = [p for p in cur.replace("null", "").split(":") if p and p != A11Y]
    shell(f"settings put secure enabled_accessibility_services '{':'.join(parts)}'")


def tone(enabled: bool) -> None:
    shell(f"settings put global vuglow_tone {1 if enabled else 0}")
    restart()
    print(f"tone {'on' if enabled else 'off'}")


def demo(enabled: bool) -> None:
    """Silent synthetic beat: drives the glow without any speaker output."""
    shell(f"settings put global vuglow_demo {1 if enabled else 0}")
    restart()
    print(f"demo {'on' if enabled else 'off'}")


def debug(enabled: bool) -> None:
    """Per-frame level logging in logcat (off by default)."""
    shell(f"settings put global vuglow_debug {1 if enabled else 0}")
    restart()
    print(f"debug {'on' if enabled else 'off'}")


def start_service(probe: bool) -> None:
    shell(f"am stop-service {PKG}/.GlowService", check=False)
    flag = "--ez probe true" if probe else ""
    print(shell(f"am start-service -n {PKG}/.GlowService {flag}"))


def off() -> None:
    shell(f"am stop-service {PKG}/.GlowService", check=False)
    disable_a11y()
    shell(f"am force-stop {PKG}", check=False)


def status() -> None:
    print("-- installed:", PKG in shell("pm list packages"))
    print("-- running:", shell(f"pidof {PKG}", check=False) or "(not running)")
    perms = shell(f"dumpsys package {PKG} | grep -E 'RECORD_AUDIO|SYSTEM_ALERT_WINDOW' "
                  f"| head -5", check=False)
    print("-- perms:", perms)
    print("-- windows:", shell("dumpsys window windows | grep -i vuglow", check=False)
          or "(no VuGlow window)")
    print("-- a11y:", shell("settings get secure enabled_accessibility_services"))
    print("-- log:", shell("logcat -d -s VuGlow | tail -6", check=False))



ACTIONS = {
    "install": install,
    "restart": restart,
    "probe": lambda: start_service(True),
    "live": lambda: start_service(False),
    "a11y": enable_a11y,
    "tone": lambda: tone(True),
    "notone": lambda: tone(False),
    "demo": lambda: demo(True),
    "nodemo": lambda: demo(False),
    "debug": lambda: debug(True),
    "nodebug": lambda: debug(False),
    "off": off,
    "status": status,
}

if __name__ == "__main__":
    action = sys.argv[1] if len(sys.argv) > 1 else "install"
    if action not in ACTIONS:
        raise SystemExit(__doc__)
    adb("connect", DEVICE, check=False)
    ACTIONS[action]()
