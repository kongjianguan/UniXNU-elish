---
name: elish-release-preflight
description: Run the three release checks for Elish b2-persist images before release staging or boot. Use for rebuilt kernels, GPU and Wi-Fi binaries, audio overlays, launchd policy, and ADT changes.
---

# Elish release preflight

Use the assigned `wt-b2-persist` checkout and its `release-recipe.toml`. Use `./scripts/elish-ssh.sh` for WSL execution and transfers. Treat the protected UniXNU core, other worktrees, previous images, and original donor files as read-only. Keep scratch files in the worktree's ignored build directory. Release preflight grants no hardware or publishing authorization.

## Stage 1. Builder

Apply each component's pinned sources and ordered patches from the recipe. Record the inputs from the build as they are used. Produce an image-bound JSON receipt with `image_sha256`, `recipe_sha256`, and `components`. For each recipe component supply `source_pins`, `artifact_sha256`, `patches`, and `scripts`. Each ordered input is an object with `id` and `sha256`. Capture the source and application evidence during the build and retain it with the receipt.

Use Python 3.11 or later, Android `unpack_bootimg`, mtools, dosfstools, and LLVM 18 `llvm-nm` and `llvm-objdump`.

```sh
python3.12 scripts/verify-release-invariants.py "$candidate" \
  --baseline "$previous_release" \
  --provenance "$build_receipt" \
  --dyld-cache-dir "$original_21H461_cache" \
  --output build/release-preflight
```

Require exit zero and `PASS` in `report.md` and `report.json`. Retain both. Use the recipe's `-nodog.img` naming contract for the zero-watchdog variant. Review any change to a kernel function fingerprint against its source, control flow and disassembly before updating the recipe. Keep evidence of an actual mount or boot with the separately authorized run that observes it.

## Stage 2. Independent Auditor

Start a fresh Codex session with read-only access to just the semantic diff, invariant reports, and target binaries. Supply no builder conclusions. Ask the auditor to check for dropped patches, dead flags, unverified text fixups, launchd no-ops, shadowed plugins, and unintended regressions. Require an explicit `PASS` with zero `BLOCK`s. Return every block to the builder and repeat both stages on the resulting candidate.

## Stage 3. Orchestrator

Immediately before staging or booting, verify that the exact image and baseline SHA-256 values match the reports, the recipe SHA-256 matches the receipt, and the target has both approvals. Confirm the protected core diff hash and empty staged diff. Require explicit authorization for the staging destination or hardware action. Retain the gate and auditor evidence with the release.

For a run that measures boot time and frame spacing, run `scripts/elish-run-metrics.py` on the captured serial log with the agreed budgets and retain the JSON beside the gate evidence. A non-zero exit rejects the run for that release.
