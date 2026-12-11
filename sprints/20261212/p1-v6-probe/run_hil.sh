#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p1-v6-probe"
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
  exit 1
fi
fastboot devices

echo "=== 2. Boot p1-all-v6-debug-hil.img ==="
fastboot -s 551038f4 boot .local/images/p1-all-v6/p1-all-v6-debug-hil.img

echo "=== 3. Start termios logger ==="
: > "$OUT/console.log"
python3 "$OUT/termios_logger.py" "$OUT/console.log" &
LOGGER_PID=$!

echo "=== 4. Wait for 192.168.1.92:4822 TCP ping ==="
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

echo "=== 5. ifconfig ==="
$DBG ifconfig > "$OUT/ifconfig.txt" 2>&1 || true

echo "=== 6. Music + klog ==="
$DBG open-app com.apple.Music > "$OUT/open_music.txt" 2>&1 || true
sleep 6
$DBG klog > "$OUT/klog_audio.txt" 2>&1 || true

echo "=== 7. Preferences + tap 400 400 50 ==="
$DBG open-app com.apple.Preferences > "$OUT/open_prefs.txt" 2>&1 || true
sleep 2
$DBG tap 400 400 50 > "$OUT/tap_prefs.txt" 2>&1 || true
sleep 3

echo "=== 8. Reboot to fastboot (wait up to 60s) ==="
$DBG reboot > "$OUT/reboot.txt" 2>&1 || true
REBOOT_FB=0
for i in $(seq 1 30); do
  if fastboot devices | grep -q "551038f4"; then
    REBOOT_FB=1
    echo "Returned to fastboot cleanly at attempt $i!"
    fastboot devices
    break
  fi
  sleep 2
done
if [ "$REBOOT_FB" -ne 1 ]; then
  echo "WARNING: 551038f4 did not return to fastboot within 60s"
  fastboot devices || true
fi

echo "=== HIL RUN COMPLETE ==="
