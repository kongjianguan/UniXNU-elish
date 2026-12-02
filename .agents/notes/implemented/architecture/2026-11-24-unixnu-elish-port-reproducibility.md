# Agent Note: UniXNU elish reproducibility

Status: implemented

English | [中文](2026-11-24-unixnu-elish-port-reproducibility.zh.md)

## Problem

The port uses local modifications, offline binary patches and board artifacts whose provenance determines whether an image can be reconstructed and interpreted.

## Decision

Maintain the baseline, patch ledger and evidence links in the [architecture reference](../../../../docs/architecture.md), and preserve the exact commands and artifact checks in the [cookbook](../../../../docs/cookbook/reproducible_build_and_boot.md). Each new image records source revision, dirty changes, inputs, original and replacement bytes, build commands, hashes and observed results. Distinguish build verification from hardware evidence.

## Alternatives considered

The available records do not establish a documented alternative decision.

## Consequences

The source experiment and inputs must remain accessible. The [patch audit](../../../../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_RESTORE_AND_FULL_AUDIT_REPORT.md) records the six DIT offsets and bytes. The console entry at `0xfffffff00bf91ea8` and GUI hook at `0xfffffff00b9cdd44` apply only to the identified kernel. Hardware evidence for APFS root mounting, trust acceptance, PID 1 and display output remains outstanding.
