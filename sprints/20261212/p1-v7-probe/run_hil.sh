#!/usr/bin/env bash
set -uo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT="sprints/20261212/p1-v7-probe"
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
  ls -l /dev/cu.usbmodem* 2>&1 || true
  ioreg -p IOUSB -l | grep -E "551038f4|Qualcomm|Xiaomi|elish|Fastboot" || true
  exit 1
fi
fastboot devices

echo "=== 2. Boot p1-all-v7-debug-hil.img ==="
fastboot -s 551038f4 boot .local/images/p1-all-v7/p1-all-v7-debug-hil.img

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

echo "=== 7. Check console.log for mic initialization ==="
if grep -qE "in_channels|WCD938x" "$OUT/console.log" 2>/dev/null; then
  echo "Mic/WCD938x detected in console.log; running ps and VoiceMemos..."
  $DBG ps > "$OUT/ps.txt" 2>&1 || true
  $DBG open-app com.apple.VoiceMemos > "$OUT/open_voicememos.txt" 2>&1 || true
  sleep 5
  $DBG klog > "$OUT/klog_voicememos.txt" 2>&1 || true
else
  echo "No in_channels/WCD938x match in console.log yet; still checking ps..."
  $DBG ps > "$OUT/ps.txt" 2>&1 || true
fi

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
