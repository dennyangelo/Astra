$ErrorActionPreference = 'Stop'
$adb = 'C:\Users\denny\AppData\Local\Android\Sdk\platform-tools\adb.exe'
$dev = '192.168.2.24:5555'
$root = 'c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849'

Write-Host "1. Verbinden met headunit ($dev)..."
& $adb disconnect 2>$null | Out-Null
& $adb connect $dev
& $adb -s $dev shell "echo CONNECTED_OK"

Write-Host "2. Magisk post-fs-data.sh (fullscreen + ADB lock vóór Android boot) + swipe_navbar.sh installeren..."
& $adb -s $dev shell "mkdir -p /data/adb/modules/qf_red_theme/system/product/overlay /data/local/tmp/qf_red"

# Normalize LF locally in Python? Scripts are already written by write_file, strip any CR on device safely using sed/awk (NEVER tr -d '\r' in PS!)
foreach ($pair in @(
    @{ src = "$root\custom_bars_only\post-fs-data.sh"; dst = "/data/adb/modules/qf_red_theme/post-fs-data.sh" },
    @{ src = "$root\custom_bars_only\swipe_navbar.sh"; dst = "/data/adb/modules/qf_red_theme/swipe_navbar.sh" },
    @{ src = "$root\custom_bars_only\99_auto_adb_rustdesk.sh"; dst = "/data/adb/service.d/99_auto_adb_rustdesk.sh" }
)) {
    # Ensure pure LF bytes before pushing
    $txt = [System.IO.File]::ReadAllText($pair.src).Replace("`r`n", "`n").Replace("`r", "`n")
    [System.IO.File]::WriteAllBytes($pair.src, [System.Text.Encoding]::UTF8.GetBytes($txt))
    & $adb -s $dev push $pair.src $pair.dst
    & $adb -s $dev shell "chmod 755 $($pair.dst)"
}

# Remove conflicting duplicate wifi_adb.sh (keep 00_adb.sh harmlessly or disable its stop/start race — 99_auto_adb_rustdesk handles everything cleanly!)
& $adb -s $dev shell "rm -f /data/adb/service.d/wifi_adb.sh"

# Set status_bar_height=0 AND navigation_bar_height=0 so EVERY app gets 100% edge-to-edge [0,0][768,1024] fullscreen!
& $adb -s $dev shell "printf '720x1280=0\n1280x720=0\n768x1024=0\n1024x768=0\n1200x1920=0\n1920x1200=0\n1200x2000=0\n2000x1200=0\n' > /data/QF/protect_dir/project/etc/navigation_bar_height.config"
& $adb -s $dev shell "printf '720x1280=0\n1280x720=0\n768x1024=0\n1024x768=0\n1200x1920=0\n1920x1200=0\n1200x2000=0\n2000x1200=0\n' > /data/QF/protect_dir/project/etc/status_bar_height.config"

Write-Host "3. Wi-Fi stabiliteit (zonder AA/ZLink te blokkeren) + Canbus exception-spam fix + snelle rode QF_Framework_ROOD.apk..."
& $adb -s $dev shell "settings put global wifi_sleep_policy 2; settings put global wifi_suspend_optimizations_enabled 0; settings put global wifi_watchdog_on 0; settings put global wifi_watchdog_poor_network_test_enabled 0; settings put global wifi_networks_available_notification_on 0; iw wlan0 set power_save off 2>/dev/null || true; settings put global com.openauto.dashKeyShareCarbodyState 0; settings put global com.qf.backcarKeyShareCarbodyState 0"
& $adb -s $dev push "$root\custom_bars_only\QF_Framework_ROOD.apk" /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk
& $adb -s $dev shell "chmod 644 /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk; umount -l /system/priv-app/QF_Framework/QF_Framework.apk 2>/dev/null || true; mount -o bind /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk /system/priv-app/QF_Framework/QF_Framework.apk"

Write-Host "3b. Pushen ultra-slanke 88px RRO overlay (14 KB)..."
& $adb -s $dev push "$root\custom_bars_only\overlay_navbar_30pct.apk" /data/local/tmp/qf_red/overlay_navbar_30pct.apk
& $adb -s $dev shell "cp /data/local/tmp/qf_red/overlay_navbar_30pct.apk /data/adb/modules/qf_red_theme/system/product/overlay/overlay_navbar_30pct.apk && chmod 644 /data/adb/modules/qf_red_theme/system/product/overlay/overlay_navbar_30pct.apk"
& $adb -s $dev shell "pm install -r -d /data/local/tmp/qf_red/overlay_navbar_30pct.apk && cmd overlay enable --user 0 com.qf.overlay.navbar.compact"

Write-Host "4. Pushen & installeren 88px zwevende 60fps-slide NavigationBar APK (3.7 MB)..."
$oldPath = (& $adb -s $dev shell "pm path com.qf.navigationbar").Trim() -replace '^package:',''
$oldDir = if ($oldPath.Contains('/')) { $oldPath.Substring(0, $oldPath.LastIndexOf('/')) } else { '' }
Write-Host "   Huidige NavBar path: $oldPath"
& $adb -s $dev push "$root\custom_bars_only\QF_NavigationBar_SLIM_SLIDE.apk" /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk
& $adb -s $dev shell "cp /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk /data/QF/protect_dir/project/preloadapp/QF_NavigationBar_GongBanVS.apk"
& $adb -s $dev shell "pm install -r -d /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk"
$newPath = (& $adb -s $dev shell "pm path com.qf.navigationbar").Trim() -replace '^package:',''
Write-Host "   Nieuwe NavBar path: $newPath"

# Keep live symlink ONLY for pre-reboot testing? Actually we will check live first, and keep it clean!
if ($oldDir -and $oldDir.StartsWith("/data/app/") -and ($oldPath -ne $newPath)) {
    $newDir = $newPath.Substring(0, $newPath.LastIndexOf('/'))
    Write-Host "   Tijdelijke live symlink $oldDir -> $newDir"
    & $adb -s $dev shell "ln -sf $newDir $oldDir"
}

Write-Host "5. Clean herstarten framework -> vehicle -> navigationbar + renice + 0%-CPU swipe-up daemon..."
& $adb -s $dev shell 'P=$(pidof com.qf.framework); [ -n "$P" ] && kill -9 $P; sleep 2; P=$(pidof com.qf.vehicle); [ -n "$P" ] && kill -9 $P; sleep 2; P=$(pidof com.qf.navigationbar); [ -n "$P" ] && kill -9 $P; sleep 2; for p in com.qf.framework com.qf.navigationbar; do PID=$(pidof $p); [ -n "$PID" ] && renice -n -20 -p $PID; done; PID=$(pidof com.qf.vehicle); [ -n "$PID" ] && renice -n -12 -p $PID'
& $adb -s $dev shell "pkill -f swipe_navbar.sh 2>/dev/null || true; nohup /system/bin/sh /data/adb/modules/qf_red_theme/swipe_navbar.sh </dev/null >/dev/null 2>&1 &"
sleep 2

Write-Host "6. Test 60fps slide-up + lossless screenshot maken..."
& $adb -s $dev shell "am broadcast -a com.qf.action.HIDE_NAVIBAR --ez EXTRA_HIDE_NAVIBAR false; sleep 0.6; screencap -p /sdcard/Download/slim_88px_open.png; dumpsys window windows | grep -A 5 'com.qf.navigationbar'"
& $adb -s $dev pull /sdcard/Download/slim_88px_open.png "$root\screenshots\06_slim_88px_sliding_bar_live.png"
Write-Host "KLAAR!"
