ELISH_LOCAL_WSL=0
if [[ -n ${WSL_DISTRO_NAME:-} && -z ${ELISH_WIN_HOST:-} ]]; then
    ELISH_LOCAL_WSL=1
    ELISH_PWSH='/mnt/c/Program Files/PowerShell/7/pwsh.exe'
    export PATH="$SCRIPT_DIR/../.local/wsl-tools:/usr/lib/llvm-20/bin:/usr/bin:$HOME/.local/share/UniXNU-elish/tools:$SCRIPT_DIR/wsl:$PATH"
    export PROJECT_DOC_LIBRARY_SCRIPTS="${PROJECT_DOC_LIBRARY_SCRIPTS:-$SCRIPT_DIR/../.local/wsl-tools/docs}"
    export PYTHONPATH="$SCRIPT_DIR/../.local/python-wsl${PYTHONPATH:+:$PYTHONPATH}"
    export PYTHONDONTWRITEBYTECODE=1
    export TMPDIR="$(cd -- "$SCRIPT_DIR/.." && pwd -P)/.local"
    if [[ $(id -un) != misaka || ${ELISH_WSL_USER:-misaka} != misaka || $WSL_DISTRO_NAME != Ubuntu || ! -x $ELISH_PWSH ]]; then
        echo 'Local HIL requires Ubuntu WSL, misaka and PowerShell 7' >&2
        exit 1
    fi
    python3 -B -c 'import sys; sys.exit(sys.version_info[:2] != (3, 12))' || exit 1
fi
