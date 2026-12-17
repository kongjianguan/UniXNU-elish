#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p2-v3-fling"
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

echo "=== 1. Check fastboot devices for 551038f4 ==="
FB_FOUND=0
if fastboot devices | grep -q "551038f4"; then
  FB_FOUND=1
else
  echo "Not in fastboot; checking 192.168.1.92:4822 ping..."
  if $DBG ping > "$OUT/pre_reboot_ping.txt" 2>&1; then
    echo "Board alive: $(cat "$OUT/pre_reboot_ping.txt"); sending reboot..."
    $DBG reboot > "$OUT/pre_reboot.txt" 2>&1 || true
    for i in $(seq 1 30); do
      if fastboot devices | grep -q "551038f4"; then
        FB_FOUND=1
        break
      fi
      sleep 2
    done
  fi
fi

if [ "$FB_FOUND" -ne 1 ]; then
  echo "ERROR: 551038f4 not in fastboot"
  fastboot devices || true
  ls -l /dev/cu.usbmodem* 2>&1 || true
  exit 1
fi
fastboot devices

echo "=== 2. Boot p2-v3-debug-hil.img ==="
fastboot -s 551038f4 boot .local/images/p2-v3/p2-v3-debug-hil.img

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

echo "=== 5. Open Preferences & Drive 25 rapid fast-fling swipes (dur_ms=100, pause=0.35s) ==="
$DBG open-app com.apple.Preferences > "$OUT/open_prefs.txt" 2>&1 || true
sleep 1.5

: > "$OUT/swipes.txt"
for i in $(seq 1 25); do
  if [ $((i % 2)) -eq 1 ]; then
    $DBG swipe 800 1900 800 400 100 >> "$OUT/swipes.txt" 2>&1 || true
  else
    $DBG swipe 800 400 800 1900 100 >> "$OUT/swipes.txt" 2>&1 || true
  fi
  sleep 0.35
done

echo "=== 6. Screenshot --scale 2 ==="
$DBG screenshot --scale 2 -o "$OUT/prefs_fling.png" > "$OUT/screenshot.txt" 2>&1 || true
ls -la "$OUT/prefs_fling.png" 2>&1 || true

if [ -f "$OUT/prefs_fling.png" ]; then
  magick identify "$OUT/prefs_fling.png"
  magick "$OUT/prefs_fling.png" -depth 8 rgb:- | python3 -c '
import sys
data = sys.stdin.buffer.read()
total = len(data) // 3
non_black = sum(1 for i in range(0, len(data), 3) if data[i] or data[i+1] or data[i+2])
pct = (non_black * 100.0 / total) if total else 0.0
print(f"non_black_pixels={non_black}/{total} ({pct:.2f}%)")
' > "$OUT/pixel_stats.txt"
  cat "$OUT/pixel_stats.txt"
fi

echo "=== 7. Wait 3s & extract metrics from console.log ==="
sleep 3
grep -E "\[c3-display-pace\]|\[c3-display-pace-burst\]|\[c3-display\]|\[c3-gui\]|\[c3-gpu-diag\]|\[c3-gpu-fault\]|SMMU" "$OUT/console.log" > "$OUT/c3_metrics.txt" 2>&1 || true
echo "Matched lines: $(wc -l < "$OUT/c3_metrics.txt")"
echo "--- [c3-display-pace-burst] ---"
grep "\[c3-display-pace-burst\]" "$OUT/c3_metrics.txt" || echo "(none)"
echo "--- [c3-display-pace] (last 12) ---"
grep "\[c3-display-pace\]" "$OUT/c3_metrics.txt" | tail -n 12 || echo "(none)"
echo "--- [c3-display] / [c3-gui] (last 6) ---"
grep -E "\[c3-display\]|\[c3-gui\]" "$OUT/c3_metrics.txt" | tail -n 6 || echo "(none)"
echo "--- [c3-gpu-diag] (last 5) ---"
grep "\[c3-gpu-diag\]" "$OUT/c3_metrics.txt" | tail -n 5 || echo "(none)"
echo "--- [c3-gpu-fault] (last 5) ---"
grep "\[c3-gpu-fault\]" "$OUT/c3_metrics.txt" | tail -n 5 || echo "(none)"
echo "--- SMMU ---"
grep "SMMU" "$OUT/c3_metrics.txt" || echo "(none)"

echo "=== HIL RUN COMPLETE ==="
