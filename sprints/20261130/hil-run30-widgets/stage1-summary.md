# Stage 1 summary (candidate e9ecd2da)

- Candidate image: `e9ecd2da672af3762b94ed14927b0d8804947e58ff04f60ea7a76aff581a28c9`
- Kernel: `e5841d287b69170499f3bb7d18d09a98cae8f077296e485274cf0576a9f8bb89`
- Baseline (Run 26): `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`
- Recipe: `206861c6961be6982c0ae21f4772c4a25167f168e23b735ba1f5700cdd3f398e`
- `verify-release-invariants.py`: exit 0, `PASS (0 blocks)`; `preflight/report.json` verdict PASS / blocks 0.
- `pack-run27.py verify`: passed (artifact delta and cdhash delta exact).
- Protected WSL trees: wt-b2-persist `c581af28...` clean; UniXNU diff `773f342b...`, staged `e3b0c442...`.
- Fingerprints: changed set of 6, `images/kernel-fingerprints.json` == `inputs/reviewed-fingerprints.json`, candidate `e5841d28...`.

Build: Clang 24 under read-only `unshare` namespace, zero diagnostics, unresolved imports empty, no DIT, exports identical to trusted Run 30 kernel.
