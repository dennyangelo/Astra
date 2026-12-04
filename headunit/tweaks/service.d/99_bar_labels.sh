#!/system/bin/sh
# Keeps the SystemUI bar captions (Wi-Fi SSID + Bluetooth device name alive).
#
# com.qf.barlabels draws those two captions in an overlay window under the
# status bar.  Its own BOOT_COMPLETED / MY_PACKAGE_REPLACED receivers never run
# on this ROM: the sprdpower PowerConfig of system_server drops every broadcast
# to a third-party package ("in apppowerconfig autolaunch black list").  Root
# is not subject to that list, so the service is started from here instead.
#
# Safe to re-run: the service is a no-op when it is already running.

until [ "$(getprop sys.boot_completed)" = "1" ]; do
    sleep 2
done
sleep 8

# the overlay needs "display over other apps"; idempotent
appops set com.qf.barlabels SYSTEM_ALERT_WINDOW allow >/dev/null 2>&1 || true

# WifiInfo.getSSID() is redacted without location access, and this app is in the
# background by design, so it needs the background flavour as well.
pm grant com.qf.barlabels android.permission.ACCESS_FINE_LOCATION >/dev/null 2>&1 || true
pm grant com.qf.barlabels android.permission.ACCESS_COARSE_LOCATION >/dev/null 2>&1 || true
pm grant com.qf.barlabels android.permission.ACCESS_BACKGROUND_LOCATION >/dev/null 2>&1 || true

start_labels() {
    am start-foreground-service -n com.qf.barlabels/.BarLabelsService >/dev/null 2>&1 \
        || am startservice -n com.qf.barlabels/.BarLabelsService >/dev/null 2>&1 \
        || true
}

start_labels

# the window dies with the process, so put it back if Android ever kills it
while true; do
    sleep 60
    if ! pidof com.qf.barlabels >/dev/null 2>&1; then
        start_labels
    fi
done
