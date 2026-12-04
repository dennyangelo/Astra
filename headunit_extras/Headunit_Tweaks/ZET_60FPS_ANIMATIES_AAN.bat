@echo off
title Zet 60fps Apple-Style Animaties Aan (Opel Astra J Headunit)
set ADB="C:\Users\denny\Downloads\scrcpy-win64-v5.0.1\adb.exe"
set TARGET=192.168.2.24:5555

echo Verbinden met headunit (%TARGET%)...
%ADB% connect %TARGET%
echo.
echo 60fps Apple-style animaties (incl. Quick Settings easing) activeren...
%ADB% -s %TARGET% shell "touch /data/adb/qf_smooth60_enabled; cmd overlay enable --user 0 com.qf.overlay.animations.smooth60; cmd overlay enable --user 0 com.qf.overlay.systemui.smooth60; settings put global window_animation_scale 1.0; settings put global transition_animation_scale 1.0; settings put global animator_duration_scale 1.0; P=$(pidof com.android.systemui); [ -n \"$P\" ] && renice -n -18 -p $P 2>/dev/null; G=$(pidof com.google.android.inputmethod.latin); [ -n \"$G\" ] && renice -n -12 -p $G 2>/dev/null"
echo.
echo KLAAR! Alle 60fps animaties (Gboard, apps, Quick Settings, dialogs) staan weer aan!
pause
