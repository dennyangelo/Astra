@echo off
title Herstel Standaard Animaties (Opel Astra J Headunit)
set ADB="C:\Users\denny\Downloads\scrcpy-win64-v5.0.1\adb.exe"
set TARGET=192.168.2.24:5555

echo Verbinden met headunit (%TARGET%)...
%ADB% connect %TARGET%
echo.
echo 60fps custom animatie-overlays uitschakelen...
%ADB% -s %TARGET% shell "cmd overlay disable --user 0 com.qf.overlay.animations.smooth60; cmd overlay disable --user 0 com.qf.overlay.systemui.smooth60; rm -f /data/adb/qf_smooth60_enabled; settings put global window_animation_scale 0.0; settings put global transition_animation_scale 0.1; settings put global animator_duration_scale 1.0"
echo.
echo KLAAR! Standaard animaties zijn direct hersteld (zonder reboot nodig).
echo Je kunt dit altijd weer aanzetten met ZET_60FPS_ANIMATIES_AAN.bat.
pause
