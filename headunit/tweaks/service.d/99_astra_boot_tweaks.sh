#!/system/bin/sh
(
  while [ "$(getprop sys.boot_completed)" != "1" ]; do
    sleep 1
  done
  sleep 2

  apply_boot_fixes() {
    # Launcher & Home
    setprop persist.sys.qf.launcher com.astra.dash
    cmd role add-role-holder android.app.role.HOME com.astra.dash >/dev/null 2>&1 || true
    cmd package set-home-activity --user 0 com.astra.dash/com.openauto.dash.MainActivity >/dev/null 2>&1 || true

    # USB Debugging & Developer Options always ON
    settings put global development_settings_enabled 1
    settings put global adb_enabled 1
    setprop persist.sys.usb.config mtp,adb

    # Wi-Fi always awake + no sleep
    settings put global wifi_sleep_policy 2
    settings put global wifi_on 1

    # Immersive / Fullscreen & Animations
    settings put global policy_control "immersive.status=*" >/dev/null 2>&1 || true
    settings put secure sysui_qs_tiles "screenclose,cell,hotspot,screenshot,clearmemory,restart" >/dev/null 2>&1 || true
    settings put secure icon_blacklist cast >/dev/null 2>&1 || true
    settings put global force_resizable_activities 1
    settings put secure immersive_mode_confirmations confirmed
    settings put global window_animation_scale 1.0
    settings put global transition_animation_scale 1.0
    settings put global animator_duration_scale 1.0
    wm overscan 0,0,0,0

    # Permissions & Overlays
    pm grant com.andrerinas.headunitrevived android.permission.WRITE_SECURE_SETTINGS >/dev/null 2>&1 || true
    pm grant com.astra.dash android.permission.WRITE_SECURE_SETTINGS >/dev/null 2>&1 || true
    appops set com.astra.dash SYSTEM_ALERT_WINDOW allow >/dev/null 2>&1 || true

    # RustDesk background & autostart whitelist
    dumpsys deviceidle whitelist +com.carriez.flutter_hbb >/dev/null 2>&1 || true
    appops set com.carriez.flutter_hbb RUN_IN_BACKGROUND allow >/dev/null 2>&1 || true
    appops set com.carriez.flutter_hbb RUN_ANY_IN_BACKGROUND allow >/dev/null 2>&1 || true
    appops set com.carriez.flutter_hbb SYSTEM_ALERT_WINDOW allow >/dev/null 2>&1 || true
  }

  apply_boot_fixes
  am start -n com.astra.dash/com.openauto.dash.MainActivity >/dev/null 2>&1 || true
  am startservice -n com.carriez.flutter_hbb/.MainService >/dev/null 2>&1 || true
  sleep 5
  apply_boot_fixes
  sleep 10
  apply_boot_fixes
) &