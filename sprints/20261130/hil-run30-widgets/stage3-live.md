# Stage 3 + live HIL (candidate e9ecd2da)

Stage 3 pre-boot verify (enhanced to bind Stage 2 PASS + candidate/kernel/baseline/recipe + both protected trees): PASS.

Temporary `fastboot boot`:
- `temporary_boot_sent=True sha256=e9ecd2da...`; fastboot boot accepted ("Booting OKAY", 5.05 s).
- Tablet booted the candidate and ran; `cdc.log` (186280 bytes) shows no panic and live subsystems: touch-fw verified, pogo USB xHCI running, `[elish-debug] devfs /dev/elish_dbg ready`, battery 99%, `[c3-gui] clients=6`, backlight set, `[c3-wifi] elish: board file bd_k81a.elf`, `[wifi-ajtrace] aks securityd sel=7 rc=0`, `[wifi-ajtrace] visible .../org.unixnu.elish.wifi-prefs-summary.plist rc=0`, `[c3-open] backboardd`.

LIVE GUI capture: NOT obtained.
- EDBG command channel did not answer: `capture-widgets.py` and a manual retry failed "USB CDC did not become ready" (155 s); corrected 40 s ping probe on VID_1209&PID_0001 (COM12) returned READY False. Console text streamed, framed command/pong server silent. `screenshot`/`screenshot-crop`/`tap`/`swipe`/`ifconfig`/`ls`/`pluginkit`/`stat`/`ps`/`reboot` unavailable.
- Therefore no `widgets-home.png`, `widget-crop-*.png`, `home-page2.png`, `restored-app-1.png`, `restored-app-2.png`; no restored `.app` count/list; no pluginkit widget list; no `ps` processes; no measured Wi-Fi en0 timing; no kernel printf lines for staged-apps/ls-store (they print only on error).
- `[c3-display] sent=0 ... refresh=0` in sampled intervals; on-screen widget rendering not confirmed.

Cleanup: device returned to fastboot on its own; `fastboot_back=true`, `staged_image_exists=false`, `lock_exists=false`, `551038f4 fastboot`; `PS_EXIT=0`.

Evidence: `.local/elish-display/mac-night-cache/run30-widgets-live/live/{cdc.log,boot.stderr,boot.stdout,stage3.txt,return.json}`.
