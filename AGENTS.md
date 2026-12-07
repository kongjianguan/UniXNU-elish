# UniXNU Elish Workspace Rules and Constraints

All build, packaging, audit, reverse-engineering, and HIL tasks for Xiaomi Pad 5 Pro (`elish`, SM8250, iPadOS 17.7.11 `21H461`) must strictly obey the following hard constraints.

## 0. Auto-Injected Live State and SSH Transport

- **Runtime-injected ground truth**: `.agents/hooks.json` (Antigravity) and `.codex/hooks.json` (Codex) inject live `551038f4` fastboot/USB/LAN state, protected WSL tree integrity, storage quotas, and Windows HIL staging/lock status automatically (`[ELISH_STATE]` on first turn/compaction, `[ELISH_DELTA]` on change, `0` tokens when unchanged). Always trust the latest injected state over prior memory.
- **Manual fallback**: Only when `[ELISH_STATE]` is completely absent from context (e.g., runtimes without project hooks such as `dsh` or Cursor), run `./scripts/elish-status.sh` once manually.
- **Deterministic Windows/WSL transport**: Use `./scripts/elish-ssh.sh` (`check`, `win-ps`, `wsl-run`, `wsl-push`, `wsl-pull`) instead of raw `ssh`/`tar`.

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
- **Mac repository quota**: Total disk usage of `/Users/he/workspace/git_repo/UniXNU-elish` must stay `<= 30 GiB`. Whenever usage approaches `30 GiB`, automatically remove obsolete historical binary and staging caches under `.local/`, retaining active donors, `dsc-21H461`, `wifid`, `WidgetRenderer_Default`, `debug-token.txt`, active sprint evidence, and `mac-night-cache`.

## 3. Protected WSL Source Trees (Strictly Read-Only)

Never modify either protected WSL tree (verify before and after every build/pack):

- `/home/misaka/workspace/unixnu-elish-build/wt-b2-persist`
  - `HEAD = c581af28b1be8bb5b2e68ddf3bfb6106c57c1058`
  - `git status` empty
- `/home/misaka/workspace/unixnu-elish-build/UniXNU`
  - `git diff --binary | sha256sum = 773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd`
  - staged diff empty (`e3b0c44298fc1c149afbf4c8996fb92427ae41e4649b934ca495991b7852b855`)

## 4. Tiered Pre-Boot Gate Policy

Before booting any candidate image on `551038f4`, follow the tiered gate policy (see `.agents/skills/elish-release-preflight/SKILL.md`):

- **Fast-Iteration Tier (temporary `fastboot boot` `-debug-hil.img` experiments only)**:
  - Eligible ONLY when changes are confined to userspace Metal/GPU/debug tooling or read-only / non-destructive kernel logic (ZERO changes to persistent Data APFS writes/deletes/migrations, UFS/PMIC/power-rail/PCIe low-level control, or release flashing).
  - Required gates: **Stage 1** (`verify-release-invariants.py` exits `0` with `PASS (0 blocks)`) + **Stage 3** (candidate/baseline/recipe SHA-256 and protected WSL tree hash verification). Stage 2 independent audit may be skipped for speed.
- **Strict Dual-Gate Tier (mandatory for all high-risk, milestone, and release builds)**:
  - Mandatory for ANY change touching persistent Data partition writes/deletes/migrations (e.g., `staged_system_apps`, `native_ls_store_drop`, Data addon installer), UFS/PMIC/power/PCIe hardware layers, milestone merge candidates, and any `-nodog.img` / `fastboot flash` release candidate.
  - Required gates:
    1. **Stage 1 (Deterministic invariants)**: `verify-release-invariants.py` exits `0` with `PASS (0 blocks)`.
    2. **Stage 2 (Independent read-only audit)**: Fresh `codex exec --sandbox read-only --ephemeral` outputs `PASS (0 BLOCKs)`.
    3. **Stage 3 (Orchestrator verification)**: Re-check candidate/baseline/recipe SHA-256 and protected WSL tree hashes immediately before staging/booting.

## 5. Mac Repository Layout

- Tracked in Git: `AGENTS.md`, `README.md`, `scripts/`, `docs/`, `notes/`, `specs/`, `.agents/`, `sprints/` (pure-text patches, reports, verdicts, ABI specs only).
- Gitignored local cache: `.local/` (holds large binary artifacts, donor `dyld_shared_cache_arm64`, HIL logs, and historical staging archives).

## 6. Upstream Research and iPadOS Code Wiki

- **Proactively search GitHub and the web**: Before debugging unfamiliar subsystems or writing drivers from scratch, actively check GitHub for existing UniXNU (`elish`, `SM8250`, `pipa`, `sheng`, `gts7xlwifi`, `AdrenoMetal`, `QcaBluetooth`, `ath12k`) commits, PRs, forks, and upstream fixes. Maintain periodic upstream watch notes under `notes/upstream-github-watch.md`.
- **Cross-reference the iPadOS Code Wiki**: Consult `/Users/he/workspace/git_repo/iPadOS-21H461-wiki` as the single source of truth for `21H461` userspace/framework/IOKit contracts instead of re-disassembling from scratch.

## 7. Porting Philosophy and Performance North Star

- **OS and kernel porting mindset (no per-app whack-a-mole)**: Treat this project as an OS and kernel port, not an application-patching exercise. Never accumulate per-app whitelists, blacklists, or one-off workarounds when an underlying OS, kernel, driver, sandbox, Jetsam, display, or system-service contract is misaligned.
- **Minimal work, maximum generality (once-and-for-all fixes)**: Prefer the smallest, cleanest system-level change that solves an entire class of failures permanently across all built-in and future third-party apps, widgets, and daemons.
- **Real-iPad-or-better performance bar**: The target hardware (Xiaomi Pad 5 Pro: SM8250 / Snapdragon 870, Adreno 650, 6 GiB RAM, 120 Hz panel) exceeds the stock J120 (`21H461`) baseline. Aim for smoothness, frame pacing (portrait and landscape), memory stability, and responsiveness that match or exceed a real iPad—eliminating avoidable copies, stalls, cache misses, and memory bloat in the kernel and graphics/display stack.


