param(
    [string]$Device = "192.168.2.25:5555",
    [string]$Adb = "C:\Users\denny\Downloads\scrcpy-win64-v5.0.1\adb.exe"
)
& $Adb connect $Device
$root = Split-Path -Parent $PSScriptRoot
& $Adb -s $Device push "$PSScriptRoot\99_astra_boot_tweaks.sh" /data/local/tmp/99_astra_boot_tweaks.sh
& $Adb -s $Device shell "su -c 'mv /data/local/tmp/99_astra_boot_tweaks.sh /data/adb/service.d/99_safe_fullscreen.sh && chmod 755 /data/adb/service.d/99_safe_fullscreen.sh && sh /data/adb/service.d/99_safe_fullscreen.sh'"
Write-Host "Boot tweaks applied. Install Build\Astra.apk and Build\Auto_ProfileChooser.apk as needed."