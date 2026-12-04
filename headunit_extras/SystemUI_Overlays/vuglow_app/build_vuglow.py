"""Build overlay_vuglow.apk - the audio-reactive glow on the volume track.

The app is small enough that Gradle would only add noise, so the build is the
plain Android toolchain:

    aapt2 compile -> aapt2 link -> javac -> d8 -> zip classes.dex
    -> zipalign -> apksigner

Toolchain (nothing has to be installed system-wide):
    _jdk/zulu*/bin            portable Zulu JDK 17 - javac/keytool/java
    %SDK%/build-tools/36.1.0  aapt2.exe, zipalign.exe, lib/d8.jar,
                              lib/apksigner.jar
    %SDK%/platforms/android-29  android.jar (the head unit runs API 29)

The signing key is generated once in vuglow.keystore (pass: vuglow); a stable
key matters because an apk installed over the old one must keep its uid,
otherwise RECORD_AUDIO has to be granted again.

usage: python build_vuglow.py [--clean]
"""
import glob
import os
import shutil
import subprocess
import sys
import zipfile

HERE = os.path.dirname(os.path.abspath(__file__))
OUT_APK = os.path.join(os.path.dirname(HERE), "overlay_vuglow.apk")
BUILD = os.path.join(HERE, "build")
KEYSTORE = os.path.join(HERE, "vuglow.keystore")
KS_PASS = "vuglow"

MIN_SDK = 29
TARGET_SDK = 29

SDK_CANDIDATES = [
    os.path.expandvars(r"%LOCALAPPDATA%\Android\Sdk"),
    os.path.expandvars(r"%ANDROID_HOME%"),
    os.path.expandvars(r"%ANDROID_SDK_ROOT%"),
]
BUILD_TOOLS = "36.1.0"


def find_sdk() -> str:
    for sdk in SDK_CANDIDATES:
        if sdk and os.path.isdir(os.path.join(sdk, "platforms", f"android-{MIN_SDK}")):
            return sdk
    raise SystemExit("Android SDK with platforms/android-29 not found")


def find_jdk() -> str:
    for javac in glob.glob(os.path.join(os.path.dirname(HERE), "_jdk", "*", "bin",
                                        "javac.exe")):
        return os.path.dirname(javac)
    raise SystemExit("portable JDK missing - expected _jdk/zulu*/bin/javac.exe")


SDK = find_sdk()
JDK_BIN = find_jdk()
BT = os.path.join(SDK, "build-tools", BUILD_TOOLS)
ANDROID_JAR = os.path.join(SDK, "platforms", f"android-{MIN_SDK}", "android.jar")
JAVA = os.path.join(JDK_BIN, "java.exe")
JAVAC = os.path.join(JDK_BIN, "javac.exe")
KEYTOOL = os.path.join(JDK_BIN, "keytool.exe")
AAPT2 = os.path.join(BT, "aapt2.exe")
ZIPALIGN = os.path.join(BT, "zipalign.exe")
D8_JAR = os.path.join(BT, "lib", "d8.jar")
SIGNER_JAR = os.path.join(BT, "lib", "apksigner.jar")

ENV = dict(os.environ, JAVA_HOME=os.path.dirname(JDK_BIN),
           PATH=JDK_BIN + os.pathsep + os.environ.get("PATH", ""))


def run(cmd, **kw):
    """Run one toolchain step, echo it, fail loudly."""
    printable = " ".join(os.path.basename(cmd[0]) if i == 0 else str(c) for i, c in enumerate(cmd))
    print(f"   $ {printable[:150]}")
    res = subprocess.run(cmd, env=ENV, capture_output=True, text=True, **kw)
    if res.returncode != 0:
        sys.stderr.write(res.stdout or "")
        sys.stderr.write(res.stderr or "")
        raise SystemExit(f"FAILED: {printable[:120]}")
    return res


def build() -> None:
    if "--clean" in sys.argv and os.path.isdir(BUILD):
        shutil.rmtree(BUILD)
    os.makedirs(BUILD, exist_ok=True)

    res_zip = os.path.join(BUILD, "res.zip")
    base_apk = os.path.join(BUILD, "base.apk")
    gen_dir = os.path.join(BUILD, "gen")
    classes = os.path.join(BUILD, "classes")
    classes_jar = os.path.join(BUILD, "classes.jar")
    dex_dir = os.path.join(BUILD, "dex")
    unsigned = os.path.join(BUILD, "vuglow-unsigned.apk")
    aligned = os.path.join(BUILD, "vuglow-aligned.apk")

    print("== resources")
    run([AAPT2, "compile", "--dir", os.path.join(HERE, "res"), "-o", res_zip])
    run([AAPT2, "link", "-o", base_apk, "-I", ANDROID_JAR,
         "--manifest", os.path.join(HERE, "AndroidManifest.xml"),
         "-R", res_zip, "--java", gen_dir, "--auto-add-overlay",
         "--min-sdk-version", str(MIN_SDK), "--target-sdk-version", str(TARGET_SDK)])

    print("== javac")
    sources = glob.glob(os.path.join(HERE, "src", "**", "*.java"), recursive=True)
    sources += glob.glob(os.path.join(gen_dir, "**", "*.java"), recursive=True)
    os.makedirs(classes, exist_ok=True)
    run([JAVAC, "-nowarn", "-encoding", "UTF-8", "-source", "8", "-target", "8",
         "-bootclasspath", ANDROID_JAR, "-classpath", ANDROID_JAR,
         "-d", classes] + sources)

    print("== d8")
    with zipfile.ZipFile(classes_jar, "w", zipfile.ZIP_DEFLATED) as jar:
        for root, _dirs, files in os.walk(classes):
            for name in files:
                if name.endswith(".class"):
                    full = os.path.join(root, name)
                    jar.write(full, os.path.relpath(full, classes))
    os.makedirs(dex_dir, exist_ok=True)
    run([JAVA, "-cp", D8_JAR, "com.android.tools.r8.D8", "--release",
         "--min-api", str(MIN_SDK), "--lib", ANDROID_JAR,
         "--output", dex_dir, classes_jar])

    print("== package")
    dex = os.path.join(dex_dir, "classes.dex")
    if not os.path.isfile(dex):
        raise SystemExit("d8 produced no classes.dex")
    with zipfile.ZipFile(base_apk) as src, \
            zipfile.ZipFile(unsigned, "w", zipfile.ZIP_DEFLATED) as dst:
        for item in src.infolist():
            dst.writestr(item, src.read(item.filename))
        dst.write(dex, "classes.dex")
    run([ZIPALIGN, "-f", "-p", "4", unsigned, aligned])

    if not os.path.isfile(KEYSTORE):
        print("== keystore (first run)")
        run([KEYTOOL, "-genkeypair", "-keystore", KEYSTORE, "-alias", "vuglow",
             "-keyalg", "RSA", "-keysize", "2048", "-validity", "10000",
             "-storepass", KS_PASS, "-keypass", KS_PASS, "-dname", "CN=VuGlow"])

    print("== sign")
    run([JAVA, "-cp", SIGNER_JAR, "com.android.apksigner.ApkSignerTool", "sign",
         "--ks", KEYSTORE, "--ks-pass", f"pass:{KS_PASS}",
         "--key-pass", f"pass:{KS_PASS}",
         "--v1-signing-enabled", "true", "--v2-signing-enabled", "true",
         "--out", OUT_APK, aligned])
    verify = run([JAVA, "-cp", SIGNER_JAR, "com.android.apksigner.ApkSignerTool",
                  "verify", "--verbose", OUT_APK])
    schemes = [ln.strip() for ln in verify.stdout.splitlines()
               if "scheme" in ln and "true" in ln]
    print(f"BUILT {os.path.basename(OUT_APK)} ({os.path.getsize(OUT_APK)} bytes)"
          f"  {' '.join(schemes)}")


if __name__ == "__main__":
    build()

