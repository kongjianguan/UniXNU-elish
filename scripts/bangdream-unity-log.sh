#!/usr/bin/env bash
set -euo pipefail
dump=${1:?usage: bangdream-unity-log.sh RAW_HEXDUMP OUT}
out=${2:?missing output directory}
mkdir -p "$out"
work=$(mktemp -d .local/p2-work/unity-log.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
export LC_ALL=C
unity=0BB40E9A-E8B3-3534-91ED-FD1ADA749B25
plugin=4C4C4441-5555-3144-A105-951F35DDDD21
rg -q '^ +Chunks: +[0-9,]+$' "$dump"
rg -a -B10 "load addr.*$unity" "$dump" | rg 'pid :|load addr.*0BB40E9A' | paste - - | sort -u >"$work/loads"
hex_text() {
    rg '^0[0-9a-f]+:' | cut -c11-57 | xxd -r -p | tr '\000' '\n'
}
rg -a -U "^tp .*log .*[(]absolute.*\n(pubdata:.*\n)?(0[0-9a-f]+: .*\n)+([ ]+thread:.*\n)?( +time:.*\n)?( +walltime:.*\n)? +location:.*\n +image uuid: +$plugin" "$dump" |
    hex_text | strings -n 10 | rg '^proc=BanGDream pid=' >"$work/devices"
for pid in 262 406 270 495; do
    load=$(rg "pid : $pid[[:space:]]" "$work/loads" | rg -o '0x[0-9a-f]+')
    pc=$(printf '0x%x' "$((load + 72056))")
    file="$out/pid-$pid.log"
    rg "pid : $pid[[:space:]]" "$work/loads" >"$file"
    printf 'NativeAdrenoMetal %s\n' "$plugin" >>"$file"
    rg " pid=$pid " "$work/devices" | perl -pe 's{cache=/\S+}{cache=[path]}g' >>"$file"
    printf 'UnityFramework pc=%s fmt:0x11978\n' "$pc" >>"$file"
    rg -a -U "^privdata:.*\n(0[0-9a-f]+: .*\n)*0[0-9a-f]+: .*location:.*pc:$pc fmt:0x11978 dynamic\n +image uuid: +$unity" "$dump" |
        hex_text | rg -a '^(GfxDevice:|Initializing Metal device caps:|    Renderer:|    Version:|Initialize engine version:|TitleController:|master data load error[.]|CE[.]MasterDataManager:|CE[.]WordingManager:|WordingSetter:|LicenceLabel:)' >>"$file"
    rg -q '^Initialize engine version:' "$file"
done
