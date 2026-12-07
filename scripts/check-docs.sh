#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
SKILL_SCRIPTS=/Users/he/.agents/skills/project-doc-library/scripts
cd "$REPO_ROOT"

for legacy in HANDOFF.md sprints/20261130/AGENTS.md specs/.gitkeep .agents/notes/implemented/CLAUDE.md; do
    if [ -e "$legacy" ] || [ -L "$legacy" ]; then
        printf 'DOCS FAIL: legacy file exists: %s\n' "$legacy" >&2
        exit 1
    fi
done

python3 "$SKILL_SCRIPTS/verify_project_docs.py" --root "$REPO_ROOT" --lang zh \
    --scan-extra AGENTS.md --scan-extra README.md --scan-extra NEXT_DAG_PLAN.md \
    --scan-extra .agents --scan-extra notes --scan-extra specs
python3 "$SKILL_SCRIPTS/lint_prose.py" --root "$REPO_ROOT"

find AGENTS.md README.md NEXT_DAG_PLAN.md docs .agents notes specs -type f -name '*.md' -exec awk '
    function check(level) {
        if (heading && !content && level <= heading) {
            printf "Empty heading at %s:%d\n", file, number
            failed = 1
        }
    }
    FNR == 1 { check(0); heading = 0; fence = ""; front = ($0 == "---"); file = FILENAME }
    front { if (FNR > 1 && $0 == "---") front = 0; next }
    /^ ? ? ?(```|~~~)/ {
        delimiter = substr($0, index($0, "`") ? index($0, "`") : index($0, "~"), 1)
        if (fence == delimiter) { fence = ""; next }
        if (!fence) { fence = delimiter; content = 1 }
        next
    }
    fence { next }
    /^ ? ? ?#+([ \t]+|$)/ {
        match($0, /#+/)
        level = RLENGTH
        if (level > 6) { content = 1; next }
        check(level)
        heading = level
        number = FNR
        content = 0
        if ($0 ~ /^ ? ? ?#+[ \t]*$/) {
            printf "Missing heading text at %s:%d\n", file, number
            failed = 1
        }
        next
    }
    /^[ \t]*$/ { next }
    { content = 1 }
    END { check(0); exit failed }
' {} +

DEVELOPER_DIR=/Library/Developer/CommandLineTools git diff --check
DEVELOPER_DIR=/Library/Developer/CommandLineTools git diff --cached --check
printf '%s\n' 'DOCS PASS (links, prose, headings, legacy paths and Git whitespace)'
