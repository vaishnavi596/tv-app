set -x
PATH=$PATH:$ANDROID_HOME/platform-tools; O=try/out; rm -rf $O; mkdir -p $O
P=com.tvhub.tv_hub
shot(){ sleep "${2:-1}"; adb exec-out screencap -p > /tmp/s.png; python3 - "$O/$1.png" <<'PY'
import sys,subprocess
try:
    from PIL import Image
except ImportError:
    subprocess.run([sys.executable,'-m','pip','install','-q','pillow']); from PIL import Image
im=Image.open('/tmp/s.png').convert('RGB'); im.thumbnail((960,960)); im.quantize(64).save(sys.argv[1])
PY
}
key(){ for k in "$@"; do adb shell input keyevent KEYCODE_$k; sleep 0.7; done; }
top(){ echo "$1: $(adb shell dumpsys activity activities | grep -m1 -E 'mResumedActivity|topResumedActivity')" >> $O/log.txt; }
S=$P/.MainActivity
adb shell settings put global window_animation_scale 0; adb shell settings put secure show_ime_with_hard_keyboard 1
adb shell settings put system accelerometer_rotation 0
adb install -r "$(find dist -name '*.apk' | head -1)"
adb shell am start -n $S; sleep 20; key DPAD_UP; adb shell input tap 144 546; shot tv-tap 3; adb shell input swipe 1120 213 1120 213 1500; shot tv-hold 2; key BACK; shot tv-hold-back 1; top tv-hold-back
adb shell wm size 1080x2160; adb shell wm density 420; adb shell settings put system user_rotation 0; adb shell am force-stop $P; sleep 3
adb shell am start -n $S; sleep 25; shot p1 1; adb shell input tap 668 339; shot p2-tap 3; adb shell input swipe 165 746 165 746 1500; shot p3-hold 2; key BACK; shot p4-back 1; top phone-hold-back; key BACK; sleep 1; top phone-closed
adb logcat -d | grep -iE "I flutter|traceback|AndroidRuntime" | tail -60 > $O/logcat.txt
true
