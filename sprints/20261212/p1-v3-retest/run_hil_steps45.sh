#!/usr/bin/env bash
set -euo pipefail
export PATH="/opt/homebrew/bin:$PATH"
cd /Users/he/workspace/git_repo/UniXNU-elish

OUT_DIR="sprints/20261212/p1-v3-retest"
DBG="python3 $OUT_DIR/dbg_wrap.py --tcp 192.168.1.92:4822"
LOGGER_PID=""

cleanup() {
    if [ -n "$LOGGER_PID" ]; then
        kill "$LOGGER_PID" 2>/dev/null || true
        wait "$LOGGER_PID" 2>/dev/null || true
    fi
    rmdir /tmp/elish-board.lock 2>/dev/null || true
}
trap cleanup EXIT

if ! mkdir /tmp/elish-board.lock 2>/dev/null; then
    echo "ERROR: /tmp/elish-board.lock already exists"
    exit 1
fi
echo "[1] Acquired /tmp/elish-board.lock"

# Re-attach read-only Python termios logger in append mode
python3 - << 'PYEOF' &
import glob, os, select, sys, termios, time

log_path = "sprints/20261212/p1-v3-retest/console.log"
matches = sorted(glob.glob("/dev/cu.usbmodem*"))
if not matches:
    sys.exit(0)
dev = matches[0]
with open(log_path, "ab", buffering=0) as logf:
    logf.write(f"\n[logger] Re-attached read-only to {dev}\n".encode())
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
                except OSError:
                    break
    except Exception:
        pass
PYEOF
LOGGER_PID=$!

echo "[4a] Capturing klog_baseline.txt..."
$DBG klog > "$OUT_DIR/klog_baseline.txt" 2>&1
echo "[4a] klog_baseline.txt lines: $(wc -l < "$OUT_DIR/klog_baseline.txt")"

echo "[4b] Running open-app com.apple.Music..."
$DBG open-app com.apple.Music > "$OUT_DIR/open_music.txt" 2>&1
cat "$OUT_DIR/open_music.txt"
sleep 4
echo "[4b] Capturing klog_audio.txt..."
$DBG klog > "$OUT_DIR/klog_audio.txt" 2>&1
echo "[4b] klog_audio.txt lines: $(wc -l < "$OUT_DIR/klog_audio.txt")"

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

if grep -q "pong pid=" "$OUT_DIR/sleep_cycle1.txt" && $DBG ping > /dev/null 2>&1; then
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

echo "[5] Rebooting tablet cleanly to fastboot..."
$DBG reboot > "$OUT_DIR/reboot.txt" 2>&1 || true
sleep 5
echo "[5] Fastboot devices after reboot:"
fastboot devices || true
echo "[DONE]"
