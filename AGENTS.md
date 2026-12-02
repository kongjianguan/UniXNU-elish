# UniXNU Elish Workspace Rules and Constraints

All build, packaging, audit, reverse-engineering, and HIL tasks for Xiaomi Pad 5 Pro (`elish`, SM8250, iPadOS 17.7.11 `21H461`) must strictly obey the following hard constraints.

## 1. Hardware (`551038f4`) and Windows `D:` Drive Policy

- **Default HIL uses temporary `fastboot boot`**: Invoke `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1` read-only for `551038f4`.
- **`fastboot flash` policy**: `fastboot flash` is permitted **only after** the target image has passed full offline preflight and live verification confirming there are no functional issues, and with explicit user approval.
- **Zero writes to Windows `D:`**: Never write any files to `D:`. Only read-only invocation of `D:\devv\UniXNU-elish\hil-watchdog\run_win_hil.ps1` is allowed.
- **HIL staging and log paths**: Always use `C:\hil-staging\<run>\` and `C:\hil-runs\<run>\`, and explicitly pass `-LockPath C:\hil-runs\hil.lock`.
- **Staging cleanup**: Immediately after confirming `fastboot_back=True`, delete the staged `.img` inside `C:\hil-staging\<run>\`.

## 2. WSL Storage Quota and Auto-Cleanup

- **WSL `ext4.vhdx` real disk usage**: `SizeOnDisk` / `GetCompressedFileSizeW` must stay `<= 220 GiB`.
- **WSL build quota**: `/home/misaka/workspace/unixnu-elish-build/build/` total usage must stay `<= 15 GiB`. Prefer in-place incremental reuse.
- **Automatic cleanup**: Whenever `build/` approaches or hits the `15 GiB` red line, automatically remove obsolete/completed historical build directories (retaining active or unmerged tracks) and run `fstrim`.

## 3. Protected WSL Source Trees (Strictly Read-Only)

Never modify either protected WSL tree (verify before and after every build/pack):

- `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist`
  - `HEAD = c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`
  - `git status` empty
- `/home/misaka/workspace/unixnu-elish-build/UniXNU`
  - `git diff --binary | sha256sum = 773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`
  - staged diff empty (`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`)

## 4. Mandatory Pre-Boot Dual Gate

Before booting any candidate image on `551038f4`, both gates must pass (see `.agents/skills/elish-release-preflight/SKILL.md`):

1. **Stage 1 (Deterministic invariants)**: `verify-release-invariants.py` exits `0` with `PASS (0 blocks)`.
2. **Stage 2 (Independent read-only audit)**: Fresh `codex exec --sandbox read-only --ephemeral` outputs `PASS (0 BLOCKs)`.
3. **Stage 3 (Orchestrator verification)**: Re-check candidate/baseline/recipe SHA-256 and protected WSL tree hashes immediately before staging/booting.

## 5. Mac Repository Layout

- Tracked in Git: `AGENTS.md`, `README.md`, `docs/`, `notes/`, `specs/`, `.agents/`, `sprints/` (pure-text patches, reports, verdicts, ABI specs only).
- Gitignored local cache: `.local/` (holds large binary artifacts, donor `dyld_shared_cache_arm64`, HIL logs, and historical staging archives).

## 6. Upstream Research and iPadOS Code Wiki

- **Proactively search GitHub and the web**: Before debugging unfamiliar subsystems or writing drivers from scratch, actively check GitHub for existing UniXNU (`elish`, `SM8250`, `pipa`, `sheng`, `gts7xlwifi`, `AdrenoMetal`, `QcaBluetooth`, `ath12k`) commits, PRs, forks, and upstream fixes. Maintain periodic upstream watch notes under `notes/upstream-github-watch.md`.
- **Cross-reference the iPadOS Code Wiki**: Consult `/Users/he/workspace/git_repo/iPadOS-21H461-wiki` as the single source of truth for `21H461` userspace/framework/IOKit contracts instead of re-disassembling from scratch.

