param(
    [string]$Ip = '192.168.2.25:5555',
    # Keep the native bar hidden (`immersive.status=*`), i.e. the slim-slide
    # setup; by default the redesigned bar is made visible again.
    [switch]$HideBar,
    [switch]$SkipRestart
)
# Install / enable the v15 top-bar RRO + the com.qf.barlabels companion app.
#
# v15 = one 16px ink height for every glyph, captions each 6px right of their own
# glyph and a 64dp spacer in the right cluster that gives the SSID its 81px (the
# whole "LeeuwenLAN" instead of "Leeuw…").  The framework's own bluetooth rune
# stays in the bar (only `cast` is blacklisted here) and the app hides it while
# the adapter is off, through icon_blacklist - which is why WRITE_SECURE_SETTINGS
# is granted below.
#
# Everything is logged to _live\deploy_v15.log so the run can be inspected
# afterwards.
$ErrorActionPreference = 'Continue'
$adb = 'C:\Users\denny\Desktop\platform-tools\adb.exe'
if (-not (Test-Path $adb)) {
    $adb = 'C:\Users\denny\AppData\Local\Android\Sdk\platform-tools\adb.exe'
}
$root = 'c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849'
$cb = "$root\custom_bars_only"
$log = "$cb\_live\deploy_v15.log"
$overlay = 'com.qf.overlay.systemui.topbar'
$app = 'com.qf.barlabels'

function Log([string]$text) {
    Write-Host $text
    Add-Content -LiteralPath $log -Value $text -Encoding UTF8
}

function Adb([string]$cmd) {
    # NOTE: never name this parameter $args - that is an automatic variable, it
    # expands to nothing here and `adb shell` then opens an interactive shell and
    # blocks the whole deploy forever.
    if (-not $cmd) { return '' }
    $out = & $adb -s $Ip shell $cmd 2>&1
    Log ("   $cmd -> " + (($out | Out-String).Trim()))
    return $out
}

Set-Content -Path $log -Value ("=== deploy v15 {0} ===" -f (Get-Date -Format 'HH:mm:ss')) -Encoding UTF8

Log '1. connect'
& $adb connect $Ip 2>&1 | ForEach-Object { Log $_ }
& $adb -s $Ip wait-for-device

Log '2. install RRO (v15)'
# NOT `install -r`: the idmap/resource-cache of this ROM keeps pointing at the
# old entry table after an in-place replace (layouts then half-apply: the
# status_bar.xml of the new build with the dimens of the old one), and the
# package manager can leave the *components* unresolvable for a while.  A clean
# uninstall + install is the only reliable sequence (see TOPBAR_NOTES.md).
& $adb -s $Ip uninstall $overlay 2>&1 | ForEach-Object { Log $_ }
& $adb -s $Ip install "$cb\overlay_systemui_topbar_full.apk" 2>&1 | ForEach-Object { Log $_ }
& $adb -s $Ip shell "cmd overlay enable --user 0 $overlay" 2>&1 | ForEach-Object { Log $_ }
& $adb -s $Ip shell 'cmd overlay list' 2>&1 | Select-String -Pattern 'systemui' | ForEach-Object { Log $_.Line }

Log '3. install companion app (v15)'
& $adb -s $Ip shell "am force-stop $app" 2>&1 | Out-Null
& $adb -s $Ip uninstall $app 2>&1 | ForEach-Object { Log $_ }
& $adb -s $Ip install -g "$cb\bar_labels.apk" 2>&1 | ForEach-Object { Log $_ }
& $adb -s $Ip shell "appops set $app SYSTEM_ALERT_WINDOW allow" 2>&1 | Out-Null
& $adb -s $Ip shell "pm grant $app android.permission.ACCESS_FINE_LOCATION" 2>&1 | Out-Null
& $adb -s $Ip shell "pm grant $app android.permission.ACCESS_COARSE_LOCATION" 2>&1 | Out-Null
& $adb -s $Ip shell "pm grant $app android.permission.ACCESS_BACKGROUND_LOCATION" 2>&1 | Out-Null
# BluetoothRune hides the framework rune (icon_blacklist) while the adapter is off.
# WRITE_SECURE_SETTINGS is signature|privileged|development, so `pm grant` from the
# shell works and the app may write that one secure setting from then on.
& $adb -s $Ip shell "pm grant $app android.permission.WRITE_SECURE_SETTINGS" 2>&1 | Out-Null
& $adb -s $Ip shell "dumpsys package $app" 2>&1 |
    Select-String -Pattern 'WRITE_SECURE_SETTINGS' | ForEach-Object { Log ("   " + $_.Line.Trim()) }

Log '3b. enable the accessibility service (captions in the bar row)'
# BarLabelsA11y draws the SSID / bluetooth captions *inside* the icon row: only
# an enabled accessibility service may add a TYPE_ACCESSIBILITY_OVERLAY window,
# and those are the only windows stacked above the status bar.  The existing
# services of the unit (RustDesk input, VU glow, quickball, split screen) must
# stay enabled, so the list is rewritten with ours appended, not replaced.
$comp = "$app/$app.BarLabelsA11y"
# The unit's adb-over-TCP drops a connection now and then (seen: `device not
# found` in the middle of this step).  An empty *read* then looks like "no
# accessibility service is enabled", and rewriting the list from that answer
# silently disabled the four services of the unit - so the read is retried.
function ReadSetting([string]$cmd) {
    $value = ''
    for ($i = 0; $i -lt 4; $i++) {
        $out = ((& $adb -s $Ip shell $cmd) -join '').Trim()
        if ($out -and $out -notmatch 'not found|offline|error:|closed') {
            return $out
        }
        Log ("   retry read (" + ($i + 1) + "): " + $out)
        & $adb connect $Ip 2>&1 | Out-Null
        Start-Sleep -Seconds 3
        $value = $out
    }
    return $value
}
$cur = ReadSetting 'settings get secure enabled_accessibility_services'
if ($cur -eq 'null') { $cur = '' }
$parts = @($cur -split ':' | Where-Object { $_ -ne '' -and $_ -ne 'null' -and $_ -notlike "$app/*" })
if ($parts -notcontains $comp) { $parts += $comp }
$new = ($parts -join ':')
Log ("   enabled_accessibility_services: '" + $cur + "' -> '" + $new + "'")
# The system reads the service config (notificationTimeout, flags, ...) from the
# APK only when the service is *bound*.  A plain `install -r` usually drops the
# component (which rebinds when it is put back), but when it survives a rebind
# never happens and the bar would keep honouring the old 1000 ms event throttle.
# So the service is always removed and put back.
$without = (($parts | Where-Object { $_ -ne $comp }) -join ':')
if ($without -ne '' -and $parts -contains $comp -and $cur -eq $new) {
    & $adb -s $Ip shell "settings put secure enabled_accessibility_services '$without'" 2>&1 | Out-Null
    Start-Sleep -Seconds 1
}
& $adb -s $Ip shell "settings put secure enabled_accessibility_services '$new'" 2>&1 | Out-Null
& $adb -s $Ip shell 'settings put secure accessibility_enabled 1' 2>&1 | Out-Null
$check = ReadSetting 'settings get secure enabled_accessibility_services'
Log ("   now: " + $check)
if ($check -notlike "*$comp*") {
    Log '   ERROR: the accessibility service is not enabled - the captions stay away'
}

Log '4. icon_blacklist: only cast (the bluetooth rune is managed by the app at runtime)'
# The framework bluetooth rune stays in the bar: com.qf.barlabels adds "bluetooth"
# to this list itself while the adapter is off and removes it again when the
# adapter comes on (BluetoothRune), so a *static* entry here would also hide the
# rune of a connected phone.  The installer only makes sure "cast" stays out and
# that no stale "bluetooth" survives from an older build.
$cur = ReadSetting 'settings get secure icon_blacklist'
if ($cur -eq 'null') { $cur = '' }
$parts = @($cur -split ',' | Where-Object { $_ -ne '' -and $_ -ne 'null' -and $_ -ne 'bluetooth' })
if ($parts -notcontains 'cast') { $parts += 'cast' }
$new = ($parts -join ',')
Log ("   icon_blacklist: '" + $cur + "' -> '" + $new + "'")
& $adb -s $Ip shell "settings put secure icon_blacklist '$new'" 2>&1 | Out-Null
& $adb -s $Ip shell 'settings get secure icon_blacklist' 2>&1 | ForEach-Object { Log ("   now: " + $_) }

Log '5. status bar visible (no immersive)'
if ($HideBar) {
    Adb "settings put global policy_control 'immersive.status=*'" | Out-Null
} else {
    Adb 'settings delete global policy_control' | Out-Null
}

if (-not $SkipRestart) {
    Log '6. restart SystemUI (layouts + blacklist are read at inflate/start)'
    & $adb -s $Ip shell 'killall com.android.systemui' 2>&1 | Out-Null
    Start-Sleep -Seconds 6
    for ($i = 0; $i -lt 24; $i++) {
        $sui = (& $adb -s $Ip shell 'pidof com.android.systemui' 2>$null) -join ''
        if ($sui -match '\d') { break }
        Start-Sleep -Seconds 5
    }
    Log ("   systemui pid=" + ((& $adb -s $Ip shell 'pidof com.android.systemui') -join ''))
}

Log '7. start companion app'
# right after a fresh install the activity resolver can still answer "does not
# exist" for a few seconds, so retry instead of failing the deploy
$started = $false
for ($i = 0; $i -lt 6; $i++) {
    $out = (& $adb -s $Ip shell "am start -n $app/.MainActivity" 2>&1) -join ' '
    Log ("   try " + ($i + 1) + ": " + $out.Trim())
    if ($out -notmatch 'does not exist') { $started = $true; break }
    Start-Sleep -Seconds 4
}
if (-not $started) { Log '   ERROR: MainActivity is not resolvable, check `pm path`' }
Start-Sleep -Seconds 5
Log ("   pidof {0} = {1}" -f $app, ((& $adb -s $Ip shell "pidof $app") -join ''))

Log '8. windows'
& $adb -s $Ip shell 'dumpsys window windows' 2>&1 |
    Select-String -Pattern 'Window #|QF BarLabels|StatusBar' | ForEach-Object { Log $_.Line }

Log '9. app log (geometry line = the positions the app really used)'
# logcat is deaf on this ROM, so the app writes its own log to a file that
# `adb shell` can read (see TOPBAR_NOTES.md, section "Diagnostics")
& $adb -s $Ip shell 'cat /sdcard/Android/data/com.qf.barlabels/files/bar_labels.log' 2>&1 |
    ForEach-Object { Log $_ }
& $adb -s $Ip logcat -d -t 600 -s 'BarLabels:*' AndroidRuntime:E 2>&1 | ForEach-Object { Log $_ }

Log '10. inflate errors?'
& $adb -s $Ip logcat -d -b crash -b main -t 3000 2>$null |
    Select-String -Pattern 'InflateException|Resources\$NotFound|FATAL EXCEPTION' |
    ForEach-Object { Log $_.Line } | Select-Object -Last 15

Log '11. screenshots'
& $adb -s $Ip shell 'screencap -p /sdcard/Download/topbar_v15_bar.png' 2>&1 | Out-Null
& $adb -s $Ip pull /sdcard/Download/topbar_v15_bar.png "$root\screenshots\topbar_v15_bar.png" 2>&1 | Out-Null
& $adb -s $Ip shell 'cmd statusbar expand-settings; sleep 1; screencap -p /sdcard/Download/topbar_v15_qs.png' 2>&1 | Out-Null
& $adb -s $Ip pull /sdcard/Download/topbar_v15_qs.png "$root\screenshots\topbar_v15_qs.png" 2>&1 | Out-Null
& $adb -s $Ip shell 'cmd statusbar collapse' 2>&1 | Out-Null

Push-Location $cb
python zoom_strip.py "$root\screenshots\topbar_v15_bar.png" 65 2 2>&1 | ForEach-Object { Log $_ }
Pop-Location

Log 'KLAAR -> screenshots\topbar_v15_bar.png (+ _strip), topbar_v15_qs.png'
Log 'Check in the strip: 12.0V [bat] 1 [spk] CLOCK [bt] JBL… [wifi] LeeuwenLAN, i.e.'
Log 'captions 12px, 6px right of their glyph, and no bt rune while the adapter is off.'
