#!/usr/bin/env bash
# Deterministic SSH / WSL execution and binary-safe file transfer helper for UniXNU Elish.
# Avoids PowerShell profile GBK stderr noise, outer shell quoting bugs, CRLF corruption, and macOS AppleDouble files.
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
WIN_HOST="${ELISH_WIN_HOST:-Laptop-Misaka}"
WSL_USER="${ELISH_WSL_USER:-misaka}"
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=2)

usage() {
    printf '%s\n' 'Usage:' \
        '  elish-ssh.sh check' \
        '  elish-ssh.sh win-ps [command]' \
        '  elish-ssh.sh win-hil --run <run_id> --img <path> [--max-seconds 60..900] [--dry-run]' \
        '  elish-ssh.sh wsl-run [bash-command]' \
        '  elish-ssh.sh wsl-push <local> <wsl-dir>' \
        '  elish-ssh.sh wsl-pull <wsl-path> <dir>' >&2
    exit 2
}

run_win_ps() {
    local ps_code="$1"
    shift
    local -a options=("${SSH_OPTS[@]}")
    local enc stderr_path code
    if [ "$#" -gt 0 ]; then
        options=("$@")
    fi
    enc=$(printf '%s\n' "$ps_code" | python3 -c 'import base64, sys; print(base64.b64encode(sys.stdin.read().encode("utf-16le")).decode("ascii"))')
    mkdir -p "$SCRIPT_DIR/../.local"
    stderr_path=$(mktemp "$SCRIPT_DIR/../.local/win-ps.XXXXXXXX")
    if ssh -nT "${options[@]}" -- "$WIN_HOST" \
        "powershell -NoProfile -NonInteractive -EncodedCommand $enc" 2>"$stderr_path" | tr -d '\r'; then
        rm -f -- "$stderr_path"
    else
        code=$?
        cat "$stderr_path" >&2
        rm -f -- "$stderr_path"
        return "$code"
    fi
}

run_win_hil() (
    local run="" image="" max_seconds="" dry_run=0 sha ps_code owner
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
    max_seconds="${max_seconds:-300}"
    [[ "$max_seconds" =~ ^[1-9][0-9]{1,2}$ ]] && (( max_seconds >= 60 && max_seconds <= 900 )) || usage
    [[ "$run" =~ ^[A-Za-z0-9._-]{1,64}$ ]] || usage
    case "$(printf '%s' "$run" | tr '[:lower:]' '[:upper:]')" in
        *. | HIL.LOCK | HIL-STAGING.LOCK) usage ;;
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
    local -a upload=(scp -s -B "${hil_opts[@]}" -- "$image" "$WIN_HOST:/C:/hil-staging/$run/candidate.img")
    if [ "$dry_run" -eq 1 ]; then
        printf 'DRY RUN SHA-256 %s\n' "$sha"
        printf '%s\n' "$SCRIPT_DIR/elish-status.sh --gate --require-clean-hil"
        printf 'elish_win_hil.ps1 -Phase Prepare -Run %s\n' "$run"
        printf '%q ' "${upload[@]}"
        printf '\n'
        printf 'elish_win_hil.ps1 -Phase Run -Run %s -ExpectedSha256 %s -MaxSeconds %s\n' "$run" "$sha" "$max_seconds"
        printf "& 'D:\\\\devv\\\\UniXNU-elish\\\\hil-watchdog\\\\run_win_hil.ps1' -Serial 551038f4 -ImagePath C:\\\\hil-staging\\\\%s\\\\candidate.img -OutDir C:\\\\hil-runs\\\\%s -MaxSeconds %s -LockPath C:\\\\hil-runs\\\\hil.lock\n" "$run" "$run" "$max_seconds"
        printf 'elish_win_hil.ps1 -Phase Cleanup -Run %s on failure\n' "$run"
        return 0
    fi
    "$SCRIPT_DIR/elish-status.sh" --gate --require-clean-hil
    owner=$(python3 -c 'import uuid; print(uuid.uuid4().hex)')
    ps_code=$(cat "$SCRIPT_DIR/elish_win_hil.ps1")
    hil_phase() {
        local remote
        remote=$(printf "& {\n%s\n} -Phase %s -Run '%s' -Owner '%s' -ExpectedSha256 '%s' -MaxSeconds %s" \
            "$ps_code" "$1" "$run" "$owner" "$sha" "$max_seconds")
        run_win_ps "$remote" "${hil_opts[@]}"
    }
    trap 'if ! hil_phase Cleanup; then printf "FAIL: could not confirm staging cleanup for %s\n" "$run" >&2; fi' EXIT
    trap 'exit 129' HUP
    trap 'exit 130' INT
    trap 'exit 143' TERM
    hil_phase Prepare
    "${upload[@]}" </dev/null
    hil_phase Run
    trap - EXIT
)

transfer_command() {
    python3 -c 'import shlex, sys; print(shlex.join(["exec", "sh", "-c", sys.argv[1], "elish-transfer", *sys.argv[2:]]))' "$@"
}

wsl_transport() {
    [[ "$WSL_USER" =~ ^[a-zA-Z_][a-zA-Z0-9_-]*$ ]] || usage
    ssh -T "${SSH_OPTS[@]}" "$WIN_HOST" "wsl -u $WSL_USER -- bash -s" 2>/dev/null
}

run_wsl() {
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
            "$SCRIPT_DIR/elish-status.sh" --gate --require-clean-hil
        fi
        run_win_ps "$ps_code" </dev/null
        ;;
    win-hil)
        run_win_hil "$@"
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
