# UniXNU Elish offline wall clock

November 30, 2026 · iPadOS 17.7.11 (`21H461`)

| Deliverable | SHA-256 |
| --- | --- |
| [rtc-wallclock-fix.patch](rtc-wallclock-fix.patch) | `eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210` |
| [elish-rtc-sync](elish-rtc-sync), signed iOS 17 ARM64 executable | `20a644875a25ee469df36553d3d038f28e98189a54021b191547d04082012e45` |

## Boot and calibration

- The Run 7b and Run 8 button probe starts after XNU initializes the calendar. The device XNU patch series now calls `elish_rtc_probe` immediately before `IOKitInitializeTime`. Both rebuilt `bsd_init.o` files place those calls at offsets `0x5f0` and `0x5f4`. The probe initializes the existing Elish SPMI arbiter, then registers the Elish callbacks with `ArmDTPlatform`. [Calendar call sites](evidence/clock-call-sites.txt) · [Run 7b relocations](evidence/run7-calendar-call-order.txt) · [Run 8 relocations](evidence/run8-calendar-call-order.txt)
- The observer reads PM8150 SID `0`, peripheral `0x60`. With bit 7 set at `0x46`, it reads two little-endian snapshots of `0x48`–`0x4B`, accepts matching snapshots and retries mismatches up to four attempts. The RTC path uses only `elish_power_spmi_read`. It logs `[c3-rtc] pm8150 ctrl=0x%02x rtc=%u` through `elish_power_log`. `ArmDTPlatform` uses the valid counter at or above its build-time floor. [Elish device tree](evidence/elish-dts-rtc.txt) · [Driver disassembly](evidence/run8-ButtonProbe.disassembly.txt)
- The IORegistry root carries 64-bit `elish-pmic-rtc` and `elish-rtc-last-set` values. A continuous-clock timestamp accompanies the initial PMIC sample. The daemon advances that sample by elapsed whole seconds before applying the saved offset. It steps UTC forward for a difference above two seconds or backward for a difference above five seconds. An observed clock set takes precedence over boot restoration.
- On a system clock set, the kernel takes a fresh PMIC sample and publishes it with the UTC value as one IORegistry dictionary. The daemon checks this record once per second and once when terminating normally. It saves the pair and signed offset in `/private/var/preferences/elish-rtc-offset.dat` with a mode `0600` temporary file, file and directory `fsync`, and atomic rename. The daemon retains the previous calibration when its own boot restoration is the latest clock set. The loader rejects malformed offsets, missing or zero PMIC readings, counter regression and signed overflow.
- The job runs as root with `RunAtLoad=true` and `KeepAlive=false`. It writes to `/dev/console` and checks clock-setting permission with `settimeofday(NULL, NULL)`. The signed binary contains `com.apple.private.security.no-container` and `com.apple.private.settime`, the entitlement checked by this XNU syscall. [Kernel permission check](evidence/kernel-settimeofday.txt) · [Entitlement definition](evidence/kernel-time-entitlement.txt) · [Signed entitlements](evidence/signed-entitlements.plist)

## Offline verification

Run 7b source came from `wt-b2-persist/build/sprint-hil-07b/review-input-final/source`. Run 8 source came from `build/sprint-hil-08/review-input/source`. WSL Clang `24.0.0git` (`58c46bae21181fb4240cf964461bea738d96d50e`) compiled both patched snapshots with the Run 8 generated XNU headers and captured compile recipes. The isolated `bsd_init.c` compile used `-Wall -Wextra -Werror`, with the baseline cast, enum and signed-comparison diagnostics suppressed, and omitted the absent `EXPORT_HDRS/libsa` include directory. The exact arguments are in the evidence directory. [Compiler and tests](evidence/wsl-kernel-host.log) · [Run 7b source digests](evidence/run7-source.sha256) · [Run 8 source digests](evidence/run8-source.sha256)

| Check | Result and evidence |
| --- | --- |
| Run 7b and Run 8 patch application | `git apply --check` and actual application passed for the delivered patch and the nested XNU patch on both snapshots. The nested patch keeps the required unified-diff space before each context line’s original tab. [Run 7b outer](evidence/run7-patch-check.json) · [Run 7b XNU](evidence/run7-xnu-patch-check.json) · [Run 8 outer](evidence/run8-patch-check.json) · [Run 8 XNU](evidence/run8-xnu-patch-check.json) |
| Run 7b `ButtonProbe.o` | 0 errors, 0 warnings, 0 DIT. `94bf7fe8aa5d85521b4293d61d12af4a6d140f6909d9d96ceb56563078a5b745`. [Command](evidence/run7-ButtonProbe.json) |
| Run 7b `bsd_init.o` | 0 errors, 0 warnings, 0 DIT. `3e24b5b4287c6696bad4e093b80ff1eed3b2604299ad9b6cfc8ceaee13e56281`. [Command](evidence/run7-bsd_init.json) |
| Run 8 `ButtonProbe.o` | 0 errors, 0 warnings, 0 DIT. `bbd5ae9d8b639924d26572705960285d395878eb4a26ddd3c2a505eb15435f68`. [Command](evidence/run8-ButtonProbe.json) |
| Run 8 `bsd_init.o` | 0 errors, 0 warnings, 0 DIT. `9e94e5e8a5b206b6b4b857beab4b91813a2d8fd054f586689074d199adfcb997`. [Command](evidence/run8-bsd_init.json) |
| Run 8 kernel link | `NOUNDEFS`, zero undefined symbols, strong `_elish_rtc_probe`. SHA-256 `cf9fd6ec04a12cfd29626a6a99e8629dce5bfdf0ec2add92906bfdb4e2ccca5e`. [Linked Mach-O](evidence/run8-linked-kernel.txt) |
| iOS utility | WSL Clang 24 built with `-Werror`, zero errors and warnings. LLD linked for iOS 17.0 using SDK 17.5. Apple `codesign --verify --strict --verbose=4` passed on macOS. The ARM64 binary has a 4 KiB CodeDirectory page size and CDHash `6bbbaff2ec222101624fadb4f490dcabf4f8f481`. [Compile command](evidence/ios17-clang24.json) · [Build version](evidence/ios-build-version.log) · [Signature](evidence/codesign-verify.log) |
| Property lists | `plutil -lint` passed for the LaunchDaemon and entitlements. [Lint output](evidence/plutil.log) |
| Host tests | WSL GCC 13.3 with `-Werror` and UBSan passed the tests for stable and torn RTC reads, all four carry boundaries, positive and negative offsets, invalid counters, overflow, and correction thresholds. [Test source](work/test-rtc.c) · [Test output](evidence/host-tests.log) |
| LaunchDaemon packaging | Verified on preserved Run 7b and Run 8 payload copies. Each addon grew from 79 to 81 entries. The new entries are the plist and signed executable. The existing launchd cache and its signature were updated, and the new cache CDHash `9a4a92e4071de3c6b5db3b34fb38916a34cad7ed` and daemon CDHash appear in the owner trust module. The other five modules are byte-identical. [Run 7b unpack check](evidence/run7-packed-check.json) · [Run 8 unpack check](evidence/run8-packed-check.json) |
| Source isolation | Builds and tests ran in WSL `/tmp/elish-rtc-offline.ubTMVlER`. The source trees, SDK and protected originals were mounted read-only during compilation. The protected checkout status, HEAD and diff digests matched before and after. Apple signing and plist lint ran on the Mac using copied artifacts. [Mounts](evidence/verify-read-only-mounts.txt) · [Run 7b input mounts](evidence/run7-source-mounts.txt) · [Run 8 input mounts](evidence/run8-source-mounts.txt) · [Before](evidence/verify-protected-before.txt) · [After](evidence/verify-protected-after.txt) |

An independent read-only review found no blocking issues in the boot hook, PMIC observer access, or IORegistry calibration pair. The WSL compilation and relocation records establish the patched call order in the actual kernel objects.

## Packaging and verification boundary

Apply the patch to a Run 7b or Run 8 device-source copy. Build the kernel with its device XNU patch series. After compiling and signing the utility, use the included packer on the matching sprint payload directory. The output directory receives the updated addon and trust bundle for the image assembly step.

```sh
python3.12 -B scripts/pack-elish-rtc-sync.py \
  "$baseline_payload" "$signed_rtc_sync" "$unixnu_scripts" "$output_payload"
```

The two repacked payload pairs and linked Run 8 kernel are in the WSL work directory. The commands and their outputs are available with the report. [WSL preparation](work/prepare-wsl.sh) · [Build wrapper](work/run-wsl.sh) · [Build verification](work/verify-wsl.py) · [Apple signing](work/sign-local.sh) · [Pack verification](work/inspect-packed.py) · [Run 7b pack log](evidence/run7-pack.log) · [Run 8 pack log](evidence/run8-pack.log)

Physical offline boot, PMIC observer access, launchd execution and persistence across reboot remain unverified. If the PMIC counter is below the build-time floor, accurate offline UTC requires a previous successful calibration. On a first boot in that state, a valid clock set from `timed` or a manual `settimeofday` supplies the UTC anchor. Gradual clock adjustments alone do not produce a new calibration record.
