"""Build, sign and install the QF bar-label companion app.

The status-bar RRO (build_topbar_rro.py) makes the bar glyph-only and leaves the
two captions SystemUI cannot fill in - the live Wi-Fi SSID and the live bluetooth
device name - to this app.  Both are drawn in the bar's **icon row**, 6px to the
right of their own glyph, at the bar's own 12px, capped to five characters plus
an ellipsis:

    12.2V [battery]   2 [speaker]      14:12      [bt] JBL   [wifi] Leeuw…

    voltage / volume -> the vendor's own cells inside the bar (not replaceable)
    SSID / bt name   -> BarLabelsA11y, an accessibility overlay (type 2032) that
                        is stacked above the status bar
    fallback         -> BarLabelsService, a 20px strip under the bar (type 2038),
                        used only while the accessibility service is not enabled

Sources: pack voltage  -> system property sys.qf.update_battery_power (0.1V steps,
                          ACTION_BATTERY_CHANGED is dead on this unit: no battery
                          service, present=false, voltage=0)
         volume level  -> AudioManager STREAM_MUSIC index (what the vendor cell shows)
         SSID          -> WifiInfo.getSSID() (needs the foreground service + location
                          grants, Android 10 redacts it for background apps)
         device name   -> BluetoothManager.getConnectedDevices() over the media,
                          headset, HID, GATT and PAN profiles

Usage:
    python build_bar_labels.py            # build + sign -> bar_labels.apk
    python build_bar_labels.py install    # ... and install/start it on the unit
                                          #     (+ enable the accessibility service)
"""
import glob
import os
import shutil
import subprocess
import sys
import tempfile
import time
import zipfile

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
OUT_DIR = os.path.join(ROOT, "custom_bars_only")
SRC_DIR = os.path.join(OUT_DIR, "bar_labels")
SDK = r"C:\Users\denny\AppData\Local\Android\Sdk"
BUILD_TOOLS = os.path.join(SDK, "build-tools", "36.1.0")
AAPT2 = os.path.join(BUILD_TOOLS, "aapt2.exe")
D8 = os.path.join(BUILD_TOOLS, "d8.bat")
ANDROID_JAR = os.path.join(SDK, "platforms", "android-29", "android.jar")
ADB = os.path.join(SDK, "platform-tools", "adb.exe")
JDK_GLOB = os.path.join(OUT_DIR, "_tools", "jdk*")

PKG = "com.qf.barlabels"
MIN_SDK = "29"
TARGET_SDK = "29"
OUT_APK = os.path.join(OUT_DIR, "bar_labels.apk")
IP = "192.168.2.25:5555"


def find_jdk():
    """javac/d8 need a JDK; use JAVA_HOME, else the portable copy in _tools."""
    env = os.environ.get("JAVA_HOME")
    if env and os.path.exists(os.path.join(env, "bin", "javac.exe")):
        return env
    for cand in sorted(glob.glob(JDK_GLOB), reverse=True):
        if os.path.exists(os.path.join(cand, "bin", "javac.exe")):
            return cand
    found = shutil.which("javac")
    if found:
        return os.path.dirname(os.path.dirname(found))
    raise SystemExit("no JDK found: set JAVA_HOME or extract a JDK into _tools/")


def run(cmd, cwd=None, env=None):
    print("  $", " ".join(cmd) if isinstance(cmd, list) else cmd)
    res = subprocess.run(cmd, cwd=cwd, env=env, shell=isinstance(cmd, str))
    if res.returncode != 0:
        raise SystemExit("command failed ({}): {}".format(res.returncode, cmd))


def main():
    jdk = find_jdk()
    java_env = dict(os.environ)
    java_env["JAVA_HOME"] = jdk
    java_env["PATH"] = os.path.join(jdk, "bin") + os.pathsep + java_env.get("PATH", "")
    print("JDK:", jdk)

    res_dir = os.path.join(SRC_DIR, "res")
    man = os.path.join(SRC_DIR, "AndroidManifest.xml")
    sources = glob.glob(os.path.join(SRC_DIR, "src", "**", "*.java"), recursive=True)
    print("sources:", len(sources))

    with tempfile.TemporaryDirectory() as td:
        res_zip = os.path.join(td, "res.zip")
        unsigned = os.path.join(td, "unsigned.apk")
        classes = os.path.join(td, "classes")
        dex_dir = os.path.join(td, "dex")
        os.makedirs(classes)
        os.makedirs(dex_dir)

        print("1. aapt2 compile")
        run([AAPT2, "compile", "--dir", res_dir, "-o", res_zip])

        print("2. aapt2 link")
        run([
            AAPT2, "link",
            "-o", unsigned,
            "-I", ANDROID_JAR,
            "--manifest", man,
            "--min-sdk-version", MIN_SDK,
            "--target-sdk-version", TARGET_SDK,
            "--auto-add-overlay",
            res_zip,
        ])

        print("3. javac")
        run([
            os.path.join(jdk, "bin", "javac.exe"),
            "-source", "8", "-target", "8",
            "-bootclasspath", ANDROID_JAR,
            "-encoding", "UTF-8",
            "-nowarn", "-Xlint:none",
            "-d", classes,
        ] + sources, env=java_env)

        print("4. d8")
        class_files = glob.glob(os.path.join(classes, "**", "*.class"), recursive=True)
        run([D8, "--release", "--min-api", MIN_SDK, "--lib", ANDROID_JAR,
             "--output", dex_dir] + class_files, env=java_env)
        dex = os.path.join(dex_dir, "classes.dex")
        assert os.path.exists(dex), "d8 produced no classes.dex"

        print("5. package classes.dex")
        with zipfile.ZipFile(unsigned, "r") as zin:
            entries = [(i, zin.read(i.filename)) for i in zin.infolist()]
        staged = os.path.join(td, "staged.apk")
        with zipfile.ZipFile(staged, "w") as zout:
            for info, data in entries:
                zi = zipfile.ZipInfo(info.filename)
                zi.compress_type = info.compress_type
                zi.date_time = info.date_time
                zout.writestr(zi, data)
            with open(dex, "rb") as f:
                zi = zipfile.ZipInfo("classes.dex")
                zi.compress_type = zipfile.ZIP_DEFLATED
                zout.writestr(zi, f.read())

        print("6. sign + zipalign")
        sign_apk_v1(staged, OUT_APK)

    size = os.path.getsize(OUT_APK)
    print("BUILT {} ({:,} bytes)".format(os.path.basename(OUT_APK), size))

    if "install" in sys.argv[1:]:
        install()


def enable_a11y():
    """Enable the app's accessibility service, keeping the unit's own services.

    Only an enabled accessibility service may add a TYPE_ACCESSIBILITY_OVERLAY
    window, and those are the only windows stacked *above* the status bar - the
    window BarLabelsA11y needs to draw the captions in the icon row.

    The service's own config (``notificationTimeout``, flags) is read from the
    APK when the system *binds* the service, so when the component is already in
    the list it is removed and put back: an install that did not prune it would
    otherwise keep the old event throttle, which is what the shade guard needs to
    be short.
    """
    comp = PKG + "/" + PKG + ".BarLabelsA11y"
    out = subprocess.run(
        [ADB, "shell", "settings", "get", "secure", "enabled_accessibility_services"],
        capture_output=True, text=True).stdout.strip()
    if out in ("", "null"):
        out = ""
    parts = [p for p in out.split(":")
             if p and p != "null" and not p.startswith(PKG + "/")]
    if comp not in parts:
        parts.append(comp)
    value = ":".join(parts)
    print("   enabled_accessibility_services:", value)
    if comp in out.split(":"):
        # already enabled: force a rebind so the new config is picked up
        without = ":".join(p for p in out.split(":")
                           if p and p != "null" and not p.startswith(PKG + "/"))
        subprocess.run([ADB, "shell", "settings", "put", "secure",
                        "enabled_accessibility_services", without],
                       capture_output=True)
        time.sleep(1)
    subprocess.run([ADB, "shell", "settings", "put", "secure",
                    "enabled_accessibility_services", value], capture_output=True)
    subprocess.run([ADB, "shell", "settings", "put", "secure",
                    "accessibility_enabled", "1"], capture_output=True)


def install():
    print("7. install on", IP)
    run([ADB, "connect", IP])
    run([ADB, "install", "-r", "-g", OUT_APK])
    # SYSTEM_ALERT_WINDOW is appop based, so pm grant does not work for it.
    run([ADB, "shell", "appops", "set", PKG, "SYSTEM_ALERT_WINDOW", "allow"])
    run([ADB, "shell", "pm", "grant", PKG, "android.permission.ACCESS_FINE_LOCATION"])
    enable_a11y()
    # The service cannot be started straight from the shell on this build, so go
    # through the invisible launcher activity (see MainActivity).
    run([ADB, "shell", "am", "start", "-n", PKG + "/.MainActivity"])
    time.sleep(3)
    run([ADB, "shell", "pidof", PKG])
    run([ADB, "shell", "dumpsys", "window", "windows"])
    run([ADB, "shell", "logcat", "-d", "-s", "BarLabels:*", "-t", "30"])


if __name__ == "__main__":
    main()
