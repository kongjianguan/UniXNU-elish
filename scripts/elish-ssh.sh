#!/usr/bin/env bash
# Deterministic SSH / WSL execution and binary-safe file transfer helper for UniXNU Elish.
# Avoids PowerShell profile GBK stderr noise, outer shell quoting bugs, CRLF corruption, and macOS AppleDouble files.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
source "$SCRIPT_DIR/wsl/host.sh"
WIN_HOST="${ELISH_WIN_HOST:-Laptop-Misaka}"
WSL_USER="${ELISH_WSL_USER:-misaka}"
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=2)

usage() {
    printf '%s\n' 'Usage:' \
        '  elish-ssh.sh check' \
        '  elish-ssh.sh win-ps [command]' \
        '  elish-ssh.sh win-device' \
        '  elish-ssh.sh win-cdc' \
        '  elish-ssh.sh win-hil --run <run_id> --img <path> [--max-seconds 60..900] [--dry-run]' \
        '  elish-ssh.sh wsl-run [bash-command]' \
        '  elish-ssh.sh wsl-push <local> <wsl-dir>' \
        '  elish-ssh.sh wsl-pull <wsl-path> <dir>' >&2
    exit 2
}

encode_win_ps() {
    printf '%s\n' "$1" | python3 -c 'import base64, sys; print(base64.b64encode(sys.stdin.read().encode("utf-16le")).decode("ascii"))'
}

run_win_ps() {
    local enc stderr_path code
    enc=$(encode_win_ps "$1")
    if (( ELISH_LOCAL_WSL )); then
        "$ELISH_PWSH" -NoProfile -NonInteractive -EncodedCommand "$enc" | tr -d '\r'
        return
    fi
    mkdir -p "$SCRIPT_DIR/../.local"
    stderr_path=$(mktemp "$SCRIPT_DIR/../.local/win-ps.XXXXXXXX")
    if ssh -nT "${SSH_OPTS[@]}" -- "$WIN_HOST" \
        "powershell -NoProfile -NonInteractive -EncodedCommand $enc" 2>"$stderr_path" | tr -d '\r'; then
        rm -f -- "$stderr_path"
    else
        code=$?
        cat "$stderr_path" >&2
        rm -f -- "$stderr_path"
        return "$code"
    fi
}

win_device() {
    run_win_ps "$(cat <<'PS'
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$fastboot = 'D:\devv\platform-tools-latest-windows\platform-tools\fastboot.exe'
$devices = @(& $fastboot devices)
if ($LASTEXITCODE -ne 0 -or $devices.Count -ne 1 -or $devices[0] -cnotmatch '^551038f4\s+fastboot\s*$') { throw 'Expected a single elish fastboot device' }
$ports = @(Get-PnpDevice -PresentOnly -InstanceId 'USB\VID_18D1&PID_D00D\551038F4')
if ($ports.Count -ne 1 -or $ports[0].Status -ne 'OK') { throw 'Missing active elish USB device' }
$product = & $fastboot -s 551038f4 getvar product 2>&1 | Out-String
if ($LASTEXITCODE -ne 0 -or $product -cnotmatch '(?m)^product:\s*elish\s*$') { throw 'Unexpected fastboot product' }
Write-Output '551038f4 elish 18d1:d00d'
PS
    )" </dev/null
}

win_cdc() {
    run_win_ps "$(cat <<'PS'
$ErrorActionPreference = 'Stop'
$ProgressPreference = 'SilentlyContinue'
$ports = @(Get-PnpDevice -Class Ports -PresentOnly | Where-Object { $_.InstanceId -match '^USB\\VID_1209&PID_0001[&\\]' })
if ($ports.Count -ne 1 -or $ports[0].Status -ne 'OK' -or $ports[0].FriendlyName -cnotmatch '\((COM[0-9]+)\)$') {
    throw 'Expected one active elish USB CDC port'
}
$port = $Matches[1]
if ($port -cnotin [System.IO.Ports.SerialPort]::GetPortNames()) { throw 'Missing CDC port' }
Write-Output $port
PS
    )" </dev/null
}

run_win_hil() (
    local run="" image="" max_seconds="" dry_run=0 sha ps_code attempt
    local control_dir control_pid="" upload_pid="" control_ready=0 run_sent=0 line=""
    local -a hil_opts=(-o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=15 -o ServerAliveCountMax=3)
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --run ) [ "$#" -ge 2 ] && [ -z "$run" ] || usage; run="$2"; shift ;;
            --img ) [ "$#" -ge 2 ] && [ -z "$image" ] || usage; image="$2"; shift ;;
            --max-seconds ) [ "$#" -ge 2 ] && [ -z "$max_seconds" ] && [ -n "$2" ] || usage; max_seconds="$2"; shift ;;
            --dry-run ) dry_run=1 ;;
            * ) usage ;;
        esac
        shift
    done
    max_seconds="${max_seconds:-900}"
    [[ "$max_seconds" =~ ^[1-9][0-9]{1,2}$ ]] && (( max_seconds >= 60 && max_seconds <= 900 )) || usage
    [[ "$run" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || usage
    case "$(printf '%s' "$run" | tr '[:lower:]' '[:upper:]')" in
        *. | HIL.LOCK | HIL-STAGING.LOCK | HIL.OWNER.JSON) usage ;;
    esac
    case "$(printf '%s' "${run%%.*}" | tr '[:lower:]' '[:upper:]')" in
        CON|PRN|AUX|NUL|COM[0-9]|LPT[0-9]) usage ;;
    esac
    case "$image" in
        *-debug-hil.img) ;;
        *) printf '%s\n' 'FAIL: win-hil requires a -debug-hil.img image' >&2; return 2 ;;
    esac
    if [ ! -f "$image" ] || [ ! -s "$image" ]; then
        printf 'FAIL: missing or empty image: %s\n' "$image" >&2
        return 2
    fi
    case "$image" in
        /*) ;;
        *) image="$PWD/$image" ;;
    esac
    sha=$(shasum -a 256 <"$image" | awk '{print $1}')
    if [ "$dry_run" -eq 1 ]; then
        attempt=ATTEMPT_ID
    else
        attempt=$(python3 -c 'import uuid; print(uuid.uuid4().hex)')
    fi
    local -a upload=(scp -s -B "${hil_opts[@]}" -- "$image" "$WIN_HOST:/C:/hil-staging/$run/$attempt/upload.part")
    if [[ -n ${WSL_DISTRO_NAME:-} && $ELISH_LOCAL_WSL != 1 ]]; then
        echo 'WSL HIL requires the local Windows controller' >&2
        return 2
    fi
    if (( ELISH_LOCAL_WSL )); then
        [[ "$max_seconds" == 900 ]] || { echo 'Local HIL requires R45 900' >&2; return 2; }
        upload=(python3 -B "$SCRIPT_DIR/wsl/windows_hil.py" "$ELISH_PWSH" "$run" "$attempt" "$image" "$sha")
    fi
    if [ "$dry_run" -eq 1 ]; then
        printf 'DRY RUN SHA-256 %s\n' "$sha"
        if (( ELISH_LOCAL_WSL )); then
            printf '%s --gate --require-clean-hil\n' "$SCRIPT_DIR/elish-status.sh"
        else
            printf '%s --gate --require-clean-hil --recover-hil-run %s\n' "$SCRIPT_DIR/elish-status.sh" "$run"
        fi
        printf 'elish_win_hil.ps1 -Run %s -AttemptId %s -ExpectedSha256 %s -MaxSeconds %s\n' "$run" "$attempt" "$sha" "$max_seconds"
        printf '%q ' "${upload[@]}"
        printf '\n'
        if (( ELISH_LOCAL_WSL )); then
            printf '%s\n' 'Send RUN after exclusive local copy, or ABORT if transfer fails'
        else
            printf '%s\n' 'Send RUN after SCP succeeds, or ABORT if transfer fails'
        fi
        printf "& 'D:\\\\devv\\\\UniXNU-elish\\\\hil-watchdog\\\\run_win_hil.ps1' -Serial 551038f4 -ImagePath C:\\\\hil-staging\\\\%s\\\\%s\\\\candidate.img -OutDir C:\\\\hil-runs\\\\%s\\\\%s -MaxSeconds %s -LockPath C:\\\\hil-runs\\\\hil.lock\n" "$run" "$attempt" "$run" "$attempt" "$max_seconds"
        return 0
    fi
    if (( ELISH_LOCAL_WSL )); then
        python3 -B "$SCRIPT_DIR/elish-cache-pack.py" watchdog "$image" "$sha"
        "$SCRIPT_DIR/elish-status.sh" --gate --require-clean-hil
        win_device
        "${upload[@]}"
        win_device
        return
    fi
    if [ "$max_seconds" -eq 900 ]; then
        python3 -B "$SCRIPT_DIR/elish-cache-pack.py" watchdog "$image" "$sha"
    fi
    "$SCRIPT_DIR/elish-status.sh" --gate --require-clean-hil --recover-hil-run "$run"
    ps_code=$(printf "& {\n%s\n} -Run '%s' -AttemptId '%s' -ExpectedSha256 '%s' -MaxSeconds %s" \
        "$(cat "$SCRIPT_DIR/elish_win_hil.ps1")" "$run" "$attempt" "$sha" "$max_seconds")
    local bootstrap payload
    bootstrap='$ErrorActionPreference = "Stop"; $code = [Text.Encoding]::UTF8.GetString([Convert]::FromBase64String([Console]::ReadLine())); & ([scriptblock]::Create($code))'
    bootstrap=$(encode_win_ps "$bootstrap")
    payload=$(printf '%s' "$ps_code" | base64 | tr -d '\n')
    mkdir -p "$SCRIPT_DIR/../.local"
    control_dir=$(mktemp -d "$SCRIPT_DIR/../.local/win-hil-control.XXXXXXXX")
    close_hil_control() {
        local result=$?
        if [ -n "$upload_pid" ]; then
            kill "$upload_pid" 2>/dev/null || true
            wait "$upload_pid" || true
        fi
        if [ -n "$control_pid" ]; then
            if [ "$control_ready" -eq 1 ] && [ "$run_sent" -eq 0 ]; then
                (printf 'ABORT\n' >&3) 2>/dev/null || true
                exec 3>&-
                cat <&4
            else
                kill "$control_pid" 2>/dev/null || true
            fi
            wait "$control_pid" || true
        fi
        if [ "$result" -ne 0 ] && [ -f "$control_dir/stderr" ]; then
            cat "$control_dir/stderr" >&2
        fi
        rm -f -- "$control_dir/input" "$control_dir/output" "$control_dir/stderr"
        rmdir -- "$control_dir"
    }
    trap close_hil_control EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    mkfifo "$control_dir/input" "$control_dir/output"
    ssh -T "${hil_opts[@]}" -- "$WIN_HOST" "pwsh -NoProfile -NonInteractive -EncodedCommand $bootstrap" \
        <"$control_dir/input" >"$control_dir/output" 2>"$control_dir/stderr" &
    control_pid=$!
    exec 3>"$control_dir/input" 4<"$control_dir/output"
    printf '%s\n' "$payload" >&3
    while IFS= read -r -t 30 line <&4; do
        line=${line%$'\r'}
        [ "$line" != "HIL_READY $run $attempt" ] || break
        printf '%s\n' "$line"
    done
    if [ "$line" != "HIL_READY $run $attempt" ]; then
        printf 'FAIL: Windows HIL control session did not prepare %s\n' "$run" >&2
        return 1
    fi
    control_ready=1
    "${upload[@]}" </dev/null 3>&- 4<&- &
    upload_pid=$!
    local result=0
    wait "$upload_pid" || result=$?
    upload_pid=""
    [ "$result" -eq 0 ] || return "$result"
    run_sent=1
    printf 'RUN\n' >&3
    exec 3>&-
    tr -d '\r' <&4
    wait "$control_pid" || result=$?
    control_pid=""
    return "$result"
)

transfer_command() {
    python3 -c 'import shlex, sys; print(shlex.join(["exec", "sh", "-c", sys.argv[1], "elish-transfer", *sys.argv[2:]]))' "$@"
}

wsl_transport() {
    [[ "$WSL_USER" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]] || usage
    if (( ELISH_LOCAL_WSL )); then
        bash -s
        return
    fi
    ssh -T "${SSH_OPTS[@]}" "$WIN_HOST" "wsl -u $WSL_USER -- bash -s" 2>/dev/null
}

run_wsl() {
    if (( ELISH_LOCAL_WSL )); then
        if [ "$#" -gt 0 ]; then bash -c "$*"; else bash -s; fi
        return
    fi
    if [ "$#" -gt 0 ]; then
        printf '%s\n' "$*" | ssh "${SSH_OPTS[@]}" "$WIN_HOST" "wsl -u $WSL_USER -- bash -s" 2>/dev/null | tr -d '\r'
    else
        ssh "${SSH_OPTS[@]}" "$WIN_HOST" "wsl -u $WSL_USER -- bash -s" 2>/dev/null | tr -d '\r'
    fi
}

cmd="${1:-}"
[ -n "$cmd" ] || usage
shift

case "$cmd" in
    check)
        win_ok=$(run_win_ps 'Write-Output "WIN_OK"' </dev/null || true)
        [ "$win_ok" = "WIN_OK" ] || { echo "FAIL: cannot reach $WIN_HOST" >&2; exit 1; }
        wsl_ok=$(run_wsl 'echo WSL_OK' || true)
        [ "$wsl_ok" = "WSL_OK" ] || { echo "FAIL: cannot reach WSL ($WSL_USER) on $WIN_HOST" >&2; exit 1; }
        echo "OK host=$WIN_HOST wsl_user=$WSL_USER"
        ;;
    win-ps)
        if [ "$#" -gt 0 ]; then
            ps_code="$*"
        else
            ps_code="$(cat)"
        fi
        ps_mode=$(printf '%s' "$ps_code" | python3 "$SCRIPT_DIR/elish_win_ps_guard.py")
        if [ "$ps_mode" = "hil-runner" ]; then
            printf '%s\n' 'FAIL: HIL runs require win-hil and its staging reservation' >&2
            exit 1
        fi
        run_win_ps "$ps_code" </dev/null
        ;;
    win-hil)
        run_win_hil "$@"
        ;;
    win-device)
        [ "$#" -eq 0 ] || usage
        win_device
        ;;
    win-cdc)
        [ "$#" -eq 0 ] || usage
        win_cdc
        ;;
    wsl-run)
        run_wsl "$@"
        ;;
    wsl-push)
        [ "$#" -eq 2 ] || usage
        local_path="$1"
        remote_dir="$2"
        [ -e "$local_path" ] || { echo "FAIL: missing local path: $local_path" >&2; exit 1; }
        local_parent=$(dirname -- "$local_path")
        local_base=$(basename -- "$local_path")
        local_sha=""
        if [ -f "$local_path" ]; then
            local_sha=$(shasum -a 256 <"$local_path" | awk '{print $1}')
        fi
        push_line=$(transfer_command 'set -eu; dest=$(realpath -m -- "$1"); case "$dest/" in /mnt/d/*|/home/misaka/workspace/unixnu-elish-build/wt-b2-persist/*|/home/misaka/workspace/unixnu-elish-build/UniXNU/*) exit 1;; esac; mkdir -p -- "$dest"; tar -C "$dest" -xzf -; if [ -n "$3" ]; then sha256sum <"$dest/$2"; fi' "$remote_dir" "$local_base" "$local_sha")
        remote_output=$(
            { printf '%s\n' "$push_line"; COPYFILE_DISABLE=1 tar -C "$local_parent" -czf - -- "$local_base"; } |
                wsl_transport
        )
        if [ -n "$local_sha" ]; then
            remote_sha=$(printf '%s\n' "$remote_output" | awk '{print $1}')
            [ "$remote_sha" = "$local_sha" ] || { echo "FAIL: sha256 mismatch local=$local_sha remote=$remote_sha" >&2; exit 1; }
            echo "PUSH_OK $remote_dir/$local_base sha256=$remote_sha"
        else
            echo "PUSH_OK $remote_dir/$local_base"
        fi
        ;;
    wsl-pull)
        [ "$#" -eq 2 ] || usage
        remote_path="$1"
        local_dir="$2"
        remote_parent=$(dirname -- "$remote_path")
        remote_base=$(basename -- "$remote_path")
        pull_line=$(transfer_command 'exec tar -C "$1" -czf - -- "$2"' "$remote_parent" "$remote_base")
        mkdir -p "$SCRIPT_DIR/../.local"
        archive=$(mktemp "$SCRIPT_DIR/../.local/wsl-pull.XXXXXXXX")
        trap 'rm -f -- "$archive"' EXIT
        printf '%s\n' "$pull_line" | wsl_transport >"$archive"
        python3 "$SCRIPT_DIR/elish_wsl_extract.py" "$archive" "$local_dir" "$remote_base"
        echo "PULL_OK $local_dir/$remote_base"
        ;;
    *)
        usage
        ;;
esac
