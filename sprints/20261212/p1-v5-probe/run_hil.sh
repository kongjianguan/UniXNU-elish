#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p1-v5-probe"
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

echo "=== 1. Wait up to 90s for fastboot 551038f4 ==="
FB_FOUND=0
for i in $(seq 1 45); do
  if fastboot devices | grep -q "551038f4"; then
    FB_FOUND=1
    break
  fi
  sleep 2
done

if [ "$FB_FOUND" -ne 1 ]; then
  echo "ERROR: 551038f4 not in fastboot after 90s"
  fastboot devices || true
  ls -la /dev/cu.usbmodem* 2>&1 || true
  exit 1
fi
fastboot devices

echo "=== 2. Boot p1-all-v5-debug-hil.img ==="
fastboot -s 551038f4 boot .local/images/p1-all-v5/p1-all-v5-debug-hil.img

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

echo "=== Step A: P1-AUDIO-V3 + T970Adsp + T970Sensors + ALS Baseline ==="
$DBG ifconfig > "$OUT/ifconfig.txt" 2>&1 || true
$DBG ioreg ElishAmbientLight > "$OUT/als.txt" 2>&1 || true
$DBG open-app com.apple.Music > "$OUT/open_music.txt" 2>&1 || true
sleep 5
$DBG klog > "$OUT/klog_audio.txt" 2>&1 || true
echo "Step A done"

echo "=== Step B: P1-TOUCH-120HZ (>= 1000 frames) ==="
: > "$OUT/swipes.log"
for i in $(seq 1 20); do
  $DBG swipe 800 1800 800 600 1000 >> "$OUT/swipes.log" 2>&1 || true
  $DBG swipe 800 600 800 1800 1000 >> "$OUT/swipes.log" 2>&1 || true
done
$DBG tap 800 1280 50 > "$OUT/tap.txt" 2>&1 || true
$DBG ping > "$OUT/touch_ping.txt" 2>&1 || true
echo "Touch ping: $(cat "$OUT/touch_ping.txt")"
$DBG klog > "$OUT/klog_touch.txt" 2>&1 || true
echo "Step B done"

echo "=== Step C: P1-SLEEP-ALS (5x Sleep/Wake) ==="
: > "$OUT/sleep_5x.txt"
for c in 1 2 3 4 5; do
  echo "=== Cycle $c ===" >> "$OUT/sleep_5x.txt"
  $DBG key power 100 >> "$OUT/sleep_5x.txt" 2>&1 || true
  sleep 3
  $DBG key power 100 >> "$OUT/sleep_5x.txt" 2>&1 || true
  sleep 2
  if [ "$c" -eq 1 ] || [ "$c" -eq 5 ]; then
    echo "--- Cycle $c ping ---" >> "$OUT/sleep_5x.txt"
    for r in 1 2 3 4 5; do
      if $DBG ping >> "$OUT/sleep_5x.txt" 2>&1; then
        break
      fi
      sleep 2
    done
    echo "--- Cycle $c ifconfig ---" >> "$OUT/sleep_5x.txt"
    $DBG ifconfig >> "$OUT/sleep_5x.txt" 2>&1 || true
  fi
done
$DBG klog > "$OUT/klog_after_sleep.txt" 2>&1 || true
echo "Step C done"

echo "=== Step D: Clean reboot ==="
$DBG reboot > "$OUT/reboot.txt" 2>&1 || true
FB_RET=0
for i in $(seq 1 30); do
  if fastboot devices | grep -q "551038f4"; then
    FB_RET=1
    echo "Returned to fastboot cleanly!"
    fastboot devices
    break
  fi
  sleep 2
done
if [ "$FB_RET" -ne 1 ]; then
  echo "WARNING: 551038f4 not seen in fastboot after 60s"
fi

echo "=== HIL RUN COMPLETE ==="
