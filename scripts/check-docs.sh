#!/usr/bin/env bash
set -euo pipefail

SCRIPT_DIR="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd -P)"
REPO_ROOT="$(cd -- "$SCRIPT_DIR/.." && pwd -P)"
SKILL_SCRIPTS="${PROJECT_DOC_LIBRARY_SCRIPTS:-$HOME/.agents/skills/project-doc-library/scripts}"
cd "$REPO_ROOT"

for checker in verify_project_docs.py lint_prose.py; do
    if [ ! -f "$SKILL_SCRIPTS/$checker" ]; then
        printf 'DOCS FAIL: missing %s/%s (set PROJECT_DOC_LIBRARY_SCRIPTS)\n' "$SKILL_SCRIPTS" "$checker" >&2
        exit 2
    fi
done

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

if grep -rnE "codex exec|fast_iteration|strict_dual_gate" AGENTS.md README.md NEXT_DAG_PLAN.md NEXT_DAG_PLAN.json docs .agents notes specs >&2; then
    printf 'DOCS FAIL: legacy cold-start or obsolete gate tier reference found\n' >&2
    exit 1
fi

DEVELOPER_DIR=/Library/Developer/CommandLineTools git diff --check
DEVELOPER_DIR=/Library/Developer/CommandLineTools git diff --cached --check
base=$(DEVELOPER_DIR=/Library/Developer/CommandLineTools git merge-base main HEAD)
if grep -rnE "codex exec|fast_iteration|strict_dual_gate" AGENTS.md README.md NEXT_DAG_PLAN.md NEXT_DAG_PLAN.json docs .agents notes specs >&2; then
    printf 'DOCS FAIL: legacy cold-start or obsolete gate tier reference found\n' >&2
    exit 1
fi

DEVELOPER_DIR=/Library/Developer/CommandLineTools git diff --check "$base..HEAD"
printf '%s\n' 'DOCS PASS (links, prose, headings, legacy paths and Git whitespace through branch history)'
