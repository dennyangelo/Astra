import os
from build_red_rro_overlays import build_rro

ROOT = r"c:\Users\denny\Downloads\project--gongban_sp--7862--APP.20250506.194849"
OUT_DIR = os.path.join(ROOT, "custom_bars_only")
OUT_APK = os.path.join(OUT_DIR, "overlay_animations_smooth60.apk")
OUT_SYSUI_APK = os.path.join(OUT_DIR, "overlay_systemui_smooth60.apk")

# Apple iOS Control Center / macOS signature silky ease-out curve (instant start + buttery 60fps landing)
APPLE_EASE_OUT_INTERP = '''<?xml version="1.0" encoding="utf-8"?>
<pathInterpolator xmlns:android="http://schemas.android.com/apk/res/android"
    android:controlX1="0.22"
    android:controlY1="1.0"
    android:controlX2="0.36"
    android:controlY2="1.0" />
'''

SYSUI_FLOAT_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromXScale="0.90"
        android:toXScale="1.0"
        android:fromYScale="0.90"
        android:toYScale="1.0"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="260" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.0"
        android:toAlpha="1.0"
        android:duration="160" />
</set>
'''

SYSUI_FLOAT_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromXScale="1.0"
        android:toXScale="0.90"
        android:fromYScale="1.0"
        android:toYScale="0.90"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="200" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.0"
        android:duration="180" />
</set>
'''

SYSUI_INTEGERS = '''<?xml version="1.0" encoding="utf-8"?>
<resources>
    <integer name="one_finger_pop_duration_ms">240</integer>
    <integer name="volume_expand_animation_duration">260</integer>
</resources>
'''

# Apple / macOS-inspired 60 FPS animations using Android 10 public smooth curves:
# - @android:interpolator/decelerate_quint -> 1 - (1-t)^5 (instant response + buttery Apple-like ease-out landing)
# - @android:interpolator/fast_out_slow_in -> cubic-bezier(0.4, 0, 0.2, 1) (silky collapse/close)

IME_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false"
    android:zAdjustment="top">
    <translate
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromYDelta="100%p"
        android:toYDelta="0%"
        android:duration="300" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.65"
        android:toAlpha="1.0"
        android:duration="140" />
</set>
'''

IME_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false"
    android:zAdjustment="top">
    <translate
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromYDelta="0%"
        android:toYDelta="100%p"
        android:duration="230" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.45"
        android:duration="210" />
</set>
'''

# App / Activity Open (macOS/iOS clean zoom-in + slight upward glide)
APP_OPEN_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false"
    android:zAdjustment="top">
    <scale
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromXScale="0.90"
        android:toXScale="1.0"
        android:fromYScale="0.90"
        android:toYScale="1.0"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="320" />
    <translate
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromYDelta="3.5%p"
        android:toYDelta="0%"
        android:duration="320" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.0"
        android:toAlpha="1.0"
        android:duration="130" />
</set>
'''

# Background app / launcher gently recedes when opening a new app (Apple depth effect)
APP_OPEN_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromXScale="1.0"
        android:toXScale="0.95"
        android:fromYScale="1.0"
        android:toYScale="0.95"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="280" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.86"
        android:duration="280" />
</set>
'''

# Closing an app (clean shrink + subtle drop + smooth fade)
APP_CLOSE_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false"
    android:zAdjustment="top">
    <scale
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromXScale="1.0"
        android:toXScale="0.90"
        android:fromYScale="1.0"
        android:toYScale="0.90"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="250" />
    <translate
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromYDelta="0%"
        android:toYDelta="3.5%p"
        android:duration="250" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.0"
        android:duration="210" />
</set>
'''

# Returning home / previous app glides smoothly back forward
APP_CLOSE_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromXScale="0.95"
        android:toXScale="1.0"
        android:fromYScale="0.95"
        android:toYScale="1.0"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="280" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.86"
        android:toAlpha="1.0"
        android:duration="240" />
</set>
'''

# Translucent activity / overlay enter & exit
TRANSLUCENT_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromXScale="0.94"
        android:toXScale="1.0"
        android:fromYScale="0.94"
        android:toYScale="1.0"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="240" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.0"
        android:toAlpha="1.0"
        android:duration="160" />
</set>
'''

TRANSLUCENT_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromXScale="1.0"
        android:toXScale="0.94"
        android:fromYScale="1.0"
        android:toYScale="0.94"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="190" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.0"
        android:duration="170" />
</set>
'''

# Quick Settings / Top Dock Shade smooth ease-out & collapse
DOCK_TOP_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false"
    android:zAdjustment="top">
    <translate
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromYDelta="-100%p"
        android:toYDelta="0%"
        android:duration="340" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.55"
        android:toAlpha="1.0"
        android:duration="200" />
</set>
'''

DOCK_TOP_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false"
    android:zAdjustment="top">
    <translate
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromYDelta="0%"
        android:toYDelta="-100%p"
        android:duration="280" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.45"
        android:duration="240" />
</set>
'''

DOCK_BOTTOM_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <translate
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromYDelta="100%p"
        android:toYDelta="0%"
        android:duration="280" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.7"
        android:toAlpha="1.0"
        android:duration="140" />
</set>
'''

DOCK_BOTTOM_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <translate
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromYDelta="0%"
        android:toYDelta="100%p"
        android:duration="220" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.5"
        android:duration="200" />
</set>
'''

# Dialogs / Popups (macOS-like gentle scale + fade)
DIALOG_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromXScale="0.92"
        android:toXScale="1.0"
        android:fromYScale="0.92"
        android:toYScale="1.0"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="240" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.0"
        android:toAlpha="1.0"
        android:duration="160" />
</set>
'''

DIALOG_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <scale
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromXScale="1.0"
        android:toXScale="0.94"
        android:fromYScale="1.0"
        android:toYScale="0.94"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="180" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.0"
        android:duration="160" />
</set>
'''

TOAST_ENTER = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <translate
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromYDelta="22%"
        android:toYDelta="0%"
        android:duration="220" />
    <scale
        android:interpolator="@android:interpolator/decelerate_quint"
        android:fromXScale="0.95"
        android:toXScale="1.0"
        android:fromYScale="0.95"
        android:toYScale="1.0"
        android:pivotX="50%"
        android:pivotY="50%"
        android:duration="220" />
    <alpha
        android:interpolator="@android:interpolator/decelerate_quad"
        android:fromAlpha="0.0"
        android:toAlpha="1.0"
        android:duration="140" />
</set>
'''

TOAST_EXIT = '''<?xml version="1.0" encoding="utf-8"?>
<set xmlns:android="http://schemas.android.com/apk/res/android"
    android:shareInterpolator="false">
    <translate
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromYDelta="0%"
        android:toYDelta="18%"
        android:duration="180" />
    <alpha
        android:interpolator="@android:interpolator/fast_out_slow_in"
        android:fromAlpha="1.0"
        android:toAlpha="0.0"
        android:duration="170" />
</set>
'''


def main():
    files = {
        # Gboard / IME slide-up & slide-down
        "anim/input_method_enter.xml": IME_ENTER,
        "anim/input_method_exit.xml": IME_EXIT,
        "anim/input_method_fancy_enter.xml": IME_ENTER,
        "anim/input_method_fancy_exit.xml": IME_EXIT,
        "anim/input_method_extract_enter.xml": IME_ENTER,
        "anim/input_method_extract_exit.xml": IME_EXIT,
        # App / Activity / Task / Wallpaper transitions (macOS/Apple clean zoom + depth)
        "anim/activity_open_enter.xml": APP_OPEN_ENTER,
        "anim/activity_open_exit.xml": APP_OPEN_EXIT,
        "anim/activity_close_enter.xml": APP_CLOSE_ENTER,
        "anim/activity_close_exit.xml": APP_CLOSE_EXIT,
        "anim/task_open_enter.xml": APP_OPEN_ENTER,
        "anim/task_open_exit.xml": APP_OPEN_EXIT,
        "anim/task_close_enter.xml": APP_CLOSE_ENTER,
        "anim/task_close_exit.xml": APP_CLOSE_EXIT,
        "anim/wallpaper_close_enter.xml": APP_OPEN_ENTER,
        "anim/wallpaper_close_exit.xml": APP_OPEN_EXIT,
        "anim/wallpaper_open_enter.xml": APP_CLOSE_ENTER,
        "anim/wallpaper_open_exit.xml": APP_CLOSE_EXIT,
        "anim/activity_translucent_open_enter.xml": TRANSLUCENT_ENTER,
        "anim/activity_translucent_close_exit.xml": TRANSLUCENT_EXIT,
        # Top shade / Dock smooth ease-out & collapse
        "anim/dock_top_enter.xml": DOCK_TOP_ENTER,
        "anim/dock_top_exit.xml": DOCK_TOP_EXIT,
        "anim/dock_top_exit_keyguard.xml": DOCK_TOP_EXIT,
        "anim/dock_bottom_enter.xml": DOCK_BOTTOM_ENTER,
        "anim/dock_bottom_exit.xml": DOCK_BOTTOM_EXIT,
        "anim/dock_bottom_exit_keyguard.xml": DOCK_BOTTOM_EXIT,
        # Dialogs, popups & toasts
        "anim/dialog_enter.xml": DIALOG_ENTER,
        "anim/dialog_exit.xml": DIALOG_EXIT,
        "anim/grow_fade_in.xml": DIALOG_ENTER,
        "anim/grow_fade_in_center.xml": DIALOG_ENTER,
        "anim/grow_fade_in_from_bottom.xml": IME_ENTER,
        "anim/shrink_fade_out.xml": DIALOG_EXIT,
        "anim/shrink_fade_out_center.xml": DIALOG_EXIT,
        "anim/shrink_fade_out_from_bottom.xml": IME_EXIT,
        "anim/options_panel_enter.xml": DIALOG_ENTER,
        "anim/options_panel_exit.xml": DIALOG_EXIT,
        "anim/toast_enter.xml": TOAST_ENTER,
        "anim/toast_exit.xml": TOAST_EXIT,
        # Global silky Apple-like easing for framework & shade flings
        "interpolator/fast_out_slow_in.xml": APPLE_EASE_OUT_INTERP,
        "interpolator/linear_out_slow_in.xml": APPLE_EASE_OUT_INTERP,
    }
    build_rro(
        "com.qf.overlay.animations.smooth60",
        "android",
        "QF Smooth 60FPS Apple-Style Animations",
        files,
        OUT_APK,
    )

    # Companion SystemUI Quick Settings smooth easing overlay (100% independently toggleable)
    sysui_anim_files = {
        "interpolator/fast_out_slow_in.xml": APPLE_EASE_OUT_INTERP,
        "interpolator/mr_fast_out_slow_in.xml": APPLE_EASE_OUT_INTERP,
        "interpolator/mr_linear_out_slow_in.xml": APPLE_EASE_OUT_INTERP,
        "anim/float_panel_enter.xml": SYSUI_FLOAT_ENTER,
        "anim/float_panel_exit.xml": SYSUI_FLOAT_EXIT,
        "values/integers.xml": SYSUI_INTEGERS,
    }
    build_rro(
        "com.qf.overlay.systemui.smooth60",
        "com.android.systemui",
        "QF Quick Settings 60FPS Smooth Easing",
        sysui_anim_files,
        OUT_SYSUI_APK,
    )


if __name__ == "__main__":
    main()
