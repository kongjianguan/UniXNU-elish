#!/usr/bin/env bash
set -euo pipefail
dump=${1:?usage: bangdream-unity-log.sh RAW_HEXDUMP PID_NDJSON OUT}
index=${2:?missing log show index}
out=${3:?missing output directory}
mkdir -p "$out"
work=$(mktemp -d .local/p2-work/unity-log.XXXXXXXX)
trap 'rm -rf "$work"' EXIT
export LC_ALL=C
unity=0BB40E9A-E8B3-3534-91ED-FD1ADA749B25
plugin=4C4C4441-5555-3144-A105-951F35DDDD21
app=DEDDA704-8969-3E97-949B-5BE57ECFF4E4
rg -q '^ +Chunks: +[0-9,]+$' "$dump"
jq -r --arg app "$app" --arg unity "$unity" --arg plugin "$plugin" '
    select(.processImageUUID == $app and (.senderImageUUID == $plugin or
           (.senderImageUUID == $unity and .senderProgramCounter == 72056))) |
    [.processID, .bootUUID, .senderImageUUID, .machTimestamp] | @tsv' "$index" >"$work/index"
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
    rg "^$pid[[:space:]]" "$work/index" >"$work/events"
    boot=$(cut -f2 "$work/events" | sort -u)
    [[ $boot =~ ^[0-9A-F-]{36}$ ]]
    [[ $(rg -c "$plugin" "$work/events") == 1 && $(rg -c " pid=$pid " "$work/devices") == 1 ]]
    printf 'pid=%s boot=%s app=%s\n' "$pid" "$boot" "$app" >"$file"
    printf 'NativeAdrenoMetal %s\n' "$plugin" >>"$file"
    rg " pid=$pid " "$work/devices" | perl -pe 's{cache=/\S+}{cache=[path]}g' >>"$file"
    rg -a -U "^privdata:.*\n(0[0-9a-f]+: .*\n)*0[0-9a-f]+: .*\n? +location: +pc:$pc fmt:0x11978 dynamic\n +image uuid: +$unity" "$dump" >"$work/messages"
    count=$(rg -c '^privdata:' "$work/messages")
    [[ $count == "$(rg -c "$unity" "$work/events")" ]]
    printf 'UnityFramework %s load=%s pc=%s fmt:0x11978 messages=%s\n' "$unity" "$load" "$pc" "$count" >>"$file"
    hex_text <"$work/messages" | rg -a '^(GfxDevice:|NullGfxDevice:|Initializing Metal device caps:|    Renderer:|    Version:|Initialize engine version:|TitleController:|master data load error[.]|CE[.]MasterDataManager:|CE[.]WordingManager:|WordingSetter:|LicenceLabel:)' >>"$file"
    rg -q '^Initialize engine version:' "$file"
done
