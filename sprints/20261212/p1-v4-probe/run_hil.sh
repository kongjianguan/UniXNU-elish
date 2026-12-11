#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p1-v4-probe"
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

echo "=== 1. Check fastboot ==="
FB_FOUND=0
for i in $(seq 1 30); do
  if fastboot devices | grep -q "551038f4"; then
    FB_FOUND=1
    break
  fi
  sleep 2
done

if [ "$FB_FOUND" -ne 1 ]; then
  echo "ERROR: 551038f4 not in fastboot after 60s"
  echo "fastboot devices:"
  fastboot devices || true
  echo "usbmodem:"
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

echo "=== 5A. Baseline & ALS ==="
$DBG ifconfig > "$OUT/ifconfig.txt" 2>&1 || true
$DBG ioreg ElishAmbientLight > "$OUT/als.txt" 2>&1 || true
$DBG klog > "$OUT/klog_baseline.txt" 2>&1 || true
echo "Step A done"

echo "=== 5B. P1-TOUCH-120HZ & tap/swipe ==="
$DBG tap 800 1280 50 > "$OUT/tap.txt" 2>&1 || true
$DBG swipe 800 1800 800 600 300 > "$OUT/swipe.txt" 2>&1 || true
sleep 3
$DBG ping > "$OUT/touch_ping.txt" 2>&1 || true
echo "Touch ping: $(cat "$OUT/touch_ping.txt")"
$DBG klog > "$OUT/klog_touch.txt" 2>&1 || true
echo "Step B done"

echo "=== 5C. P1-AUDIO-V3 ==="
$DBG open-app com.apple.Music > "$OUT/open_music.txt" 2>&1 || true
sleep 4
$DBG klog > "$OUT/klog_audio.txt" 2>&1 || true
echo "Step C done"

echo "=== 5D. P1-SLEEP-ALS (1x -> 5x) ==="
$DBG key power 100 > "$OUT/sleep1_key1.txt" 2>&1 || true
sleep 5
$DBG key power 100 > "$OUT/sleep1_key2.txt" 2>&1 || true
sleep 3

C1_OK=0
{
  echo "--- Cycle 1 ping ---"
  for r in 1 2 3 4 5; do
    if $DBG ping; then
      C1_OK=1
      break
    fi
    sleep 2
  done
  echo "--- Cycle 1 ifconfig ---"
  $DBG ifconfig || true
} > "$OUT/sleep_cycle1.txt" 2>&1

if [ "$C1_OK" -eq 1 ]; then
  echo "Cycle 1 recovered! Running cycles 2..5"
  for c in 2 3 4 5; do
    echo "Cycle $c..."
    $DBG key power 100 >/dev/null 2>&1 || true
    sleep 5
    $DBG key power 100 >/dev/null 2>&1 || true
    sleep 3
  done
  {
    echo "--- Cycle 5 ping ---"
    for r in 1 2 3 4 5; do
      if $DBG ping; then
        break
      fi
      sleep 2
    done
    echo "--- Cycle 5 ifconfig ---"
    $DBG ifconfig || true
  } > "$OUT/sleep_cycle5.txt" 2>&1
  $DBG klog > "$OUT/klog_after_sleep.txt" 2>&1 || true
  echo "Step D 5x done"
else
  echo "Cycle 1 did NOT recover"
  $DBG klog > "$OUT/klog_after_sleep.txt" 2>&1 || true
fi

echo "=== 6. Reboot to fastboot ==="
$DBG reboot > "$OUT/reboot.txt" 2>&1 || true
for i in $(seq 1 20); do
  if fastboot devices | grep -q "551038f4"; then
    echo "Returned to fastboot cleanly!"
    fastboot devices
    break
  fi
  sleep 2
done

echo "=== HIL RUN COMPLETE ==="
