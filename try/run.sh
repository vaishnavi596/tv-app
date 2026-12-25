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
adb shell settings put global window_animation_scale 0; adb shell settings put secure show_ime_with_hard_keyboard 1
curl -fsSL -o /tmp/old.apk https://github.com/vaishnavi596/tv-app/releases/download/test-latest/tv-hub.apk
adb install /tmp/old.apk; adb shell am start -n $P/.MainActivity; sleep 25; top old-start; key BACK; sleep 2; top old-closed
adb shell am start -n $P/.MainActivity; sleep 10; top old-reopened; adb uninstall $P
adb install -r "$(find dist -name '*.apk' | head -1)"
adb logcat -c
adb shell am start -W -n $P/.MainActivity >> $O/log.txt
shot 01-start 30; top start
key DPAD_DOWN; shot 01b-first-key 3
key DPAD_RIGHT DPAD_DOWN; shot 02-right-down
key DPAD_DOWN DPAD_DOWN DPAD_DOWN DPAD_DOWN; shot 03-scrolled
key BACK; shot 04-back; top back1
key DPAD_DOWN; shot 05-next-group 2
key DPAD_RIGHT DPAD_UP DPAD_RIGHT DPAD_RIGHT; shot 06-strip
key BACK DPAD_UP DPAD_UP DPAD_UP DPAD_CENTER; shot 07-search 3; key BACK; top search-1; key BACK; shot 07b-search-back 1; top search-back; key DPAD_CENTER; sleep 2
adb shell input text "ndtv"; key ENTER; shot 08-search-done 3
key BACK; for i in 1 2 3 4 5 6 7 8 9 10 11; do adb shell input keyevent KEYCODE_DPAD_DOWN; sleep 0.4; done; key DPAD_RIGHT; shot 09-settings
key DPAD_CENTER; shot 10-pin 3
adb shell input text "1234"; key ENTER; shot 11-kids 3
key BACK; shot 12-back; key BACK; shot 13-ask; top ask
key BACK; sleep 2; top closed
adb shell am start -W -n $P/.MainActivity >> $O/log.txt; shot 14-again 15; top again
adb shell pm clear $P; adb shell am start -n $P/.MainActivity; shot 15-fresh 40
key DPAD_RIGHT DPAD_RIGHT DPAD_RIGHT DPAD_RIGHT DPAD_UP DPAD_CENTER DPAD_CENTER; shot 16-menu 2
key DPAD_CENTER; shot 17-fav 2
key DPAD_CENTER; shot 18-open 15; top open
adb shell am force-stop com.google.android.youtube; adb shell am force-stop com.android.chrome
adb shell pm disable-user --user 0 com.android.chrome
adb shell am start -n $P/.MainActivity; sleep 3; shot 19-return 1; top return
key DPAD_CENTER; shot 21-no-chrome 15; top no-chrome
adb shell pm disable-user --user 0 com.google.android.youtube; adb shell am force-stop $P; adb shell am start -n $P/.MainActivity; sleep 25
key DPAD_CENTER; shot 22-webview 15; top webview; key DPAD_DOWN DPAD_DOWN DPAD_DOWN; shot 23-webview-keys 2; key BACK; shot 24-webview-back 3; top webview-back
adb shell am force-stop $P
adb shell wm size 1080x2400; adb shell wm density 420; adb shell settings put system accelerometer_rotation 0; adb shell settings put system user_rotation 1
adb shell am start -n $P/.MainActivity; shot 20-phone 25; top phone; adb shell uiautomator dump /sdcard/u.xml; adb shell cat /sdcard/u.xml > $O/ui.xml
adb shell input tap 1220 975; shot 20b-phone-dialog 3; key BACK; top phone-dialog-1; shot 20b2-phone-dialog 1; key BACK; shot 20c-phone-dialog-back 1; top phone-dialog-back; key BACK; sleep 1; top phone-closed; adb shell am start -W -n $P/.MainActivity; sleep 12; top phone-again
adb shell settings put system user_rotation 0; shot 25-phone-upright 5
adb logcat -d | grep -iE "I flutter|traceback|AndroidRuntime|ActivityManager.*$P|ActivityTaskManager.*$P|SIG" | tail -400 > $O/logcat.txt
true
