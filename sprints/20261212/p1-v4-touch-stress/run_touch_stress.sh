#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p1-v4-touch-stress"
DBG="python3 $OUT/dbg.py --tcp 192.168.1.92:4822"
LOGGER_PID=""

if ! mkdir /tmp/elish-board.lock 2>/dev/null; then
  echo "ERROR: /tmp/elish-board.lock already exists"
  exit 1
fi

cleanup() {
  if [ -n "${LOGGER_PID:-}" ]; then
    kill "$LOGGER_PID" 2>/dev/null || true
    wait "$LOGGER_PID" 2>/dev/null || true
  fi
  rmdir /tmp/elish-board.lock 2>/dev/null || true
}
trap cleanup EXIT

echo "=== 1. Wait up to 120s for fastboot 551038f4 ==="
FB_FOUND=0
for i in $(seq 1 60); do
  if fastboot devices | grep -q "551038f4"; then
    FB_FOUND=1
    break
  fi
  sleep 2
done

if [ "$FB_FOUND" -ne 1 ]; then
  echo "ERROR: 551038f4 not in fastboot after 120s"
  fastboot devices || true
  ls -la /dev/cu.usbmodem* 2>&1 || true
  exit 1
fi
fastboot devices

echo "=== 2. Boot p1-all-v4-debug-hil.img ==="
fastboot -s 551038f4 boot .local/images/p1-all-v4/p1-all-v4-debug-hil.img

echo "=== 3. Start termios logger ==="
: > "$OUT/console.log"
python3 "$OUT/termios_logger.py" "$OUT/console.log" &
LOGGER_PID=$!

echo "=== 4. Wait for 192.168.1.92:4822 ping ==="
PING_OK=0
for i in $(seq 1 60); do
  if $DBG ping > "$OUT/boot_ping.txt" 2>&1; then
    PING_OK=1
    echo "Ping succeeded at attempt $i: $(cat "$OUT/boot_ping.txt")"
    break
  fi
  sleep 2
done

if [ "$PING_OK" -ne 1 ]; then
  echo "ERROR: TCP ping failed after 120s"
  cat "$OUT/boot_ping.txt" || true
  exit 1
fi

echo "=== 5. P1-TOUCH-120HZ stress test (22x swipe 1000ms) ==="
: > "$OUT/swipes.log"
for i in $(seq 1 22); do
  if [ $((i % 2)) -eq 1 ]; then
    $DBG swipe 800 1800 800 600 1000 >> "$OUT/swipes.log" 2>&1 || echo "swipe $i failed" >> "$OUT/swipes.log"
  else
    $DBG swipe 800 600 800 1800 1000 >> "$OUT/swipes.log" 2>&1 || echo "swipe $i failed" >> "$OUT/swipes.log"
  fi
done
echo "Swipes completed: $(wc -l < "$OUT/swipes.log") lines"
sleep 2
$DBG klog > "$OUT/klog_touch_stress.txt" 2>&1 || true

echo "=== 6. UI touch response: open-app Preferences -> tap -> screenshot ==="
$DBG open-app com.apple.Preferences > "$OUT/open_prefs.txt" 2>&1 || true
sleep 2
$DBG tap 400 400 50 > "$OUT/prefs_tap.txt" 2>&1 || true
sleep 1
$DBG screenshot --scale 2 -o "$OUT/settings_tap.png" > "$OUT/screenshot_cmd.txt" 2>&1 || true
ls -la "$OUT/settings_tap.png" 2>&1 || true
$DBG klog > "$OUT/klog_final.txt" 2>&1 || true

echo "=== 7. Reboot to fastboot ==="
$DBG reboot > "$OUT/reboot.txt" 2>&1 || true
for i in $(seq 1 25); do
  if fastboot devices | grep -q "551038f4"; then
    echo "Returned to fastboot cleanly!"
    fastboot devices
    break
  fi
  sleep 2
done

echo "=== TOUCH STRESS RUN COMPLETE ==="
