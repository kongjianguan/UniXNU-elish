#!/usr/bin/env bash
# Ultra-compact, read-only ground-truth status probe for UniXNU Elish.
# Modes:
#   default      : 6-line compact key=value summary (~65 tokens)
#   --hook-agy   : Antigravity PreInvocation/PostInvocation hook JSON
#                  - PreInvocation: probes only on invocationNum==1 (early-exits {} in 0ms otherwise)
#                  - PostInvocation: 15s debounce against last probe (early-exits {} in 0ms otherwise)
#   --hook-codex : Codex SessionStart/UserPromptSubmit/PostToolUse hook JSON
#                  - PostToolUse: 15s debounce against last probe (early-exits {} in 0ms otherwise)
#                  - Output: {"hookSpecificOutput":{"hookEventName":"...","additionalContext":"..."}} or {}
#   Shared hook behavior:
#                  - First turn / post-compaction: injects full 6-line [ELISH_STATE] (~65 tokens)
#                  - State changed: injects 1-line [ELISH_DELTA] (~15-25 tokens)
#                  - State unchanged: injects {} (0 tokens)
#   --json       : compact JSON object
#   --disk-json  : 只计量磁盘，跳过设备探测、HIL、状态缓存和临时文件
set -u

MODE="text"
HOOK_PAYLOAD=""
FROM_JSON=""
RECOVER_HIL_RUN=""
GATE_FLAGS=()
SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)" || exit 2
source "$SCRIPT_DIR/wsl/host.sh" || exit 2
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)" || exit 2
usage() {
    printf 'Usage: %s [--hook-agy|--hook-codex|--json|--disk-json|--gate [--require-clean-hil [--recover-hil-run run]] [--allow-offline] [--from-json path]]\n' "$0" >&2
    exit 2
}
case "${1:-}" in
    "" ) MODE="text" ;;
    --hook-agy ) MODE="hook-agy"; HOOK_PAYLOAD="$(cat || true)" ;;
    --hook-codex ) MODE="hook-codex"; HOOK_PAYLOAD="$(cat || true)" ;;
    --json ) MODE="json" ;;
    --disk-json ) MODE="disk" ;;
    --gate ) MODE="gate" ;;
    * ) usage ;;
esac
if [ "$MODE" = "gate" ]; then
    shift
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --require-clean-hil|--allow-offline ) GATE_FLAGS+=("$1") ;;
            --recover-hil-run )
                [ "$#" -ge 2 ] && [ -z "$RECOVER_HIL_RUN" ] && [[ "$2" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || usage
                RECOVER_HIL_RUN="$2"
                shift ;;
            --from-json )
                [ "$#" -ge 2 ] && [ -n "$2" ] && [ -z "$FROM_JSON" ] || usage
                FROM_JSON="$2"
                shift ;;
            * ) usage ;;
        esac
        shift
    done
    if [ -n "$RECOVER_HIL_RUN" ]; then
        [[ " ${GATE_FLAGS[*]} " == *' --require-clean-hil '* ]] && [ -z "$FROM_JSON" ] || usage
    fi
    if [ -n "$FROM_JSON" ]; then
        exec python3 "$SCRIPT_DIR/elish_status_gate.py" "${GATE_FLAGS[@]+"${GATE_FLAGS[@]}"}" -- "$FROM_JSON"
    fi
else
    [ "$#" -le 1 ] || usage
fi

WIN_HOST="${ELISH_WIN_HOST:-Laptop-Misaka}"
DEV_SERIAL="551038f4"
TABLET_IP="${ELISH_TABLET_IP:-192.168.1.92}"
STATE_DIR="${ELISH_HOOK_STATE_DIR:-$REPO_ROOT/.local/elish-hook-state}"
DEBOUNCE_SEC="${ELISH_POST_DEBOUNCE_SEC:-15}"
QUOTA_TTL_SEC="${ELISH_QUOTA_TTL_SEC:-60}"
if [ "$MODE" = "gate" ] || [ "$MODE" = "json" ] || [ "$MODE" = "disk" ]; then
    QUOTA_TTL_SEC=0
fi

# Fast-path early exit BEFORE any SSH/disk probe in hook modes, plus quota TTL check
PRECHECK_OUT=$(PYTHONPATH="$SCRIPT_DIR" python3 -B - "$MODE" "$HOOK_PAYLOAD" "$STATE_DIR" "$DEBOUNCE_SEC" "$QUOTA_TTL_SEC" <<'PY'
import json, os, re, sys, time
from elish_status_gate import HIGH_WATER

mode, raw, state_dir, debounce_s, quota_ttl_s = (
    sys.argv[1], sys.argv[2], sys.argv[3], float(sys.argv[4]), float(sys.argv[5])
)

if mode in ("hook-agy", "hook-codex"):
    try:
        ev = json.loads(raw) if raw.strip() else {}
    except Exception:
        ev = {}

    if mode == "hook-agy":
        event = ev.get("hookEventName", "")
        conv = re.sub(r"[^A-Za-z0-9_.-]", "_", str(ev.get("conversationId") or "default"))
        inv_num = ev.get("invocationNum")
        if event == "PreInvocation" and isinstance(inv_num, int) and inv_num > 1:
            print("SKIP")
            sys.exit(0)
        if event == "PostInvocation":
            cache_path = os.path.join(state_dir, f"{conv}.json")
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    prev = json.load(f)
                if time.time() - float(prev.get("last_probe_ts", 0)) < debounce_s:
                    print("SKIP")
                    sys.exit(0)
            except Exception:
                pass
    else:
        event = ev.get("hook_event_name", "")
        sess = re.sub(r"[^A-Za-z0-9_.-]", "_", str(ev.get("session_id") or "default"))
        if event == "PostToolUse":
            cache_path = os.path.join(state_dir, f"codex-{sess}.json")
            try:
                with open(cache_path, "r", encoding="utf-8") as f:
                    prev = json.load(f)
                if time.time() - float(prev.get("last_probe_ts", 0)) < debounce_s:
                    print("SKIP")
                    sys.exit(0)
            except Exception:
                pass

now = time.time()
qcache = {}
qpath = os.path.join(state_dir, "quota-cache.json")
if quota_ttl_s > 0:
    try:
        with open(qpath, "r", encoding="utf-8") as f:
            qcache = json.load(f)
    except Exception:
        qcache = {}

def need_refresh(key, scale, quota):
    if quota_ttl_s <= 0:
        return 1
    entry = qcache.get(key)
    if not isinstance(entry, dict):
        return 1
    try:
        val = int(entry.get("val", 0))
        ts = float(entry.get("ts", 0))
    except Exception:
        return 1
    if val <= 0 or (now - ts) >= quota_ttl_s:
        return 1
    # Refresh immediately whenever cached usage is at or above warn threshold
    if val * scale >= HIGH_WATER[quota]:
        return 1
    return 0

need_mac = need_refresh("mac_kb", 1024, "mac")
need_wsl = need_refresh("wsl_build_bytes", 1, "wsl_build")
need_vhdx = need_refresh("vhdx_bytes", 1, "vhdx")
print(f"RUN {need_mac} {need_wsl} {need_vhdx}")
PY
)

if [ "$PRECHECK_OUT" = "SKIP" ]; then
    printf '{}\n'
    exit 0
fi

read -r _ACT NEED_MAC_KB NEED_WSL_BUILD NEED_VHDX <<EOF
$PRECHECK_OUT
EOF
NEED_MAC_KB="${NEED_MAC_KB:-1}"
NEED_WSL_BUILD="${NEED_WSL_BUILD:-1}"
NEED_VHDX="${NEED_VHDX:-1}"

probe_remote() {
    PS_ENC=$(python3 - "$NEED_VHDX" "$NEED_WSL_BUILD" "$MODE" "$ELISH_LOCAL_WSL" <<'PY'
import base64, sys

probe_vhdx = "$true" if sys.argv[1] == "1" else "$false"
probe_wsl_build = "1" if sys.argv[2] == "1" else "0"

ps = f'''
$ErrorActionPreference = 'SilentlyContinue'
$probeVhdx = {probe_vhdx}
$diskOnly = {"$true" if sys.argv[3] == "disk" else "$false"}
Write-Output 'WIN_SSH=ok'
if (-not $diskOnly) {{
$fb = (Get-Command fastboot | Select-Object -ExpandProperty Source)
if (-not $fb) {{
  foreach ($p in @('D:\\devv\\platform-tools-latest-windows\\platform-tools\\fastboot.exe','C:\\platform-tools\\fastboot.exe','D:\\platform-tools\\fastboot.exe',"$env:LOCALAPPDATA\\Android\\Sdk\\platform-tools\\fastboot.exe")) {{
    if (Test-Path $p) {{ $fb = $p; break }}
  }}
}}
if ($fb) {{
  $hit = (& $fb devices) | Where-Object {{ $_ -match '^551038f4\\s+' }}
  if ($hit) {{ Write-Output 'WIN_FB=fastboot' }} else {{ Write-Output 'WIN_FB=none' }}
}} else {{
  Write-Output 'WIN_FB=nobin'
}}
$sc = Get-ItemProperty 'HKLM:\\HARDWARE\\DEVICEMAP\\SERIALCOMM'
$usbCom = @()
if ($sc) {{
  $usbCom = @($sc.PSObject.Properties | Where-Object {{ $_.Name -like '*USBSER*' }} | ForEach-Object {{ $_.Value }})
}}
if ($usbCom.Count -gt 0) {{ Write-Output ('WIN_CDC=' + ($usbCom -join ',')) }} else {{ Write-Output 'WIN_CDC=none' }}
}}
if ($probeVhdx) {{
  if (-not ('ElishDiskUtil' -as [type])) {{
    Add-Type -TypeDefinition 'using System; using System.Runtime.InteropServices; public class ElishDiskUtil {{ [DllImport("kernel32.dll", SetLastError=true, CharSet=CharSet.Unicode)] public static extern uint GetCompressedFileSizeW(string lpFileName, out uint lpFileSizeHigh); }}'
  }}
  $vhdxBytes = 0
  $hostFree = [int64]::MaxValue
  Get-ChildItem 'HKCU:\\Software\\Microsoft\\Windows\\CurrentVersion\\Lxss' | ForEach-Object {{
    $p = Get-ItemProperty $_.PSPath
    $bp = ($p.BasePath -replace '^\\\\\\\\\\?\\\\', '')
    $v = Join-Path $bp 'ext4.vhdx'
    if (Test-Path $v) {{
      if ($diskOnly) {{
        $volume = [System.IO.Path]::GetPathRoot($v)
        $free = [System.IO.DriveInfo]::new($volume).AvailableFreeSpace
        if ($free -lt $hostFree) {{ $hostFree = [int64]$free }}
      }}
      [uint32]$hi = 0
      $lo = [ElishDiskUtil]::GetCompressedFileSizeW($v, [ref]$hi)
      if ($lo -eq [uint32]::MaxValue -and [Runtime.InteropServices.Marshal]::GetLastWin32Error() -ne 0) {{
        return
      }}
      $b = ([uint64]$hi -shl 32) -bor $lo
      if ($b -gt $vhdxBytes) {{ $vhdxBytes = $b }}
    }}
  }}
  Write-Output "VHDX_BYTES=$vhdxBytes"
  if ($diskOnly -and $hostFree -ne [int64]::MaxValue) {{ Write-Output "HOST_FREE_BYTES=$hostFree" }}
}}
if (-not $diskOnly) {{
try {{
  $imgs = @()
  $staging = 'C:\\hil-staging'
  $runs = 'C:\\hil-runs'
  $ownerPresent = $false
  $owner = ''
  $ownerAttempt = ''
  $ownerPhase = ''
  $ownedImage = ''
  $imageIdentityPattern = '^[0-9a-f]{{8}}:[0-9a-f]{{16}}\\z'
  foreach ($root in @($staging, $runs)) {{
    if ((Test-Path -LiteralPath $root -ErrorAction Stop) -and
        ((Get-Item -LiteralPath $root -Force -ErrorAction Stop).Attributes -band [IO.FileAttributes]::ReparsePoint)) {{
      throw 'HIL root is a reparse point'
    }}
  }}
  if (Test-Path -LiteralPath $staging -ErrorAction Stop) {{
    $imgs = @(Get-ChildItem -LiteralPath $staging -Recurse -Force -File -Filter '*.img' -ErrorAction Stop)
  }}
  $ownerPath = Join-Path $runs 'hil.owner.json'
  if (Test-Path -LiteralPath $ownerPath -ErrorAction Stop) {{
    $ownerPresent = $true
    if (-not ((Get-Item -LiteralPath $ownerPath -Force -ErrorAction Stop).Attributes -band [IO.FileAttributes]::ReparsePoint)) {{
      $record = Get-Content -LiteralPath $ownerPath -Raw -ErrorAction Stop | ConvertFrom-Json -ErrorAction Stop
      if ($record.run -cmatch '^[A-Za-z0-9._-]{{1,64}}\\z' -and
          $record.run -notmatch '\\.$|^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])(\\.|$)|^hil(-staging)?\\.lock$|^hil\\.owner\\.json$' -and
          $record.attempt_id -cmatch '^[A-Za-z0-9_-]{{1,64}}\\z' -and
          $record.attempt_id -notmatch '^(CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9])$' -and
          $record.phase -cin @('transfer', 'runner', 'aborted_pre_boot', 'preserved_unverified') -and
          $record.attempt_id -and
          (($record.phase -cin @('transfer', 'aborted_pre_boot') -and -not $record.image_identity) -or
           $record.image_identity -cmatch $imageIdentityPattern)) {{
        $owner = $record.run
        $ownerAttempt = $record.attempt_id
        $ownerPhase = $record.phase
        $ownedImage = Join-Path (Join-Path (Join-Path $staging $owner) $ownerAttempt) 'candidate.img'
      }}
    }}
  }}
  Write-Output "HIL_OWNER_PRESENT=$([int]$ownerPresent)"
  if ($owner) {{
    Write-Output "HIL_OWNER_RUN=$owner"
    Write-Output "HIL_OWNER_ATTEMPT=$ownerAttempt"
    Write-Output "HIL_OWNER_PHASE=$ownerPhase"
  }}
  Write-Output "STAGING_IMGS=$($imgs.Count)"
  $foreign = @($imgs | Where-Object {{ $_.FullName -ine $ownedImage }})
  Write-Output "HIL_FOREIGN_IMAGES=$($foreign.Count)"
  $stagingLock = if (Test-Path 'C:\\hil-runs\\hil-staging.lock' -ErrorAction Stop) {{ 'BUSY' }} else {{ 'free' }}
  $deviceLock = 'free'
  $deviceLockPath = Join-Path $runs 'hil.lock'
  if (Test-Path -LiteralPath $deviceLockPath -ErrorAction Stop) {{
    $deviceLock = 'BUSY'
    if ($stagingLock -eq 'free' -and $owner -and
        -not ((Get-Item -LiteralPath $deviceLockPath -Force -ErrorAction Stop).Attributes -band [IO.FileAttributes]::ReparsePoint)) {{
      $raw = [IO.File]::ReadAllText($deviceLockPath)
      if ($raw -match '\\Apid=([1-9][0-9]{{0,9}}) image=(\\S+) start=(\\S+)\\r?\\n\\z' -and $Matches[2] -ieq $ownedImage) {{
        $lockPid = [long]$Matches[1]
        $lockStart = [datetimeoffset]::Parse($Matches[3], [Globalization.CultureInfo]::InvariantCulture).UtcDateTime
        $process = Get-Process -Id $lockPid -ErrorAction SilentlyContinue
        $procInfo = Get-CimInstance Win32_Process -Filter "ProcessId = $lockPid" -ErrorAction Stop
        $sameProcess = $false
        if ($process -and $procInfo -and $procInfo.CreationDate -and
            $procInfo.Name -match '^(pwsh|powershell)\\.exe$' -and
            $procInfo.CommandLine -match '(?i)run_win_hil\\.ps1\\b') {{
          $startUtc = $process.StartTime.ToUniversalTime()
          $creationUtc = $procInfo.CreationDate.ToUniversalTime()
          $sameProcess = [Math]::Abs(($startUtc - $lockStart).TotalSeconds) -lt 1 -and
            [Math]::Abs(($creationUtc - $startUtc).TotalSeconds) -lt 1
        }}
        $active = Get-CimInstance Win32_Process -ErrorAction Stop | Where-Object {{
          $_.Name -ieq 'fastboot.exe' -or
          ($_.Name -match '^(pwsh|powershell)\\.exe$' -and $_.CommandLine -match '(?i)run_win_hil\\.ps1\\b')
        }}
        if ($sameProcess) {{ $active = @($active) + @($procInfo) }}
        if (-not $active) {{ $deviceLock = 'stale' }}
      }}
    }}
  }}
  Write-Output "HIL_STAGING_LOCK=$stagingLock"
  Write-Output "HIL_DEVICE_LOCK=$deviceLock"
  if ($stagingLock -ne 'free' -or $deviceLock -ne 'free') {{
    Write-Output 'HIL_LOCK=BUSY'
  }} else {{
    Write-Output 'HIL_LOCK=free'
  }}
}} catch {{
  Write-Output 'HIL_LOCK=unknown'
}}
}}
$wslCmd = @'
set -euo pipefail
export GIT_OPTIONAL_LOCKS=0
P=/home/misaka/workspace/unixnu-elish-build
PROBE_WSL_BUILD={probe_wsl_build}
if [ "{sys.argv[3]}" = disk ]; then
  df -B1 --output=avail "$P" | awk 'NR == 2 {{print "WSL_FREE_BYTES=" $1}}'
  du -sb "$P/build" | awk '{{print "WSL_BUILD_BYTES=" $1}}'
  exit 0
fi
wt_head=$(DEVELOPER_DIR=/Library/Developer/CommandLineTools git -C "$P/wt-b2-persist" rev-parse HEAD)
wt_dirty=$(DEVELOPER_DIR=/Library/Developer/CommandLineTools git -C "$P/wt-b2-persist" status --porcelain | wc -l)
core_diff=$(DEVELOPER_DIR=/Library/Developer/CommandLineTools git -C "$P/UniXNU" diff --binary | sha256sum | awk '{{print $1}}')
core_staged=$(DEVELOPER_DIR=/Library/Developer/CommandLineTools git -C "$P/UniXNU" diff --cached --binary | sha256sum | awk '{{print $1}}')
wsl_build_bytes=""
if [ "$PROBE_WSL_BUILD" = "1" ]; then
  wsl_build_bytes=$(du -sb "$P/build" | awk '{{print $1}}')
fi
echo "WT_HEAD=$wt_head"
echo "WT_DIRTY=$wt_dirty"
echo "CORE_DIFF=$core_diff"
echo "CORE_STAGED=$core_staged"
if [ -n "$wsl_build_bytes" ]; then
  echo "WSL_BUILD_BYTES=$wsl_build_bytes"
fi
echo "WSL_OK=1"
'@
$wslCmd | & wsl -u misaka -- bash -s
'''
if sys.argv[4] == '1':
    ps, script = ps.split("$wslCmd = @'\n")
    print(base64.b64encode(script.split("\n'@")[0].encode()).decode('ascii'))
print(base64.b64encode(ps.encode('utf-16le')).decode('ascii'))
PY
)
    if (( ELISH_LOCAL_WSL )); then
        "$ELISH_PWSH" -NoProfile -NonInteractive -EncodedCommand "${PS_ENC#*$'\n'}" </dev/null | tr -d '\r' || return 1
        printf '%s' "${PS_ENC%%$'\n'*}" | base64 -d | bash -s
        return
    fi
    ssh -o BatchMode=yes -o ConnectTimeout=4 -o ServerAliveInterval=3 -o ServerAliveCountMax=1 \
        "$WIN_HOST" "powershell -NoProfile -NonInteractive -EncodedCommand $PS_ENC" 2>/dev/null | tr -d '\r' || true
}

if [ "$MODE" = disk ]; then
    set -eo pipefail
    mac_kb=$(du -sk "$REPO_ROOT" | awk '{print $1}')
    probe_remote | python3 -B -c '
import json, sys
rows = dict(line.strip().split("=", 1) for line in sys.stdin if "=" in line)
print(json.dumps({"mac": int(sys.argv[1]) * 1024,
                  "wsl_build": int(rows.get("WSL_BUILD_BYTES", 0)),
                  "vhdx": int(rows.get("VHDX_BYTES", 0)),
                  "host_free": int(rows.get("HOST_FREE_BYTES", -1)),
                  "wsl_free": int(rows.get("WSL_FREE_BYTES", -1))}))' "$mac_kb"
    exit 0
fi

mkdir -p "$REPO_ROOT/.local" || exit 2
TMP_DIR="$(mktemp -d "$REPO_ROOT/.local/elish-status.XXXXXXXX")" || exit 2
trap 'rm -rf "$TMP_DIR"' EXIT

# 1. Parallel local Mac checks (fastboot, USB CDC, optional Mac repo size, LAN probe)
(
    if command -v fastboot >/dev/null 2>&1; then
        fb_out=$(fastboot devices 2>/dev/null || true)
        if printf '%s\n' "$fb_out" | grep -q "^${DEV_SERIAL}[[:space:]]"; then
            echo "MAC_FB=fastboot"
        else
            echo "MAC_FB=none"
        fi
    else
        echo "MAC_FB=nobin"
    fi
    cdc_list=$(ls /dev/cu.usbmodem* 2>/dev/null | paste -sd, - || true)
    echo "MAC_CDC=${cdc_list:-none}"
    if [ "$NEED_MAC_KB" = "1" ]; then
        mac_kb=$(du -sk "$REPO_ROOT" 2>/dev/null | awk '{print $1}')
        echo "MAC_KB=${mac_kb:-0}"
    fi
    if python3 -c 'import socket,sys; s=socket.socket(); s.settimeout(0.5); sys.exit(0 if s.connect_ex((sys.argv[1],4822))==0 else 1)' "$TABLET_IP" 2>/dev/null; then
        echo "LAN_STATE=${TABLET_IP}:4822"
    elif [ "$ELISH_LOCAL_WSL" = 0 ] && ping -t 1 -c 1 -W 300 "$TABLET_IP" >/dev/null 2>&1; then
        echo "LAN_STATE=${TABLET_IP}:ping"
    else
        echo "LAN_STATE=down"
    fi
) >"$TMP_DIR/local.env" &
PID_LOCAL=$!

# 2. Single multiplexed Windows + WSL read-only SSH probe (strict short timeout)
probe_remote >"$TMP_DIR/remote.env" &
PID_REMOTE=$!

wait "$PID_LOCAL" "$PID_REMOTE" 2>/dev/null || true

# 3. Render output / compute delta & update quota + per-conversation hook caches
PYTHONPATH="$SCRIPT_DIR" python3 - "$TMP_DIR/local.env" "$TMP_DIR/remote.env" "$MODE" "$WIN_HOST" "$DEV_SERIAL" \
    "$HOOK_PAYLOAD" "$STATE_DIR" "$QUOTA_TTL_SEC" "$RECOVER_HIL_RUN" "${GATE_FLAGS[@]+"${GATE_FLAGS[@]}"}" <<'PY'
import datetime, json, os, re, sys, time

from elish_status_gate import EXPECTED_TREES, GIB, LIMITS, print_result, quota_tag

(local_f, remote_f, mode, win_host, serial,
 hook_raw, state_dir, quota_ttl, recover_hil_run, *gate_flags) = sys.argv[1:]

def parse_kv(path):
    d = {}
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as f:
            for line in f:
                line = line.strip()
                if "=" in line:
                    k, v = line.split("=", 1)
                    d[k.strip()] = v.strip()
    except OSError:
        pass
    return d

def atomic_json_write(path, payload):
    try:
        os.makedirs(os.path.dirname(path), exist_ok=True)
        tmp_path = path + f".{os.getpid()}.tmp"
        with open(tmp_path, "w", encoding="utf-8") as f:
            json.dump(payload, f, separators=(",", ":"))
        os.replace(tmp_path, path)
    except OSError:
        pass

loc = parse_kv(local_f)
rem = parse_kv(remote_f)
now = time.time()

qpath = os.path.join(state_dir, "quota-cache.json")
try:
    with open(qpath, "r", encoding="utf-8") as f:
        qcache = json.load(f)
    if not isinstance(qcache, dict):
        qcache = {}
except Exception:
    qcache = {}
qcache_dirty = False

def resolve_quota(raw_str, cache_key, active):
    global qcache_dirty
    if not active:
        return 0
    if raw_str is not None:
        try:
            val = int(raw_str)
            if val > 0:
                qcache[cache_key] = {"val": val, "ts": now}
                qcache_dirty = True
                return val
        except ValueError:
            pass
    entry = qcache.get(cache_key) if float(quota_ttl) > 0 else None
    if isinstance(entry, dict):
        try:
            return int(entry.get("val", 0))
        except Exception:
            return 0
    return 0

mac_fb = loc.get("MAC_FB", "err")
mac_cdc = loc.get("MAC_CDC", "none")
lan = loc.get("LAN_STATE", "down")
mac_kb = resolve_quota(loc.get("MAC_KB"), "mac_kb", True)
mac_gib = mac_kb / (1024.0 * 1024.0)

win_ok = rem.get("WIN_SSH") == "ok"
wsl_ok = (
    rem.get("WSL_OK") == "1"
    and bool(rem.get("WT_HEAD"))
    and bool(rem.get("CORE_DIFF"))
    and bool(rem.get("CORE_STAGED"))
)
win_fb = rem.get("WIN_FB", "down" if not win_ok else "err")
win_cdc = rem.get("WIN_CDC", "down" if not win_ok else "none")
vhdx_bytes = resolve_quota(rem.get("VHDX_BYTES"), "vhdx_bytes", win_ok)
vhdx_gib = vhdx_bytes / (1024.0 ** 3)
staging_n = int(rem.get("STAGING_IMGS", "-1") or "-1")
hil_lock = rem.get("HIL_LOCK", "unknown")
staging_lock = rem.get("HIL_STAGING_LOCK", "unknown")
device_lock = rem.get("HIL_DEVICE_LOCK", "unknown")
wsl_build_bytes = resolve_quota(rem.get("WSL_BUILD_BYTES"), "wsl_build_bytes", wsl_ok)
wsl_build_gib = wsl_build_bytes / (1024.0 ** 3)

if qcache_dirty:
    atomic_json_write(qpath, qcache)

mac_limit = LIMITS["mac"] // GIB
wsl_limit = LIMITS["wsl_build"] // GIB
vhdx_limit = LIMITS["vhdx"] // GIB
mac_tag = quota_tag("mac", mac_kb * 1024)
wsl_tag = quota_tag("wsl_build", wsl_build_bytes) if wsl_ok else "down"
vhdx_tag = quota_tag("vhdx", vhdx_bytes) if (win_ok and vhdx_bytes > 0) else "unknown"

mac_q = f"{mac_gib:.1f}G/{mac_limit}G({mac_tag})"
wsl_q = f"{wsl_build_gib:.1f}G/{wsl_limit}G({wsl_tag})" if wsl_ok else f"down/{wsl_limit}G"
vhdx_q = f"{vhdx_gib:.1f}G/{vhdx_limit}G({vhdx_tag})" if (win_ok and vhdx_gib > 0) else f"unknown/{vhdx_limit}G"

if not wsl_ok:
    wt_s = "down"
    core_s = "down"
else:
    wt_head = rem.get("WT_HEAD", "")
    wt_dirty = rem.get("WT_DIRTY", "?")
    wt_s = "OK" if (wt_head == EXPECTED_TREES["wt_head"] and wt_dirty == str(EXPECTED_TREES["wt_dirty"])) else f"DRIFT(head={wt_head[:12]},dirty={wt_dirty})"
    cd = rem.get("CORE_DIFF", "")
    cs = rem.get("CORE_STAGED", "")
    core_s = "OK" if (cd == EXPECTED_TREES["core_diff"] and cs == EXPECTED_TREES["core_staged"]) else f"DRIFT(diff={cd[:12]},staged={cs[:12]})"

cdc = mac_cdc if mac_cdc != "none" else (f"win:{win_cdc}" if win_cdc not in ("none", "down") else "none")
staging_s = "clean" if staging_n == 0 else (f"DIRTY({staging_n}img)" if staging_n > 0 else "unknown")
if rem.get("HIL_OWNER_PRESENT") == "1" and staging_s == "clean":
    staging_s = "DIRTY(owner)"
ts = datetime.datetime.now(datetime.timezone.utc).strftime("%Y-%m-%dT%H:%MZ")
hm = datetime.datetime.now(datetime.timezone.utc).strftime("%H:%MZ")

lines = [
    f"[ELISH_STATE {ts}]",
    f"DEV {serial}: mac_fb={mac_fb} win_fb={win_fb} cdc={cdc} lan={lan}",
    f"SSH host={win_host} win={'ok' if win_ok else 'down'} wsl={'ok' if wsl_ok else 'down'}",
    f"TREES wt={wt_s} core={core_s}",
    f"QUOTA mac={mac_q} wsl_build={wsl_q} vhdx={vhdx_q}",
    f"HIL staging={staging_s} lock={hil_lock} staging_lock={staging_lock} device_lock={device_lock}",
]
summary = "\n".join(lines)

cur_fields = {
    "mac_fb": mac_fb,
    "win_fb": win_fb,
    "cdc": cdc,
    "lan": lan,
    "win": "ok" if win_ok else "down",
    "wsl": "ok" if wsl_ok else "down",
    "wt": wt_s,
    "core": core_s,
    "mac_tag": mac_tag,
    "wsl_tag": wsl_tag,
    "vhdx_tag": vhdx_tag,
    "staging": staging_s,
    "lock": hil_lock,
}
cur_quotas = {"mac": round(mac_gib, 1), "wsl_build": round(wsl_build_gib, 1), "vhdx": round(vhdx_gib, 1)}

def detect_compaction(tpath, prev, hook_mode, event_name, ev_obj):
    if hook_mode == "hook-codex" and event_name == "SessionStart" and ev_obj.get("source") in ("compact", "clear"):
        end_off = 0
        if tpath and os.path.isfile(tpath):
            try:
                end_off = os.path.getsize(tpath)
            except OSError:
                end_off = 0
        return True, end_off

    compacted = False
    if not tpath or not os.path.isfile(tpath):
        return False, 0
    try:
        fsize = os.path.getsize(tpath)
    except OSError:
        return False, int(prev.get("transcript_offset", 0)) if prev else 0

    prev_off = int(prev.get("transcript_offset", 0)) if prev else 0
    if prev is not None and fsize < prev_off:
        compacted = True
        prev_off = 0

    if prev is None:
        return False, fsize

    if fsize <= prev_off:
        return compacted, fsize

    try:
        with open(tpath, "rb") as tf:
            tf.seek(prev_off)
            chunk = tf.read(fsize - prev_off)
    except OSError:
        return compacted, prev_off

    last_nl = chunk.rfind(b"\n")
    if last_nl == -1:
        return compacted, prev_off
    complete = chunk[:last_nl + 1]
    new_offset = prev_off + len(complete)

    for raw_line in complete.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        try:
            rec = json.loads(line)
        except Exception:
            continue
        if not isinstance(rec, dict):
            continue
        if hook_mode == "hook-agy":
            rec_type = rec.get("type") or rec.get("stepType") or rec.get("step_type")
            if rec_type in (
                "CHECKPOINT",
                "CORTEX_STEP_TYPE_CHECKPOINT",
                "CONTEXT_SUMMARY",
                "CORTEX_STEP_TYPE_CONTEXT_SUMMARY",
            ):
                compacted = True
        elif hook_mode == "hook-codex":
            if rec.get("type") == "compacted":
                compacted = True

    return compacted, new_offset

def compute_hook_injection(prev, compacted):
    if prev is None or compacted:
        return summary, cur_fields, cur_quotas
    pf = prev.get("fields", {})
    pq = prev.get("quotas", {})
    diffs = []
    for k in ("mac_fb", "win_fb", "cdc", "lan", "win", "wsl", "wt", "core", "staging", "lock"):
        if pf.get(k) != cur_fields[k]:
            diffs.append(f"{k}:{pf.get(k, '?')}->{cur_fields[k]}")
    stored_quotas = dict(pq)
    for qk, tk, fmt in (("mac", "mac_tag", mac_q), ("wsl_build", "wsl_tag", wsl_q), ("vhdx", "vhdx_tag", vhdx_q)):
        if pf.get(tk) != cur_fields[tk] or abs(cur_quotas[qk] - float(pq.get(qk, 0.0))) >= 0.5:
            diffs.append(f"{qk}:{fmt}")
            stored_quotas[qk] = cur_quotas[qk]
    if diffs:
        return f"[ELISH_DELTA {hm}] " + " ".join(diffs), cur_fields, stored_quotas
    return None, cur_fields, stored_quotas

if mode in ("hook-agy", "hook-codex"):
    try:
        ev = json.loads(hook_raw) if hook_raw.strip() else {}
    except Exception:
        ev = {}

    if mode == "hook-agy":
        event = ev.get("hookEventName", "")
        sess_key = re.sub(r"[^A-Za-z0-9_.-]", "_", str(ev.get("conversationId") or "default"))
        tpath = ev.get("transcriptPath") or ""
        cache_path = os.path.join(state_dir, f"{sess_key}.json")
    else:
        event = ev.get("hook_event_name", "")
        sess_key = re.sub(r"[^A-Za-z0-9_.-]", "_", str(ev.get("session_id") or "default"))
        tpath = ev.get("transcript_path") or ""
        cache_path = os.path.join(state_dir, f"codex-{sess_key}.json")

    prev = None
    try:
        with open(cache_path, "r", encoding="utf-8") as f:
            prev = json.load(f)
    except Exception:
        prev = None

    compacted, new_offset = detect_compaction(tpath, prev, mode, event, ev)
    inject_text, stored_fields, stored_quotas = compute_hook_injection(prev, compacted)

    new_cache = {
        "last_probe_ts": now,
        "transcript_offset": new_offset,
        "fields": stored_fields,
        "quotas": stored_quotas,
    }
    atomic_json_write(cache_path, new_cache)

    if inject_text:
        if mode == "hook-agy":
            out_obj = {
                "injectSteps": [{"systemMessage": {"systemMessage": inject_text}}],
                "terminationBehavior": "",
            }
        else:
            if event in ("SessionStart", "UserPromptSubmit", "PostToolUse"):
                out_obj = {
                    "hookSpecificOutput": {
                        "hookEventName": event,
                        "additionalContext": inject_text,
                    }
                }
            else:
                out_obj = {"systemMessage": inject_text}
        print(json.dumps(out_obj, ensure_ascii=True, separators=(",", ":")))
    else:
        print("{}")
elif mode in ("json", "gate"):
    dirty_raw = rem.get("WT_DIRTY", "")
    status = {
        "ts": ts,
        "device": {"serial": serial, "mac_fb": mac_fb, "win_fb": win_fb, "cdc": cdc, "lan": lan},
        "ssh": {"host": win_host, "win": win_ok, "wsl": wsl_ok},
        "trees": {
            "wt": wt_s, "core": core_s, "wt_head": rem.get("WT_HEAD"),
            "wt_dirty": int(dirty_raw) if dirty_raw.isdecimal() else None,
            "core_diff": rem.get("CORE_DIFF"), "core_staged": rem.get("CORE_STAGED"),
        },
        "quota_gib": {"mac": round(mac_gib, 2), "wsl_build": round(wsl_build_gib, 2), "vhdx": round(vhdx_gib, 2)},
        "quota_bytes": {"mac": mac_kb * 1024, "wsl_build": wsl_build_bytes, "vhdx": vhdx_bytes},
        "hil": {
            "staging": staging_s, "lock": hil_lock,
            "staging_lock": staging_lock, "device_lock": device_lock,
            "owner_run": rem.get("HIL_OWNER_RUN"),
            "owner_attempt": rem.get("HIL_OWNER_ATTEMPT"),
            "owner_phase": rem.get("HIL_OWNER_PHASE"),
            "owner_present": rem.get("HIL_OWNER_PRESENT") == "1",
            "foreign_images": int(rem["HIL_FOREIGN_IMAGES"]) if "HIL_FOREIGN_IMAGES" in rem else None,
        },
    }
    if mode == "gate":
        sys.exit(print_result(
            status, require_clean_hil="--require-clean-hil" in gate_flags,
            allow_offline="--allow-offline" in gate_flags,
            recover_hil_run=recover_hil_run,
        ))
    print(json.dumps(status, ensure_ascii=True, separators=(",", ":")))
else:
    print(summary)
PY
