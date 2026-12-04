import os
import shutil
import subprocess
import sys
import tempfile
import zipfile

from build_qf_framework_rood import sign_apk_v1

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
CBO = os.path.join(ROOT, "custom_bars_only")
MOD_DIR = os.path.join(CBO, "astra_sysui_motion")
SDK = r"C:\Users\denny\AppData\Local\Android\Sdk"
BUILD_TOOLS = os.path.join(SDK, "build-tools", "35.0.0")
AAPT2 = os.path.join(BUILD_TOOLS, "aapt2.exe")
D8 = os.path.join(BUILD_TOOLS, "d8.bat")
ANDROID_JAR = os.path.join(SDK, "platforms", "android-29", "android.jar")
ADB = r"C:\Users\denny\Downloads\scrcpy-win64-v5.0.1\adb.exe"
JAVAC = os.path.join(CBO, "_tools", "jdk-17.0.21.1+2", "bin", "javac.exe")
ZIPALIGN = os.path.join(BUILD_TOOLS, "zipalign.exe")
OUT_APK = os.path.join(CBO, "AstraSystemUIMotion.apk")
IP = "192.168.2.25:5555"

XPOSED_STUBS = {
    "de/robv/android/xposed/IXposedHookLoadPackage.java": """package de.robv.android.xposed;
import de.robv.android.xposed.callbacks.XC_LoadPackage;
public interface IXposedHookLoadPackage {
    void handleLoadPackage(XC_LoadPackage.LoadPackageParam lpparam) throws Throwable;
}
""",
    "de/robv/android/xposed/callbacks/XC_LoadPackage.java": """package de.robv.android.xposed.callbacks;
public class XC_LoadPackage {
    public static class LoadPackageParam {
        public String packageName;
        public ClassLoader classLoader;
    }
}
""",
    "de/robv/android/xposed/XC_MethodHook.java": """package de.robv.android.xposed;
import java.lang.reflect.Member;
public abstract class XC_MethodHook {
    public static class MethodHookParam {
        public Member method;
        public Object thisObject;
        public Object[] args;
        public Object getResult() { return null; }
        public void setResult(Object result) {}
    }
    protected void beforeHookedMethod(MethodHookParam param) throws Throwable {}
    protected void afterHookedMethod(MethodHookParam param) throws Throwable {}
}
""",
    "de/robv/android/xposed/XposedBridge.java": """package de.robv.android.xposed;
import java.lang.reflect.Member;
import java.util.Set;
public final class XposedBridge {
    public static void log(String text) {}
    public static Set<Object> hookAllMethods(Class<?> hookClass, String methodName, XC_MethodHook callback) { return null; }
    public static Object invokeOriginalMethod(Member method, Object thisObject, Object[] args) throws Throwable { return null; }
}
""",
    "de/robv/android/xposed/XposedHelpers.java": """package de.robv.android.xposed;
public final class XposedHelpers {
    public static Class<?> findClass(String className, ClassLoader classLoader) { return null; }
    public static Object getObjectField(Object obj, String fieldName) { return null; }
    public static int getIntField(Object obj, String fieldName) { return 0; }
    public static void setIntField(Object obj, String fieldName, int value) {}
}
""",
}


def run(cmd):
    subprocess.run(cmd, check=True)


def main():
    tmp = tempfile.mkdtemp(prefix="sysui_motion_")
    try:
        stub_src = os.path.join(tmp, "stub_src")
        stub_cls = os.path.join(tmp, "stub_cls")
        app_cls = os.path.join(tmp, "app_cls")
        dex_dir = os.path.join(tmp, "dex")
        os.makedirs(stub_cls)
        os.makedirs(app_cls)
        os.makedirs(dex_dir)

        stub_files = []
        for rel, content in XPOSED_STUBS.items():
            p = os.path.join(stub_src, rel)
            os.makedirs(os.path.dirname(p), exist_ok=True)
            with open(p, "w", encoding="utf-8") as f:
                f.write(content)
            stub_files.append(p)

        run([JAVAC, "-source", "8", "-target", "8", "-d", stub_cls] + stub_files)

        hook_src = os.path.join(MOD_DIR, "src", "com", "astra", "systemui", "motion", "SystemUIMotionHook.java")
        run([
            JAVAC, "-source", "8", "-target", "8",
            "-bootclasspath", ANDROID_JAR,
            "-classpath", stub_cls,
            "-encoding", "UTF-8", "-nowarn", "-Xlint:none",
            "-d", app_cls, hook_src
        ])

        class_files = []
        for root_dir, _, files in os.walk(app_cls):
            for fn in files:
                if fn.endswith(".class"):
                    class_files.append(os.path.join(root_dir, fn))

        run([D8, "--release", "--min-api", "29", "--lib", ANDROID_JAR, "--output", dex_dir] + class_files)

        unsigned_apk = os.path.join(tmp, "unsigned.apk")
        run([
            AAPT2, "link", "-o", unsigned_apk,
            "-I", ANDROID_JAR,
            "--manifest", os.path.join(MOD_DIR, "AndroidManifest.xml"),
            "--min-sdk-version", "29",
            "--target-sdk-version", "29",
            "-A", os.path.join(MOD_DIR, "assets")
        ])

        with zipfile.ZipFile(unsigned_apk, "a", compression=zipfile.ZIP_DEFLATED) as z:
            z.write(os.path.join(dex_dir, "classes.dex"), "classes.dex")

        signed_apk = os.path.join(tmp, "signed.apk")
        sign_apk_v1(unsigned_apk, signed_apk)
        if os.path.exists(OUT_APK):
            os.remove(OUT_APK)
        run([ZIPALIGN, "-f", "4", signed_apk, OUT_APK])
        print(f"BUILT {OUT_APK} ({os.path.getsize(OUT_APK):,} bytes)")

        if len(sys.argv) > 1 and sys.argv[1] == "install":
            run([ADB, "connect", IP])
            run([ADB, "-s", IP, "install", "-r", OUT_APK])
            print("INSTALLED AstraSystemUIMotion.apk on headunit (no reboot).")
    finally:
        shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()
