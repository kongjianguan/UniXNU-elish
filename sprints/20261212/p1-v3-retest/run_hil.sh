#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT_DIR="sprints/20261212/p1-v3-retest"
mkdir -p "$OUT_DIR"
DBG="python3 sprints/20261130/hil-run27-hotdebug-gfx/elish_dbg.py --tcp 192.168.1.92:4822"
LOGGER_PID=""

cleanup() {
    if [ -n "$LOGGER_PID" ]; then
        kill "$LOGGER_PID" 2>/dev/null || true
        wait "$LOGGER_PID" 2>/dev/null || true
    fi
    rmdir /tmp/elish-board.lock 2>/dev/null || true
}
trap cleanup EXIT

# 1. Acquire atomic lock
if ! mkdir /tmp/elish-board.lock 2>/dev/null; then
    echo "ERROR: /tmp/elish-board.lock already exists"
    exit 1
fi
echo "[1] Acquired /tmp/elish-board.lock"

# 2. Wait up to 120s until fastboot devices shows 551038f4
echo "[2] Waiting for fastboot device 551038f4..."
FOUND=0
for i in $(seq 1 60); do
    if fastboot devices | grep -q "551038f4"; then
        FOUND=1
        break
    fi
    sleep 2
done
if [ "$FOUND" -ne 1 ]; then
    echo "ERROR: 551038f4 not found in fastboot devices within 120s"
    exit 1
fi

echo "[2] Booting .local/images/p1-all-v3/p1-all-v3-debug-hil.img..."
fastboot -s 551038f4 boot .local/images/p1-all-v3/p1-all-v3-debug-hil.img

# 3. Start read-only Python termios logger on /dev/cu.usbmodem*
python3 - << 'PYEOF' &
import glob, os, select, sys, termios, time

log_path = "sprints/20261212/p1-v3-retest/console.log"
dev = None
for _ in range(120):
    matches = sorted(glob.glob("/dev/cu.usbmodem*"))
    if matches:
        dev = matches[0]
        break
    time.sleep(0.5)

if not dev:
    with open(log_path, "a") as f:
        f.write("[logger] No /dev/cu.usbmodem* found within 60s\n")
    sys.exit(0)

with open(log_path, "wb", buffering=0) as logf:
    logf.write(f"[logger] Attached read-only to {dev}\n".encode())
    try:
        fd = os.open(dev, os.O_RDONLY | os.O_NOCTTY | os.O_NONBLOCK)
        try:
            attrs = termios.tcgetattr(fd)
            attrs[0] &= ~(termios.IGNBRK | termios.BRKINT | termios.PARMRK | termios.ISTRIP | termios.INLCR | termios.IGNCR | termios.ICRNL | termios.IXON)
            attrs[1] &= ~termios.OPOST
            attrs[2] &= ~(termios.CSIZE | termios.PARENB)
            attrs[2] |= termios.CS8 | termios.CREAD | termios.CLOCAL
            attrs[3] &= ~(termios.ECHO | termios.ECHONL | termios.ICANON | termios.ISIG | termios.IEXTEN)
            attrs[6][termios.VMIN] = 1
            attrs[6][termios.VTIME] = 0
            termios.tcsetattr(fd, termios.TCSANOW, attrs)
        except Exception as e:
            logf.write(f"[logger] termios warning: {e}\n".encode())
        while True:
            r, _, _ = select.select([fd], [], [], 0.5)
            if fd in r:
                try:
                    data = os.read(fd, 4096)
                    if not data:
                        time.sleep(0.1)
                        continue
                    logf.write(data)
                except BlockingIOError:
                    pass
                except OSError as e:
                    logf.write(f"\n[logger] read error: {e}\n".encode())
                    break
    except Exception as e:
        logf.write(f"[logger] open error: {e}\n".encode())
PYEOF
LOGGER_PID=$!
echo "[3] Started console logger PID=$LOGGER_PID"

# Wait for TCP ping
echo "[3] Waiting for elish_dbg.py TCP ping (192.168.1.92:4822)..."
PING_OK=0
for i in $(seq 1 60); do
    if $DBG ping > "$OUT_DIR/ping_boot.txt" 2>&1; then
        PING_OK=1
        echo "[3] TCP ping succeeded on attempt $i"
        cat "$OUT_DIR/ping_boot.txt"
        break
    fi
    sleep 2
done
if [ "$PING_OK" -ne 1 ]; then
    echo "ERROR: TCP ping failed after 120s"
    cat "$OUT_DIR/ping_boot.txt" || true
    exit 1
fi

# 4a. Capture klog_baseline.txt
echo "[4a] Capturing klog_baseline.txt..."
$DBG klog > "$OUT_DIR/klog_baseline.txt" 2>&1

# 4b. open-app com.apple.Music, sleep 4s, capture klog_audio.txt
echo "[4b] Running open-app com.apple.Music..."
$DBG open-app com.apple.Music > "$OUT_DIR/open_music.txt" 2>&1
sleep 4
echo "[4b] Capturing klog_audio.txt..."
$DBG klog > "$OUT_DIR/klog_audio.txt" 2>&1

# 4c. Sleep/wake cycle 1
echo "[4c] Testing sleep/wake cycle 1..."
{
    echo "=== key power 100 (sleep) ==="
    $DBG key power 100
    sleep 5
    echo "=== key power 100 (wake) ==="
    $DBG key power 100
    sleep 3
    echo "=== ping after cycle 1 ==="
    $DBG ping
    echo "=== ifconfig after cycle 1 ==="
    $DBG ifconfig
} > "$OUT_DIR/sleep_cycle1.txt" 2>&1

if grep -q "adrenoprobed" "$OUT_DIR/sleep_cycle1.txt" && $DBG ping > /dev/null 2>&1; then
    echo "[4c] Cycle 1 responsive! Running 4 more cycles (total 5x)..."
    {
        for c in 2 3 4 5; do
            echo "=== Cycle $c: key power 100 (sleep) ==="
            $DBG key power 100
            sleep 5
            echo "=== Cycle $c: key power 100 (wake) ==="
            $DBG key power 100
            sleep 3
        done
        echo "=== ping after 5 cycles ==="
        $DBG ping
        echo "=== ifconfig after 5 cycles ==="
        $DBG ifconfig
    } > "$OUT_DIR/sleep_cycle5.txt" 2>&1
    echo "[4c] Capturing klog_after_sleep.txt..."
    $DBG klog > "$OUT_DIR/klog_after_sleep.txt" 2>&1
else
    echo "[4c] WARNING: Cycle 1 did not stay responsive; skipping cycles 2-5"
    $DBG klog > "$OUT_DIR/klog_after_sleep.txt" 2>&1 || true
fi

# 5. Reboot cleanly to fastboot
echo "[5] Rebooting tablet cleanly to fastboot..."
$DBG reboot > "$OUT_DIR/reboot.txt" 2>&1 || true
sleep 5
echo "[5] Fastboot devices after reboot:"
fastboot devices || true
echo "[DONE]"
