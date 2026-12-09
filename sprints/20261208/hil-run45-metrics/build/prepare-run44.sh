set -euo pipefail

project=/home/misaka/workspace/unixnu-elish-build
work="$project/build/sprint-hil-45-metrics"
cd "$project"
export GIT_OPTIONAL_LOCKS=0 GIT_NO_LAZY_FETCH=1 LC_ALL=C

protected() {
    local head status unstaged staged
    head=$(git -C wt-b2-persist rev-parse HEAD)
    status=$(git -C wt-b2-persist status --porcelain=v1 --untracked-files=all)
    unstaged=$(git -C UniXNU diff --binary --no-ext-diff | sha256sum)
    staged=$(git -C UniXNU diff --cached --binary --no-ext-diff | sha256sum)
    test "$head" = c581af28b1be8bb5b2e68ddf3bfb6106c57c1058
    test -z "$status"
    test "${unstaged%% *}" = 773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd
    test "${staged%% *}" = e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855
    printf 'wt_head=%s\nwt_status=clean\ncore_diff=%s\ncore_staged=%s\n' \
        "$head" "${unstaged%% *}" "${staged%% *}"
}

quota() {
    local bytes
    bytes=$(du -sx -B1 build | cut -f1)
    printf 'build_bytes=%s\n' "$bytes"
    test "$bytes" -le $((15 * 1024 * 1024 * 1024))
}

protected
quota
