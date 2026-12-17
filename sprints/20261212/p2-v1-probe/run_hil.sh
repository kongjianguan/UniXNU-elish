#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p2-v1-probe"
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
  echo "--- fastboot devices ---"
  fastboot devices || true
  echo "--- /dev/cu.usbmodem* ---"
  ls -l /dev/cu.usbmodem* 2>&1 || true
  echo "--- ioreg USB ---"
  ioreg -p IOUSB -l | grep -E "551038f4|Qualcomm|Xiaomi|elish|Fastboot|Android|USB Serial" || true
  exit 0
fi
fastboot devices

echo "=== 2. Boot p2-v1-debug-hil.img ==="
fastboot -s 551038f4 boot .local/images/p2-v1/p2-v1-debug-hil.img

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

echo "=== 5. Open Preferences & Drive 25x alternating swipes ==="
$DBG open-app com.apple.Preferences > "$OUT/open_prefs.txt" 2>&1 || true
sleep 2

: > "$OUT/swipes.txt"
for i in $(seq 1 25); do
  if [ $((i % 2)) -eq 1 ]; then
    $DBG swipe 800 1800 800 600 800 >> "$OUT/swipes.txt" 2>&1 || true
  else
    $DBG swipe 800 600 800 1800 800 >> "$OUT/swipes.txt" 2>&1 || true
  fi
  sleep 0.2
done

echo "=== 6. Screenshot --scale 2 ==="
$DBG screenshot --scale 2 -o "$OUT/prefs_scroll.png" > "$OUT/screenshot.txt" 2>&1 || true
ls -la "$OUT/prefs_scroll.png" 2>&1 || true

if [ -f "$OUT/prefs_scroll.png" ]; then
  magick identify "$OUT/prefs_scroll.png"
  magick "$OUT/prefs_scroll.png" -depth 8 rgb:- | python3 -c '
import sys
data = sys.stdin.buffer.read()
total = len(data) // 3
non_black = sum(1 for i in range(0, len(data), 3) if data[i] or data[i+1] or data[i+2])
pct = (non_black * 100.0 / total) if total else 0.0
print(f"non_black_pixels={non_black}/{total} ({pct:.2f}%)")
' > "$OUT/pixel_stats.txt"
  cat "$OUT/pixel_stats.txt"
fi

echo "=== 7. Extract [c3-display-pace], [c3-display], [c3-gui], [c3-gpu-fault], SMMU from console.log ==="
sleep 2
grep -E "\[c3-display-pace\]|\[c3-display\]|\[c3-gui\]|\[c3-gpu-fault\]|SMMU" "$OUT/console.log" > "$OUT/c3_metrics.txt" 2>&1 || true
echo "Matched lines: $(wc -l < "$OUT/c3_metrics.txt")"
cat "$OUT/c3_metrics.txt"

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
