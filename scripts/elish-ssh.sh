#!/usr/bin/env bash
# Deterministic SSH / WSL execution and binary-safe file transfer helper for UniXNU Elish.
# Avoids PowerShell profile GBK stderr noise, outer shell quoting bugs, CRLF corruption, and macOS AppleDouble files.
set -euo pipefail

WIN_HOST="${ELISH_WIN_HOST:-Laptop-Misaka}"
WSL_USER="${ELISH_WSL_USER:-misaka}"
SSH_OPTS=(-o BatchMode=yes -o ConnectTimeout=5 -o ServerAliveInterval=5 -o ServerAliveCountMax=2)

usage() {
    cat <<'EOF' >&2
Usage:
  elish-ssh.sh check
  elish-ssh.sh win-ps [command]             # runs PowerShell -NoProfile -EncodedCommand (or reads stdin)
  elish-ssh.sh wsl-run [bash-command]       # runs bash on WSL via stdin (or reads stdin)
  elish-ssh.sh wsl-push <local> <wsl-dir>   # COPYFILE_DISABLE=1 tar.gz|base64 push + verify
  elish-ssh.sh wsl-pull <wsl-path> <dir>    # tar.gz|base64 pull into local dir
EOF
    exit 2
}

run_win_ps() {
    local ps_code="$1"
    local enc
    enc=$(python3 -c 'import base64, sys; print(base64.b64encode(sys.stdin.read().encode("utf-16le")).decode("ascii"))' <<<"$ps_code")
    ssh "${SSH_OPTS[@]}" "$WIN_HOST" "powershell -NoProfile -NonInteractive -EncodedCommand $enc" 2>/dev/null | tr -d '\r'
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
        win_ok=$(run_win_ps 'Write-Output "WIN_OK"' || true)
        [ "$win_ok" = "WIN_OK" ] || { echo "FAIL: cannot reach $WIN_HOST" >&2; exit 1; }
        wsl_ok=$(run_wsl 'echo WSL_OK' || true)
        [ "$wsl_ok" = "WSL_OK" ] || { echo "FAIL: cannot reach WSL ($WSL_USER) on $WIN_HOST" >&2; exit 1; }
        echo "OK host=$WIN_HOST wsl_user=$WSL_USER"
        ;;
    win-ps)
        if [ "$#" -gt 0 ]; then
            run_win_ps "$*"
        else
            run_win_ps "$(cat)"
        fi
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
