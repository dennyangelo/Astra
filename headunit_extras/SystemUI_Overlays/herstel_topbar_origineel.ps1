# 1-klik herstelscript: zet de originele topbar-instellingen 100% terug
$adb = "$env:LOCALAPPDATA\Android\Sdk\platform-tools\adb.exe"
$ip = "192.168.2.24:5555"
$origCfg = "c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849\custom_bars_only\from_headunit\current_project.config"

& $adb connect $ip
& $adb -s $ip shell "rm -f /data/QF/protect_dir/project/etc/status_bar_height.config"
& $adb -s $ip push $origCfg /data/QF/protect_dir/project/project.config
& $adb -s $ip shell "chmod 777 /data/QF/protect_dir/project/project.config && chown system:system /data/QF/protect_dir/project/project.config"
& $adb -s $ip shell "setprop persist.sys.qf.prj_type ''"
& $adb -s $ip shell "setprop persist.sys.ui.name gongban_sp"
& $adb -s $ip shell "settings delete global policy_control"
Write-Host "Originele instellingen hersteld! Radio wordt herstart..."
& $adb -s $ip reboot
