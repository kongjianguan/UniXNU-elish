# Console entry bypass investigation

English | [中文](2026-11-24-console-stub-investigation.zh.md)

A GUI renderer was placed inside `_initialize_screen`, while an observed screen retained the DarwinBoot green bar and log. The recorded hardware attempts did not capture a live call trace or establish which image was running, so the screen symptom has no confirmed runtime cause.

Static inspection of the named DIT-fixed kernel shows `_arm_init` calling `_PE_create_console` at `0xfffffff00bfcf144`; the callee at `0xfffffff00bf91ea8` contains `mov w0, #0; ret`. An earlier offline bypass experiment introduced those bytes and the DIT build retained them. Therefore this image cannot reach `_initialize_screen` through that normal call. The bypass experiment recorded `hardware_tested: false`. See the [history](../../tasks/unixnu_hw_probe_execve_launchd/CONSOLE_STUB_HISTORY_AND_SOLUTION_REPORT.md) and [call-path evidence](../../tasks/unixnu_hw_probe_execve_launchd/PE_CONSOLE_AND_CACHE_REPORT.md).

Record each image's input hashes, changed addresses, original and replacement bytes, and resulting hashes. Before placing a hook, inspect every call from `_arm_init` to the target in that exact image; then verify invocation and visible output on the device. The normal console path establishes the framebuffer mapping and state described in the [display reference](../subsystems/display.md).
