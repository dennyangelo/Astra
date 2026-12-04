$ErrorActionPreference = 'Stop'
$adb = 'C:\Users\denny\AppData\Local\Android\Sdk\platform-tools\adb.exe'
$dev = '192.168.2.24:5555'
$root = 'c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849'
$apkLocal = "$root\custom_bars_only\QF_NavigationBar_SLIM_SLIDE.apk"
$expectedSize = (Get-Item $apkLocal).Length

& $adb disconnect 2>$null | Out-Null
& $adb connect $dev
& $adb -s $dev shell "echo CONNECTED_OK"

# Push updated swipe_navbar.sh (now includes top-edge swipe-down for Quick Settings!)
$swTxt = [System.IO.File]::ReadAllText("$root\custom_bars_only\swipe_navbar.sh").Replace("`r`n", "`n").Replace("`r", "`n")
[System.IO.File]::WriteAllBytes("$root\custom_bars_only\swipe_navbar.sh", [System.Text.Encoding]::UTF8.GetBytes($swTxt))
& $adb -s $dev push "$root\custom_bars_only\swipe_navbar.sh" /data/adb/modules/qf_red_theme/swipe_navbar.sh
& $adb -s $dev shell "chmod 755 /data/adb/modules/qf_red_theme/swipe_navbar.sh"

$remoteSize = (& $adb -s $dev shell "stat -c %s /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk 2>/dev/null || echo 0").Trim()
if ($remoteSize -ne "$expectedSize") {
    Write-Host "Pushen QF_NavigationBar_SLIM_SLIDE.apk ($expectedSize bytes)..."
    & $adb -s $dev push $apkLocal /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk
} else {
    Write-Host "APK is al compleet op device ($remoteSize bytes) — direct installeren!"
}

& $adb -s $dev shell "cp /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk /data/QF/protect_dir/project/preloadapp/QF_NavigationBar_GongBanVS.apk && pm install -r -d /data/local/tmp/qf_red/QF_NavigationBar_SLIM_SLIDE.apk"
$newPath = (& $adb -s $dev shell "pm path com.qf.navigationbar").Trim() -replace '^package:',''
$newDir = $newPath.Substring(0, $newPath.LastIndexOf('/'))
& $adb -s $dev shell "find /data/app -maxdepth 1 -type l -name 'com.qf.navigationbar-*' -delete; ln -sf $newDir /data/app/com.qf.navigationbar-XBfdYbWEdVY-VLAms-NTCg==; ln -sf $newDir /data/app/com.qf.navigationbar-UMF9OtbcE27VxdNVknrrOw=="
& $adb -s $dev shell 'P=$(pidof com.qf.navigationbar); [ -n "$P" ] && kill -9 $P; sleep 2; am startservice com.qf.navigationbar/.NavigationBarService; sleep 1.5; P=$(pidof com.qf.navigationbar); [ -n "$P" ] && renice -n -20 -p $P'
& $adb -s $dev shell "pkill -f swipe_navbar.sh 2>/dev/null || true; nohup /system/bin/sh /data/adb/modules/qf_red_theme/swipe_navbar.sh </dev/null >/dev/null 2>&1 &"
Start-Sleep -Seconds 1
& $adb -s $dev shell "am broadcast -a com.qf.action.HIDE_NAVIBAR --ez EXTRA_HIDE_NAVIBAR false; sleep 0.7; screencap -p /sdcard/Download/slim_88px_slide_ok.png"
& $adb -s $dev shell "dumpsys window windows" | Select-String -Pattern "NavigationBar 0|com\.qf\.navigationbar|mFrame=|windowAnimations" | Select-Object -First 25
& $adb -s $dev pull /sdcard/Download/slim_88px_slide_ok.png "$root\screenshots\06_slim_88px_sliding_bar_live.png"
Write-Host "KLAAR!"
