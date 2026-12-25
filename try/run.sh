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
curl -fsSL -o /tmp/old.apk https://github.com/vaishnavi596/tv-app/releases/download/test-latest/tv-hub.apk
NEW="$(find dist -name '*.apk' | head -1)"
adb install -r "$NEW"
for n in 1 2 3; do adb shell am force-stop $P; adb shell am start -n $S; sleep 18; key DPAD_CENTER; sleep 5; top tv$n; adb shell am start -n $S; key BACK; shot tv$n 2; done
adb shell am force-stop com.android.chrome; adb shell am force-stop $P; adb shell am start -n $S; sleep 15; adb shell input tap 200 330; shot tv-touch 2; adb shell input swipe 700 400 700 400 1500; shot tv-hold 2
key BACK; shot tv-hold-back 1; top tv-hold-back
adb shell wm size 1080x2400; adb shell wm density 420; adb shell settings put system user_rotation 0; adb shell am force-stop $P; sleep 3
phone(){ adb shell am start -n $S; sleep 25; shot $1-1 1; adb shell input tap 750 500; shot $1-2-tap 2; adb shell input swipe 180 900 180 900 1500; shot $1-3-hold 2; top $1-hold; key BACK; shot $1-4-back 1; top $1-back; adb shell getevent -p | grep -c ABS_MT >> $O/log.txt; }
phone new; adb uninstall $P; adb install /tmp/old.apk; phone old
adb logcat -d | grep -iE "I flutter|traceback|AndroidRuntime" | tail -60 > $O/logcat.txt
true
