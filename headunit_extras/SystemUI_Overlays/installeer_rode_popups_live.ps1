$ErrorActionPreference = 'Stop'
$adb = 'C:\Users\denny\AppData\Local\Android\Sdk\platform-tools\adb.exe'
$dev = '192.168.2.24:5555'
$root = 'c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849'

Write-Host "1. Verbinden met headunit ($dev)..."
& $adb disconnect $dev 2>$null | Out-Null
& $adb connect $dev
& $adb -s $dev wait-for-device

Write-Host "2. Magisk module + boot script (LF) + navigation_bar_height=108 bijwerken..."
& $adb -s $dev shell "mkdir -p /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework /data/adb/modules/qf_red_theme/system/product/overlay /data/local/tmp/qf_red"
& $adb -s $dev push "$root\custom_bars_only\99_auto_adb_rustdesk.sh" /data/adb/service.d/99_auto_adb_rustdesk.sh
& $adb -s $dev shell "tr -d '\r' < /data/adb/service.d/99_auto_adb_rustdesk.sh > /data/adb/service.d/99_auto_adb_rustdesk.tmp && mv /data/adb/service.d/99_auto_adb_rustdesk.tmp /data/adb/service.d/99_auto_adb_rustdesk.sh && chmod 755 /data/adb/service.d/99_auto_adb_rustdesk.sh"

# Update navigation_bar_height.config cleanly (LF-only) to 108 for 768x1024 / 1024x768 (30% smaller from 154)
& $adb -s $dev shell "printf '720x1280=108\n1280x720=108\n768x1024=108\n1024x768=108\n1200x1920=216\n1920x1200=216\n1200x2000=216\n2000x1200=216\n' > /data/QF/protect_dir/project/etc/navigation_bar_height.config"
& $adb -s $dev shell "setprop persist.sys.navigation_bar_height 108; setprop sys.navigation_bar_height 108"

Write-Host "3. Pushen 30% compactere rode volume popup (QF_Framework_ROOD.apk)..."
& $adb -s $dev push "$root\custom_bars_only\QF_Framework_ROOD.apk" /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk
& $adb -s $dev shell "chmod 644 /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk; chcon u:object_r:system_file:s0 /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk 2>/dev/null || true"
& $adb -s $dev shell "umount /system/priv-app/QF_Framework/QF_Framework.apk 2>/dev/null || true; mount -o bind /data/adb/modules/qf_red_theme/system/priv-app/QF_Framework/QF_Framework.apk /system/priv-app/QF_Framework/QF_Framework.apk"

Write-Host "4. Pushen en activeren RRO overlays (Canbus slide-up + 30% compacte NavBar)..."
foreach ($ov in @(
    @{ file = 'overlay_canbus_rood.apk'; pkg = 'com.qf.overlay.canbus.red' },
    @{ file = 'overlay_navbar_30pct.apk'; pkg = 'com.qf.overlay.navbar.compact' }
)) {
    $local = "$root\custom_bars_only\$($ov.file)"
    $remote = "/data/local/tmp/qf_red/$($ov.file)"
    $modDst = "/data/adb/modules/qf_red_theme/system/product/overlay/$($ov.file)"
    & $adb -s $dev push $local $remote
    & $adb -s $dev shell "cp $remote $modDst && chmod 644 $modDst"
    & $adb -s $dev shell "pm install -r -d $remote && cmd overlay enable --user 0 $($ov.pkg)"
}

Write-Host "5. Clean herstarten in juiste volgorde (framework -> vehicle -> navigationbar) + renice voor instant stuurknoppen..."
& $adb -s $dev shell 'P=$(pidof com.qf.framework); [ -n "$P" ] && kill -9 $P; sleep 2'
& $adb -s $dev shell 'P=$(pidof com.qf.vehicle); [ -n "$P" ] && kill -9 $P; sleep 2'
& $adb -s $dev shell 'P=$(pidof com.qf.navigationbar); [ -n "$P" ] && kill -9 $P; sleep 2'
& $adb -s $dev shell 'for p in com.qf.framework com.qf.navigationbar; do P=$(pidof $p); [ -n "$P" ] && renice -n -20 -p $P; done; P=$(pidof com.qf.vehicle); [ -n "$P" ] && renice -n -12 -p $P; ps -A -o PID,NI,NAME | grep qf\.'

Write-Host "6. Lossless screenshot maken van compacte balk + compacte rode volume popup..."
& $adb -s $dev shell "input tap 620 947; sleep 0.35; screencap -p /sdcard/Download/compact_vol_rood.png; sleep 0.4; input tap 155 947"
& $adb -s $dev pull /sdcard/Download/compact_vol_rood.png "$root\screenshots\05_compact_30pct_volume_live.png"
Write-Host "KLAAR!"
