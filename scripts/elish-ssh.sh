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
        '  elish-ssh.sh win-hil --run <run_id> --img <path> [--dry-run]' \
        '  elish-ssh.sh wsl-run [bash-command]' \
        '  elish-ssh.sh wsl-push <local> <wsl-dir>' \
        '  elish-ssh.sh wsl-pull <wsl-path> <dir>' >&2
    exit 2
}

run_win_ps() {
    local ps_code="$1"
    local enc stderr_path code
    enc=$(printf '%s\n' "$ps_code" | python3 -c 'import base64, sys; print(base64.b64encode(sys.stdin.read().encode("utf-16le")).decode("ascii"))')
    mkdir -p "$SCRIPT_DIR/../.local"
    stderr_path=$(mktemp "$SCRIPT_DIR/../.local/win-ps.XXXXXXXX")
    if ssh -T "${SSH_OPTS[@]}" "$WIN_HOST" \
        "powershell -NoProfile -NonInteractive -EncodedCommand $enc" 2>"$stderr_path" | tr -d '\r'; then
        rm -f -- "$stderr_path"
    else
        code=$?
        cat "$stderr_path" >&2
        rm -f -- "$stderr_path"
        return "$code"
    fi
}

run_win_hil() {
    local run="" image="" dry_run=0 sha ps_code
    while [ "$#" -gt 0 ]; do
        case "$1" in
            --run ) [ "$#" -ge 2 ] && [ -z "$run" ] || usage; run="$2"; shift ;;
            --img ) [ "$#" -ge 2 ] && [ -z "$image" ] || usage; image="$2"; shift ;;
            --dry-run ) dry_run=1 ;;
            * ) usage ;;
        esac
        shift
    done
    [[ "$run" =~ ^[a-zA-Z0-9][a-zA-Z0-9_-]{0,63}$ ]] || usage
    case "$(printf '%s' "$run" | tr '[:lower:]' '[:upper:]')" in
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
    sha=$(shasum -a 256 <"$image" | awk '{print $1}')
    if [ "$dry_run" -eq 1 ]; then
        printf 'DRY RUN SHA-256 %s\n' "$sha"
        printf '%s\n' "$SCRIPT_DIR/elish-status.sh --gate --require-clean-hil"
        printf 'Stage C:\\hil-staging\\%s\\candidate.img and verify SHA-256\n' "$run"
        printf "& 'D:\\\\devv\\\\UniXNU-elish\\\\hil-watchdog\\\\run_win_hil.ps1' -Serial 551038f4 -ImagePath C:\\\\hil-staging\\\\%s\\\\candidate.img -OutDir C:\\\\hil-runs\\\\%s -MaxSeconds 300 -LockPath C:\\\\hil-runs\\\\hil.lock\n" "$run" "$run"
        printf 'When fastboot_back=True remove C:\\hil-staging\\%s\\*.img\n' "$run"
        return 0
    fi
    "$SCRIPT_DIR/elish-status.sh" --gate --require-clean-hil
    ps_code=$(printf "\$run = '%s'\n\$expectedSha = '%s'\n" "$run" "$sha"
        cat "$SCRIPT_DIR/elish_win_hil.ps1")
    run_win_ps "$ps_code" <"$image"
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
        printf '%s' "$ps_code" | python3 "$SCRIPT_DIR/elish_win_ps_guard.py"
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
        local_parent=$(dirname "$local_path")
        local_base=$(basename "$local_path")
        local_sha=""
        if [ -f "$local_path" ]; then
            local_sha=$(shasum -a 256 "$local_path" | awk '{print $1}')
        fi
        remote_dir_q=$(printf '%q' "$remote_dir")
        local_base_q=$(printf '%q' "$local_base")
        COPYFILE_DISABLE=1 tar -C "$local_parent" -czf - "$local_base" | base64 | tr -d '\r\n' | \
            ssh "${SSH_OPTS[@]}" "$WIN_HOST" "wsl -u $WSL_USER -- bash -lc 'mkdir -p $remote_dir_q && base64 -d | tar -C $remote_dir_q -xzf -'" 2>/dev/null
        if [ -n "$local_sha" ]; then
            remote_sha=$(run_wsl "sha256sum $remote_dir_q/$local_base_q | awk '{print \$1}'")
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
        mkdir -p "$local_dir"
        remote_parent=$(dirname "$remote_path")
        remote_base=$(basename "$remote_path")
        remote_parent_q=$(printf '%q' "$remote_parent")
        remote_base_q=$(printf '%q' "$remote_base")
        ssh "${SSH_OPTS[@]}" "$WIN_HOST" "wsl -u $WSL_USER -- bash -lc 'tar -C $remote_parent_q -czf - $remote_base_q | base64 -w0'" 2>/dev/null | \
            tr -d '\r\n' | base64 -d | tar -C "$local_dir" -xzf -
        echo "PULL_OK $local_dir/$remote_base"
        ;;
    *)
        usage
        ;;
esac
