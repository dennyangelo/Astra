#!/system/bin/sh
sleep 5
settings put global development_settings_enabled 1
settings put global adb_enabled 1
setprop persist.sys.qf.development true
setprop persist.sys.usb.config adb
setprop persist.adb.tcp.port 5555
