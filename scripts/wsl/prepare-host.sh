#!/usr/bin/env bash
set -euo pipefail
SCRIPT_DIR=$(cd -- "$(dirname -- "$0")/.." && pwd -P)
source "$SCRIPT_DIR/wsl/host.sh"
(( ELISH_LOCAL_WSL )) || exit 2
cd "$SCRIPT_DIR/.."
exec 9<scripts/elish_disk.py
python3 -B scripts/elish_disk.py --guard --profile no-pull --peak-mib 128
mkdir -p .local/wsl-tools
cd .local/wsl-tools
tool_dir=$PWD
work=$(mktemp -d "$tool_dir/setup.XXXXXXXX")
trap 'rm -rf -- "$work"' EXIT
fetch_tool() {
    local url=$1 file=$2 digest=$3
    if [[ ! -e $file ]]; then
        curl -fsSL --proto '=https' --proto-redir '=https' "$url" -o "$work/download"
        echo "$digest  $work/download" | sha256sum --check -
        mv -n -- "$work/download" "$file"
    fi
    echo "$digest  $file" | sha256sum --check -
}
fetch_tool https://github.com/indygreg/apple-platform-rs/releases/download/apple-codesign/0.29.0/apple-codesign-0.29.0-x86_64-unknown-linux-musl.tar.gz apple-codesign-0.29.0.tar.gz dbe85cedd8ee4217b64e9a0e4c2aef92ab8bcaaa41f20bde99781ff02e600002
fetch_tool https://mirrors.aliyun.com/ubuntu/pool/main/libz/libzstd/zstd_1.5.5+dfsg2-2ubuntu0.1_amd64.deb zstd.deb b4b2eb8543555897d07fa90c7804fc697d905d6535ffdedfb622266186ab9b84
tar xzf apple-codesign-0.29.0.tar.gz -C "$work" --strip-components=1 apple-codesign-0.29.0-x86_64-unknown-linux-musl/rcodesign
dpkg-deb --fsys-tarfile zstd.deb | tar xf - -C "$work" --strip-components=3 ./usr/bin/zstd
for tool in zstd rcodesign; do
    if [[ ! -e $tool ]]; then mv -n "$work/$tool" "$tool"; else cmp "$work/$tool" "$tool"; fi
    "./$tool" --version
done
revision=0ec83643b3844e790a8bfd9d6b798423d9c60c9f
if [[ ! -d project-doc-library ]]; then
    git init -q project-doc-library
    git -C project-doc-library fetch --depth 1 https://github.com/kongjianguan/project-doc-library.git "$revision"
fi
mkdir -p docs references
for checker in verify_project_docs.py lint_prose.py template_integrity.py; do
    git -C project-doc-library show "$revision:skills/project-doc-library/scripts/$checker" >"$work/$checker"
done
patch -d "$work" -p1 -F0 -f -i "$SCRIPT_DIR/wsl/project-doc-library-zh.patch"
git -C project-doc-library show "$revision:skills/project-doc-library/references/template-manifest.json" >"$work/template-manifest.json"
install -m 0644 "$work/"*.py docs/
install -m 0644 "$work/template-manifest.json" references/
python3 -B docs/verify_project_docs.py --help
llvm-otool-20 --version
fsck.fat --help 2>&1 | sed -n '1,2p'
