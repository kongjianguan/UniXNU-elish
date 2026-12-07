# Elish release preflight

**PASS (0 blocks)**

- Recipe SHA-256 `b3a1ee21b9386b0b1a8345a9cb85237733cca2ef9d946c3ae0a9d5d3419942f9`
- Target `elish-v2-b2-persist-v4-sprint-hil-44-os-perf-nodog.img` SHA-256 `e1935d10a59bc2171d04166acaaffa7504394f6e20441cd3e261869adca39b03`
- Baseline `elish-v2-b2-persist-v4-sprint-hil-26-gfx-wifi-hil.img` SHA-256 `72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f`

## Patch and build provenance

- **PASS** `metal-features` patches/metal/0001-adreno-metal.patch SHA-256 2570e8f14fee1528d210a9947d43ec69e4e82046497dc1c19d55f80dd889e44e
- **PASS** `metal-cache` patches/metal/0002-adreno-metal-cache.patch SHA-256 c19eedd8ef0fbaa9be9db022aec0dca68e8abaa58454953845f9bc18d7b963b0
- **PASS** `metal-bo-publish` patches/metal/adreno-metal-bo-publish.patch SHA-256 8a29e6e6684a0aa92741ae2f0084a8c0532b19a0f41222863aded524eecb9fba
- **PASS** `translator-ios-vm` patches/metal/metal2vulkan-ios-vm-read.patch SHA-256 bf4bab8436d79ae58e5bc4c6c2bcc08d50d225ac60f61bc7d32aa05eaa48556e
- **PASS** `turnip-retire-safe` patches/metal/0003-turnip-retire-safe.patch SHA-256 507faf65be7f7538834408e0912849c3ba80439acacd82035e8e3d5807eac3bc
- **PASS** `turnip-darwin-kmd` patches/metal/turnip-darwin-kmd.patch SHA-256 300a6be0b076c10e15c701a7d5c5f89f89fbe0bab44837329ed35474bf173861
- **PASS** `supplicant-tkip` patches/wifi/elish-supplicant-tkip.patch SHA-256 9f0b69dd9743d8d5fd8edda7c70eb362ec5ad032481a648ea9d838dc7a8ed86b
- **PASS** `dpu-gop-guard` patches/0001-elish-dpu-scanout-gop-guard.patch SHA-256 13d61b2535ae5898e19165fbbfd189d1f0c37aa6a5ebaca58b27064f15cbc9f8
- **PASS** `dpu-cache-clean` patches/0002-elish-dpu-scanout-cache-clean.patch SHA-256 2689407a0f071a99b8345702caf57c5b324c540f9ce520df299edaf0107b4a24
- **PASS** `darwinboot-watchdog` patches/firmware/elish-darwinboot-watchdog.patch SHA-256 e40612ac83311493b9a953f2e33dd7261db824f133909024e54941381cfd2ecd
- **PASS** `elish-no-dit` patches/xnu/elish-no-dit.patch SHA-256 305fc8eda6e7c3cc65213f0276ccfd432d7bd1d925a24f646d75740c599c9387
- **PASS** `elish-prng-random` patches/xnu/elish-prng-random.patch SHA-256 8c31d248afe4204330818bec1bdf3360b9473b380ad88932aab705a762a1e8d0
- **PASS** `elish-ramoops-kprintf` patches/xnu/elish-ramoops-kprintf.patch SHA-256 94f7eebdd9591dc77ec27b7570043721f2a82c96ed8728c3d200c8813a2340e9
- **PASS** `elish-bsd-init` patches/xnu/elish-bsd-init.patch SHA-256 79cf2db5571fe0c11d4f0ecd5260bbc387e236c66183755e0d24aa06cdbefc0d
- **PASS** `elish-adt-interrupt-parent` patches/xnu/elish-adt-interrupt-parent.patch SHA-256 d565667742aaacd8e5da8c775c1a9e065528b3b18c7b699b05c3a60f877760cc
- **PASS** `t970-three-clusters` patches/xnu/t970-three-clusters.patch SHA-256 65e66de0e2da1e0c24cb05893da9722a7a5ffeaa9aeb1fc461d88ae349671f8b
- **PASS** `elish-launchd-policy` patches/xnu/elish-launchd-policy.patch SHA-256 4b25f6258f302901217f38f3259158634bb715f34990cda9bf31dfd905905f78
- **PASS** `t970-sandbox-grant-entitlement` patches/xnu/t970-sandbox-grant-entitlement.patch SHA-256 91f81425ea10ffdc0511363e7606f5a26b6f8aad76e24e9a67700269e4257ae3
- **PASS** `t970-memory-outside` patches/xnu/t970-memory-outside.patch SHA-256 2b3387f1b2b1585b5baacf870ea163a6ec37a81d72017436552f7bfb43e4c164
- **PASS** `t970-shutdown-failsafe` patches/xnu/t970-shutdown-failsafe.patch SHA-256 adfdc553da09979bdc269b43b342e20dce19d54b5216ba30b82ae6a501fe0d1b
- **PASS** `t970-union-statfs-fsid` patches/xnu/t970-union-statfs-fsid.patch SHA-256 b937aeadafdff9da74a39d5bd6c9977a7ae579f86920a5da741dd416808df617
- **PASS** `t970-union-ro-create` patches/xnu/t970-union-ro-create.patch SHA-256 4211c568e0adde4c3dcb277608687ee54b5cfc053adc147282cbfea8a77913f4
- **PASS** `t970-wifi-service-mount` patches/xnu/t970-wifi-service-mount.patch SHA-256 a9decc43889c4f080ae464b4deda635527f022af64573a5bb3acd89c863f869c
- **PASS** `t970-audio-addon-mount` patches/xnu/t970-audio-addon-mount.patch SHA-256 4e5f10581f62ac350f7bdffe4da6946de97f188cfb1f5e2a78147beeac09b441
- **PASS** `elish-bluetooth-launchd` patches/xnu/elish-bluetooth-launchd.patch SHA-256 a8f7d7a606c5817439154947beed30805b5112808b7deac42fb8d6ce3d0c9fd8
- **PASS** `build-kernel` scripts/build-b2-persist-kernel.sh SHA-256 4a38d2ecb65afb69431833943a18c421a2590d0904dbab2bf89e76cb529d0a1f
- **PASS** `prepare-kernel` patches/inputs/prepare-kernel-offline.py SHA-256 fccc2c59440efc3426bd949f5077525736a9238c16362213feade8091999a931
- **PASS** `build-ufs` scripts/build-elish-ufs.py SHA-256 a004cac86de98568ed5c541998af0e4028b0b8fffb01e85786d04e9d7e495bef
- **PASS** `build-storage-bindings` scripts/build-storage-bindings.py SHA-256 202c80badbf04b19c9dec83ebc4ab6ef29b2a8c573532a043776bcc1c93feff5
- **PASS** `build-root-policy` scripts/build-root-policy-archive.py SHA-256 f60781e1c4bad0776840ad003addf3978bbf34fb5c99bef8090b437d64754294
- **PASS** `build-power` scripts/build-platform-power.py SHA-256 828b196891370f3c4ca50e70e4061c4691611c847070f7479e6e2c10d10b368c
- **PASS** `build-link-stubs` scripts/build-link-stubs.py SHA-256 edc488025df4ff849676f80b12709617478a3bca63655306945e3e48d2e3d36e
- **PASS** `build-touch` scripts/build-elish-touch.py SHA-256 21889a8ba78bd128ef1570ef3459953e6b857cfe8e4d627d3a7e2b7f90c503b5
- **PASS** `build-usb` scripts/build-elish-usb.py SHA-256 1f45d4e37dba465ce2529418e3d3f52e9cafdd1c311c5645b322bc866dd6bb22
- **PASS** `build-power-ux` scripts/build-elish-power-ux.py SHA-256 ce78e7ab87cee81ee621b3889fbffd677acf96732e6a2e204fd2322678cb2fbf
- **PASS** `build-gop` scripts/build-gop-legacy-display.py SHA-256 96537cfdc1cb25a15ab5403aea75c0b10e4e44d5523e8fb8e173021ea3574d4e
- **PASS** `build-adreno` scripts/build-adreno650.py SHA-256 48999bec2e41e4793f4d5809459ac1e4afe15870a545268a08f629aaea944595
- **PASS** `build-wifi-probe` scripts/build-elish-wifi-probe.py SHA-256 5e3c9b4eec21db7dedfcd2789e579b86536bf13e449c0d17a8389921319ebbaa
- **PASS** `build-wifi` scripts/build-t970-wifi.py SHA-256 fd48b83aef6e9d5b763a002507c5156a20ed7403968e3366c3dcbe79cfbe50ff
- **PASS** `build-audio` scripts/build-elish-audio.py SHA-256 c51e8329c5d41395cdaf9b27683d786102c899e5cd4a7d8d4d60205743e1a451
- **PASS** `build-bt` scripts/build-elish-bluetooth.py SHA-256 513894181364c5fe32f365281dd33d18aeae472aab2ed4a0b980fa2478590579
- **PASS** `build-hal` scripts/build-t970-audio-hal.py SHA-256 485bfebb3852cdf437f28a45ca62870ddaf34f008986e751b68b43fbf312905c
- **PASS** `audio-pack` scripts/t970-audio-pack.py SHA-256 0e357ebf7acca9385cf2a0789a2cbfe9835c9f77a9e42b2ba73eca2e13019d3d
- **PASS** `pack-daily-addon` scripts/pack-b2-daily-addon.py SHA-256 686cd56dd7e005aa10941c920ae57b81eece0c10ce38960b351e9fbd45caf067
- **PASS** `build-loader` scripts/build-b2-daily-loader.py SHA-256 e10bf7acc30d6a2b2fc8ab3967e1d1e1fcaaa3d4429091005d2cfd800b55b35e
- **PASS** `pack-persist` scripts/pack-b2-persist.sh SHA-256 a2f4070797ecb0be30cd4f8615cb048282ece8366eaae65c1e9df2461fbe83a4
- **PASS** `pack-image-verify` scripts/verify-b2-persist.py SHA-256 4c29a4712e0c98f9a2427438c8396a385b58e8e68f9ce4d0208d355c4746a12d
- **PASS** `prepare-supplicant` patches/inputs/prepare-supplicant.py SHA-256 5f1866c09d5c747983dc55e6b3af9f4fa03ca4326c4acf7a188f1f737d3d7d70
- **PASS** `build-turnip` patches/inputs/build-turnip-darwin.py SHA-256 97ae7fcf7ff3475bb5bee481c1bc3cd3d564927821a21a6472c459a46cf5e294
- **PASS** `build-metal-bridge` patches/inputs/build-adreno-metal-bridge.py SHA-256 e57ad69b6cab168bb2b837ee2fb0df7173548efabaa0833af9ec85f7c7b218c1
- **PASS** `build-metal-plugin` patches/inputs/build-adreno-metal-plugin.py SHA-256 793d5df49c8cbfd01ecf50d9864d944662c1a1df5042baf397d46c29c4f3c653
- **PASS** `core-corecrypto` build/uniXNU-core/scripts/build-corecrypto-14.py SHA-256 1d0dfaf7b4ef550f9facea04bf25f64d1d8dabdc8668d5b61d3a52a0e4e76efa
- **PASS** `core-native-aes` build/uniXNU-core/scripts/build-native-aes-bindings.py SHA-256 e1c49d7753a072aad1081c2e83638be02a6aa0b19da6051a1e9c4e7aea72420d
- **PASS** `core-build-arm-driver` build/uniXNU-core/scripts/build-arm-driver.py SHA-256 88cedb0be52e5615afab011a575ad3ddd78196129cf99528da1340703e124a2a
- **PASS** `core-build-mockfs` build/uniXNU-core/scripts/build-mockfs-fixture.py SHA-256 4abc2db627798d185cba14e8a68d9519c921a25745febfadff73f950c84b4206
- **PASS** `core-build-pthread` build/uniXNU-core/scripts/build-libpthread-kernel.py SHA-256 bd330716f1b141240e50b57dcf2700af4049b58cbe66ecdecc62144deb5047a8
- **PASS** `core-prepare-xnu` build/uniXNU-core/scripts/prepare-xnu-source.py SHA-256 934af647cd26ceeb33873d27db16a8a12f9f73da54c30c227a6b63c0fccc367b
- **PASS** `core-patch-plan` build/uniXNU-core/scripts/unixnu/patches.py SHA-256 e6c768618a784c7e7ce36c710afcd83b4d35e8b19c252e830ac0085b0b55d6b2
- **PASS** `core-kernel` build/uniXNU-core/scripts/unixnu/kernel.py SHA-256 3b51cb94193cfb0c1d8dda29b75c3743ae697bf64d9543b0b408666fd17aa349
- **PASS** `core-bootimg` build/uniXNU-core/scripts/unixnu/bootimg.py SHA-256 c664459aa7df45b4d4e6c6fdefd6ccf46d5ec922508f84c50ea93732bb212ec1
- **PASS** `core-payload` build/uniXNU-core/scripts/unixnu/payload.py SHA-256 8db513dffe5aa883db168f02c8836ab21f869210888612847e19108a89ec7d4d
- **PASS** `apple-only-cpu-tunables` patches/xnu/upstream/apple-only-cpu-tunables.patch SHA-256 91e431249a4d756bfca8b1800b4b283340c86d1899ec8196a2fe873e8d3c251e
- **PASS** `architectural-timer-entry` patches/xnu/upstream/architectural-timer-entry.patch SHA-256 809b0c951545d889a2a37c730189283e7e890340894bab6d937c914dbd20b8e5
- **PASS** `armvirt-platform-personality` patches/xnu/upstream/armvirt-platform-personality.patch SHA-256 00e7054c9ff2ae82b66f27bfbefd7620e9000503ea5b38b80aa90aab1e4b7225
- **PASS** `cxx-flag-dependencies` patches/xnu/upstream/cxx-flag-dependencies.patch SHA-256 a435e8797ed24a8338db53d0eaac49c163f90170c1fb7946d0c5cdee9d7d4b52
- **PASS** `disabled-deferred-reclaim` patches/xnu/upstream/disabled-deferred-reclaim.patch SHA-256 817a0b017aebb21f773aafe2b92a81be076abc66e29275d57220635339a407e1
- **PASS** `external-archive-dependencies` patches/xnu/upstream/external-archive-dependencies.patch SHA-256 0a571de8361845266d7d419b0b3d5ebadbef986840c7e06eb981c0960d7fe374
- **PASS** `kernel-sdk-root` patches/xnu/upstream/kernel-sdk-root.patch SHA-256 2bcf10f4bf171afbc358cb64e9bc742563dd21f5eadf0e7a17936e87fa8ba43d
- **PASS** `local-availability` patches/xnu/upstream/local-availability.patch SHA-256 a051857d524f8836068fd2f1182ebe9e9d9ccf28b9560fb27ad634b0cb93270e
- **PASS** `mockfs-intermediate-lookup` patches/xnu/upstream/mockfs-intermediate-lookup.patch SHA-256 51a5b76873c2a39b777bd4f1f5e78730ce72e93d548de6fbe4655f107731fa00
- **PASS** `mockfs-memory-device-width` patches/xnu/upstream/mockfs-memory-device-width.patch SHA-256 506f4ba36e30a700f0d27370d07abbde6e2c689d13fbad3400a6b940569ae30a
- **PASS** `mockfs-statfs` patches/xnu/upstream/mockfs-statfs.patch SHA-256 58c9a51909b12dca9cd1ac2fdb94be748b43be1c979383b9504a0304fb16a809
- **PASS** `mockfs-test-file` patches/xnu/upstream/mockfs-test-file.patch SHA-256 4a1ef86e0bdca7b633f59885961be1939574f8ba9814d1d75ebbfd0a7a8bd919
- **PASS** `mockfs-typed-allocation` patches/xnu/upstream/mockfs-typed-allocation.patch SHA-256 44dfe8ea590336fae48a4d5f7b8fd478a435d591a34ba77fe1d0a961c630ad57
- **PASS** `native-4k-bootstrap-capacity` patches/xnu/upstream/native-4k-bootstrap-capacity.patch SHA-256 4ac39b497d88b28432bc7844c7137c8d2acc1992bef53f68c3512523a80b13a3
- **PASS** `native-4k-signature-hash-cache` patches/xnu/upstream/native-4k-signature-hash-cache.patch SHA-256 a12be973c4eb525cb4309c759d5bae970b158f2928f284615ba6d6969f445eb4
- **PASS** `native-4k-user-abi` patches/xnu/upstream/native-4k-user-abi.patch SHA-256 981ac483ae898426486aab475e22b2286bc1d820ad047c566182c3fbf435f6d4
- **PASS** `native-aes-personality` patches/xnu/upstream/native-aes-personality.patch SHA-256 02fe52c87a6bd801e602d03b54ce51de1362a2f2c6f75f5fc08122d3901aefff
- **PASS** `native-arm-pan` patches/xnu/upstream/native-arm-pan.patch SHA-256 7948f0ca8ad0ac5313a32bc8d9377290f88a7d64c880bbfac8e2b4c092e916f6
- **PASS** `native-dt-panic-region` patches/xnu/upstream/native-dt-panic-region.patch SHA-256 b60c2a9a72ea23832f1e64348a5c5d1152cf05db6c156283dd8a93c804cd89cb
- **PASS** `native-lookup-trace` patches/xnu/upstream/native-lookup-trace.patch SHA-256 a9636d507e1d03fa87e79ec28d6f2007bb5f2563052e863a0de5b75cef21717f
- **PASS** `native-priv-work-interval` patches/xnu/upstream/native-priv-work-interval.patch SHA-256 6250b487e67dd35e97da59cc79040aa5d73f11106fbe5bc07e81047c4c33e2ed
- **PASS** `native-quiet-managed-page-report` patches/xnu/upstream/native-quiet-managed-page-report.patch SHA-256 3044601dad4bcb731a46285e65e82129bbc3a6d5e85138e29543b06f18d13a3c
- **PASS** `native-text-fixup` patches/xnu/upstream/native-text-fixup.patch SHA-256 c4dabb43d79fe23970ef24498f9cccaf15d1a9f6af23b7f2952bd75b3f248d9b
- **PASS** `native-trust-cache-runtime` patches/xnu/upstream/native-trust-cache-runtime.patch SHA-256 19e000ca6f70a8ddfefa503d2936894dd8315fae3ca2fb3e50d666d65252de79
- **PASS** `native-union-getattrlistbulk` patches/xnu/upstream/native-union-getattrlistbulk.patch SHA-256 f5d665fd7250717cfacced8408a0b94f282eb2764e514f61a378f7d085c7a03b
- **PASS** `native-union-lower-directory` patches/xnu/upstream/native-union-lower-directory.patch SHA-256 b39e077b190134caae1842d07758795bf15b408eb637701a41b603825e5d563b
- **PASS** `native-work-interval-soft-fail` patches/xnu/upstream/native-work-interval-soft-fail.patch SHA-256 b163b85e0340abf2da104527a3b5c3c4e72abe6cacabb3bacb6001e84a67f3fe
- **PASS** `native-work-interval-trace` patches/xnu/upstream/native-work-interval-trace.patch SHA-256 f2c11511c172929572c3b075b0b0f3b8ae2c63d6f229c489c0339acc4f39815c
- **PASS** `native-work-interval-instance` patches/xnu/upstream/native-work-interval-instance.patch SHA-256 807df62245701f999fb5c7033a9f03a4fab195e619a0c0607fd6481d19d4c1c8
- **PASS** `non-apple-cache-monitor` patches/xnu/upstream/non-apple-cache-monitor.patch SHA-256 116ee4e61fb68e4a403049e349ceb23334e2eff0bec0eb11dc3bd5f3259fabdf
- **PASS** `non-apple-iommu-bootstrap` patches/xnu/upstream/non-apple-iommu-bootstrap.patch SHA-256 a53aaf1073976aed1561cb609763c7a4214e245a50fb534cc77b643808df9e70
- **PASS** `non-apple-pmap-field` patches/xnu/upstream/non-apple-pmap-field.patch SHA-256 82fe0a5021d59ddb766884f802f960ad67d61be63596f0bde136bf3875ff3ff8
- **PASS** `null-root-media` patches/xnu/upstream/null-root-media.patch SHA-256 a67ce9afd5af8178e83089ace6ce5d21f5e820b69e4c70dfc2cdae1be274678a
- **PASS** `offline-component-load-probes` patches/xnu/upstream/offline-component-load-probes.patch SHA-256 288ee8544fef056ebaf5da0d4740d0170788d3c14b6b3b78de140e7d966b8ecb
- **PASS** `offline-legacy-start` patches/xnu/upstream/offline-legacy-start.patch SHA-256 a6ed6012f215e2c13c09f1b89fe986616af0a0674b0f6e4afd2194d4b8de4c0c
- **PASS** `offline-native-gpu-broker` patches/xnu/upstream/offline-native-gpu-broker.patch SHA-256 dc7590c3298ead78a843f098d3f47df57350e15b30746890b162a24b6eb182f5
- **PASS** `offline-owner-boot-manifest` patches/xnu/upstream/offline-owner-boot-manifest.patch SHA-256 840a73448459b0ddad1ad7d8525ffb3bd0826d58a7e732f8283a4222c2df175e
- **PASS** `offline-owner-cache-carrier` patches/xnu/upstream/offline-owner-cache-carrier.patch SHA-256 11b292274599c7161d5eaef627d11934166b136c5e8c31098bcabb2569da3d0e
- **PASS** `offline-owner-root-binding-audit` patches/xnu/upstream/offline-owner-root-binding-audit.patch SHA-256 f77d07af625d8cf2404185717e58738841ff453735f260fd7dc3c4e8526a4e69
- **PASS** `offline-owner-root-crypto-probe` patches/xnu/upstream/offline-owner-root-crypto-probe.patch SHA-256 35415f0a13a2770d835f0e837ecc47e6fa51934a6faa1edfc6900e5f5d479e4d
- **PASS** `offline-owner-systemos-mount` patches/xnu/upstream/offline-owner-systemos-mount.patch SHA-256 42d5642e103d25955db2864ef4cb63a2c14ae94a43b71ac2418b1e587f8de46c
- **PASS** `offline-owner-z-air-init` patches/xnu/upstream/offline-owner-z-air-init.patch SHA-256 5b1b1252a0614eee6926fb05def89c49008a6d891dc8760e7d126d1a444ac6d9
- **PASS** `offline-pgz-alignment-probe` patches/xnu/upstream/offline-pgz-alignment-probe.patch SHA-256 632daaab2392352c69226670750285ead5bbf5aa90ea93198a7c79525a23ea0f
- **PASS** `pgz-aligned-validation` patches/xnu/upstream/pgz-aligned-validation.patch SHA-256 b1c0e2a78de033f9c9b234820e9be93756dcd6765af8a1ecb76b209476058f25
- **PASS** `public-entitlements-header` patches/xnu/upstream/public-entitlements-header.patch SHA-256 c6922bcfde308a02b39570f5f9af8d24e4cf4d88254a80e80218b6d410a784b8
- **PASS** `published-freezer-condition` patches/xnu/upstream/published-freezer-condition.patch SHA-256 644646451d10ea720414c8ed7b31a5aa63846018a3bb686b966565169fbc9688
- **PASS** `source-corecrypto14-bootstrap` patches/xnu/upstream/source-corecrypto14-bootstrap.patch SHA-256 76866e70f23362857d3b1d790b5fdc1f6076fcd21a7a305d805d3401e968d3c9
- **PASS** `source-machine-layer` patches/xnu/upstream/source-machine-layer.patch SHA-256 1538783d2e5956f8ba65baeca4e9490711c43b8825123860847778b256291573
- **PASS** `source-pthread-bootstrap` patches/xnu/upstream/source-pthread-bootstrap.patch SHA-256 1bbf00cc2b4e8f227dddf2807818d10e07325beea8e6c2c0b12106228d31d643
- **PASS** `zzw-native-adreno-sandbox-grant` patches/xnu/upstream/zzw-native-adreno-sandbox-grant.patch SHA-256 07992b1f83014191fcf422d6924fa53b3008560d9eb73a4d2cf340941e564c56
- **PASS** `zzwb-native-sandbox-grant-set-properties` patches/xnu/upstream/zzwb-native-sandbox-grant-set-properties.patch SHA-256 20ceb08c197d4da0f30e59a42db6a0ab8a2a3109218c3204e67ee2956423381b
- **PASS** `zzx-pmap-sync-64bit-pa` patches/xnu/upstream/zzx-pmap-sync-64bit-pa.patch SHA-256 b8419e7779f49c9c5360a8ae8e9b52a78968511a9e24e43b9edb799793e04496
- **PASS** `zzy-native-gpu-addon-mount` patches/xnu/upstream/zzy-native-gpu-addon-mount.patch SHA-256 106126120b68bd5a841e28e5db276680b03de1511e00ace59fdee58ff82c929d
- **PASS** `zzy-staged-system-apps` patches/xnu/upstream/zzy-staged-system-apps.patch SHA-256 66ebb3560de7be02e391a5a93c7d84edcf08e508e2c1b005445538c11d09f373
- **PASS** `zzyb-native-cryptex-os-view` patches/xnu/upstream/zzyb-native-cryptex-os-view.patch SHA-256 299b2c9b2e25168512e95340864b7ae728103164b942f18bb700285267e4836a
- **PASS** `zzyc-owner-skip-launch-constraints` patches/xnu/upstream/zzyc-owner-skip-launch-constraints.patch SHA-256 860ee4868bdf227e3311ae1e8d647e55f04aa530c9a5a1ab4a892fe03bf117c4
- **PASS** `native-smp-secondary` patches/xnu/upstream/native-smp-secondary.patch SHA-256 cc16c2d53cbcc50eb2547e2c6f5b61f325348d07495378d9cdf187246b4d315c
- **PASS** `native-smp-type-clusters` patches/xnu/upstream/native-smp-type-clusters.patch SHA-256 52b04ec067c74afbe35be49a540b75ebbc5b9d0449ce237df1e82848541e57e4
- **PASS** `sheng-platform-power` patches/xnu/upstream/sheng-platform-power.patch SHA-256 6e68dbcdac670624f2a9806a61fef42110bfe6586029b3f1a0acb068c3a23ec2
- **PASS** `zzz-boot-progress` patches/xnu/upstream/zzz-boot-progress.patch SHA-256 6e04d6ebe9035bb897920eceb3f6fddef1f5c6d0afa771a1f39dce741ee9b2be
- **PASS** `xnu-security-init` patches/xnu/upstream/xnu-10063.141.1-security-init.patch SHA-256 f9ea76df15b01c8073c0fe8e38a1c05ac9db9202c393811756f6b616275b4675
- **PASS** `xnu-sparse-index` patches/xnu/upstream/xnu-10063.141.1-sparse-index.patch SHA-256 d0a2da8ca1a0b4021629b0ecaadad20c0e6cf7b3205f8d780242a60034f44d91
- **PASS** `sensors-merge` inputs/sensors-merge.patch SHA-256 cb90dd4c54f045c0c3e60e31a5820f7e4595351a26f835bdccddb3a853ce0352
- **PASS** `sensors-cb6-guard` inputs/sensors-cb6-guard.patch SHA-256 b118f885fe4a834c01dce477e40e256853e56d58b49ae2ef575ce59cab13f742
- **PASS** `sensors-build-dedup` inputs/sensors-build-dedup.patch SHA-256 8fa1353f00d1bf9da29ff1ede78cfc430c59ba610dcd377f2e676c4f9c5e7325
- **PASS** `release-recipe-consumers` inputs/release-recipe-consumers.patch SHA-256 2aa25ea7964b05d88bb765f055cc54fcf537058111f0665a7c8a7be0d911dea9
- **PASS** `cpu-thermal-90-95-84` inputs/cpu-thermal-90-95-84.patch SHA-256 21e583d43c3135826920c72335f92441ac00b189eca448103ccd46bd75fc8372
- **PASS** `wifi-ifup-notification` inputs/wifi-ifup-notification.patch SHA-256 bd7dbceef744024400374619d2c2341a3cbcd10916e8084c4c40693fac452b43
- **PASS** `wifi-autojoin-diagnostics-safe` inputs/wifi-autojoin-diagnostics-safe.patch SHA-256 5971fb90a4a72a57c767c99e266a754fdf53d77a2bfb71dca9b2a22e800b9269
- **PASS** `audio-async-amp-apr-fix` inputs/audio-async-amp-apr-fix.patch SHA-256 f0aee04d9e82da6c6b42d9595dadc94de71951ee886d9b31bce996c433ced0ff
- **PASS** `battery-smb5-icl-fix` inputs/battery-smb5-icl-fix.patch SHA-256 177069885a95389866c12e8a3400fc19a34450ddddb3c8bb5870744cf3658a83
- **PASS** `0001-graphics-widgets` inputs/0001-graphics-widgets.patch SHA-256 14de34811bfbc8c3d58b1c325c3561bc6a88eb1b94bd86ef3875ade66b38acc9
- **PASS** `t970-wifi-autojoin-trace` patches/xnu/t970-wifi-autojoin-trace.patch SHA-256 f1b81008486fc518218fda18ca8e19924e50532bb3b90ef0cd594ce46935ab4f
- **PASS** `sprint-xnu-series` patches/xnu/series SHA-256 5ca80cca47a0fc6ff729f7da2cfa4b0432b15c4b571302173e718a81c13510b0
- **PASS** `build-sprint.sh` inputs/build-sprint.sh SHA-256 92e4597da2f9ad3ea2f8108a79558f6553f32e2bfa687c94b32233c901f545aa
- **PASS** `pack-sprint.py` inputs/pack-sprint.py SHA-256 7b178ea5dfb94c5fa7e0699c931709fcebf5b4cff2dbc0f252f6d9ca52524630
- **PASS** `run-preflight.sh` inputs/run-preflight.sh SHA-256 c01a900e4583af6bb56793cede5be1aace951b465a096c5441f3fb3cbdb57642
- **PASS** `wifi-running` inputs/run4/wifi-running.patch SHA-256 62cff9663b155b503ab5e785c31e17ff94e935f304437357a62a48cff2b2e58e
- **PASS** `wifi-rates` inputs/run4/wifi-rates.patch SHA-256 7f160838cef2d9311a0c5b601d69352db8a686d5aad55695d2a769279b06ae72
- **PASS** `wifi-native-diagnostics` inputs/run4/wifi-native-diagnostics.patch SHA-256 f4b1e5b2b4d6814789584e98daf2768ec45a54653f30ba9ceed40d3aefe9acab
- **PASS** `run4-build-sprint.sh` inputs/run4/build-sprint.sh SHA-256 932c76f36340331b12072ce7910d6a959749b7b2bc0fb4470cbf1f35bba45360
- **PASS** `run4-pack-sprint.py` inputs/run4/pack-sprint.py SHA-256 4757be69efdd09af092d640db216028802c9329b7ba843b421a12ba2153a0a95
- **PASS** `run4-run-preflight.sh` inputs/run4/run-preflight.sh SHA-256 808a441756fab586d47ef530c4b826e2c5f24dac7d75a351a84ce341986f1a0b
- **PASS** `run4-build-native.sh` inputs/run4/build-native.sh SHA-256 0a8bcbf21c1849cd9638cfdb5a49e63dd25332a474a695c566e7320e351636a9
- **PASS** `wifi-prefs-summary.c` scripts/wifi-prefs-summary.c SHA-256 95190012d0d093ead8d62cc2302325b83751f16b7078d87acd70b6e3ec63ad44
- **PASS** `sensors-ipcc-shared-irq` inputs/run5b/sensors-ipcc-shared-irq.patch SHA-256 ee99b8267344bf2397eabc6d58a5b3ec4154b99a6f77d294ddb6232187ade03f
- **PASS** `als-autobrightness` inputs/run5b/als-autobrightness.patch SHA-256 7b96c88c5c45af4933b26e11ad1faf443d2fe93fbb232001bb401d4cf1c475aa
- **PASS** `wifi-autojoin-r3-fix` inputs/run5b/wifi-autojoin-r3-fix.patch SHA-256 2ba4d57aa8ad5dee09cafa8c60dacc7be578e6991ebc5870865912fdcd056b45
- **PASS** `run5b-build-sprint.sh` inputs/run5b/build-sprint.sh SHA-256 7b294ebe42895281d66c994858dbb15b39d3aaa0b2e5f7adda9d670651e61d68
- **PASS** `run5b-pack-sprint.py` inputs/run5b/pack-sprint.py SHA-256 cc3731560fd9cd87ab1b1878fc797c3642bb6e9770ca707798f1de520a4dc166
- **PASS** `run5b-run-preflight.sh` inputs/run5b/run-preflight.sh SHA-256 b2690a043a240cd8c4f69263f9a01dc6070f08f85bae91b77dd9adab287447e5
- **PASS** `build-sheng-hid-input` scripts/build-sheng-hid-input.py SHA-256 a0a4a35de31f8245110e9504ef637017cb2bb2cffb2aaea66c27ca68a22bc382
- **PASS** `elish-sleep-gop` patches/inputs/elish-sleep-gop.patch SHA-256 40c129131f63e6e5ca45fea6006f250415550f2bff91793a70733fbf77964ff2
- **PASS** `elish-sleep-uart-sk` patches/inputs/elish-sleep-uart-sk.patch SHA-256 d78fe80b7322a9da86e33bc21927caf751a6979ee498ddcc4fb3e4eeb32542d6
- **PASS** `rc7b-touch-audio-sleep-loc` inputs/run7b/rc7b-touch-audio-sleep-loc.patch SHA-256 c0a5d95ab139db5dbc2f7313910af594c8f62747ce1f5cfea30a497b5f0c0b1c
- **PASS** `run7b-build-sprint.sh` inputs/run7b/build-sprint.sh SHA-256 3bcc9a4bdf44f4e0cd9e289dd63f21b6af63feeb8d38bff0f0688e13edcd77ec
- **PASS** `run7b-verify-wsl.py` inputs/run7b/verify-wsl.py SHA-256 13507a82302400b28b0b68c5ea02f663b14150cf32dceac169885302bc51d730
- **PASS** `run7b-link-wsl.py` inputs/run7b/link-wsl.py SHA-256 e09004ceadc6b737b9316f2c681077ace145a7d8d81e07fd97aa5b135045a204
- **PASS** `run7b-pack-sprint.py` inputs/run7b/pack-sprint.py SHA-256 04f9a3e545304b5e32cb7e5d56e928da969e6ede50543499f765494d8ac8dac7
- **PASS** `run7b-run-preflight.sh` inputs/run7b/run-preflight.sh SHA-256 f7ed4194abd8bb4c2af42f020c9d8e4f42bc0664d74397bbfd0c6331ba7a0db4
- **PASS** `safari-render-fix` inputs/run8/safari-render-fix.patch SHA-256 f8ad204f62a67e8c408b5ef4a51bd70d1c4edcc8a8acc1f2160313d8e755b0da
- **PASS** `widget-renderer-fix` inputs/run8/widget-renderer-fix.patch SHA-256 5bb19b89413d8a1eedc4774a110237aa2ea22b5b61e5d2ed32f956524866c9c7
- **PASS** `widget-cache-retry` inputs/run8/widget-cache-retry.patch SHA-256 33e70acb8a5e288586a7f16bf22fe962fed34cf3cb36fe91b18141a56f85b3aa
- **PASS** `rotation-live-fix` inputs/run8/rotation-live-fix.patch SHA-256 fa3fff5459b20c81822c76fb02b961a12c485a681b8b7ef1d5025d125df4cedb
- **PASS** `als-live-fix` inputs/run8/als-live-fix.patch SHA-256 7e30194f401fdb738930c58dcb822589199dd6534f436f2ca02baed8fe1e1e5d
- **PASS** `als-run7b-backlight` inputs/run8/als-run7b-backlight.patch SHA-256 966fd63c3f162076bc5697109e7efba54a613ae671c51b9a91d515f83ffbf6a9
- **PASS** `run8-sleep-loc` inputs/run8/run8-sleep-loc.patch SHA-256 475ae12e0ccd0fd81b20f7816ee7f12cb72dd0733dcb29c230e851ba12873d2f
- **PASS** `backlight-transition-retry` inputs/run8/backlight-transition-retry.patch SHA-256 0845bb783af4647130a94acb48a97e1eac017acffb9304ae972e66efca1f4d97
- **PASS** `run8-run-wsl.sh` inputs/run8/run-wsl.sh SHA-256 b961b8e79df5c0b995d4a5b8d936e2a29e9219ee07d6ca4e4682af907e470771
- **PASS** `run8-pack-sprint.py` inputs/run8/pack-sprint.py SHA-256 8ea9524b0ade2931b263e2d5a4635d9c6c94cb438bcacbd885dd61122d4f658d
- **PASS** `run8-build-kernel.py` inputs/run8/build-kernel.py SHA-256 c9bdbf2fc73ecf94ec251a949c82edd258e491aea79ab560caa14cb5e0cb3076
- **PASS** `run8-link-wsl.py` inputs/run8/link-wsl.py SHA-256 3389789c5e8db015fa903319fbf011ea95a9336f03197c416a3a4669213b36ac
- **PASS** `run8-verify-baseline.py` inputs/run8/verify-baseline.py SHA-256 53fc1dddc44c9939eec4363abb7e1bd86e63ab2e3db3383c9d6ac3f1816926d5
- **PASS** `run8-build-metal.sh` inputs/run8/build-metal.sh SHA-256 252b7c1f48122920bc192b81e76f11b9e6a927dc4cbd7de667ba945241557a7d
- **PASS** `run8-build-metal-metadata.py` inputs/run8/build-metal-metadata.py SHA-256 8bd414dd48acf6bc902c47a6c5d4cc0158ca031009492a73dc635666dbb38a43
- **PASS** `run8-sign-metal.sh` inputs/run8/sign-metal.sh SHA-256 397e564537c525a423b7aec255ceabb0661d5ce9cda1e60ae0ba2082c9488f69
- **PASS** `run8-donor-fixup-addresses` inputs/run8/donor-fixup-addresses.json SHA-256 5e4fe613d836b03d56553e504c2d343c80f7137d4f2395217a3e558679dd11a2
- **PASS** `rtc-wallclock-fix` inputs/run9/rtc-wallclock-fix.patch SHA-256 eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210
- **PASS** `wifi-ajprefs-trigger` inputs/run9/wifi-ajprefs-trigger.patch SHA-256 4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152
- **PASS** `run9b-run-wsl.sh` inputs/run9b/run-wsl.sh SHA-256 db605269aa5e499bbfbc7e5048bb2032b53f2b656f59641f54ff5f4b18b6908d
- **PASS** `run9b-verify-wsl.py` inputs/run9b/verify-wsl.py SHA-256 7afb1b74518b83aee3bbc75cadb5d788eb397f35c7cc4d0b06be6bbf9e504ec4
- **PASS** `run9b-build-run9.py` inputs/run9b/build-run9.py SHA-256 abc3426106cd1e4a45cb1ae86653ab4e011b98db2df4165ba9349e3c02092374
- **PASS** `run9b-pack-run9.py` inputs/run9b/pack-run9.py SHA-256 7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21
- **PASS** `run9b-sign-daemons.sh` inputs/run9b/sign-daemons.sh SHA-256 0b9329b03697d46487f879d07d2872a3868ca1c33bfb3b1ca351d3d674dd2c96
- **PASS** `run9b-verify-source-replay.sh` inputs/run9b/verify-source-replay.sh SHA-256 8d75b1b2e25cf4a1efe08b534fca07deb50a5857c537b77227ff28037a3ef854
- **PASS** `run9b-armdt-clock-bounds.patch` inputs/run9b/armdt-clock-bounds.patch SHA-256 ce5c246a8a56401c44fc5731a5ac8e1614d277f2253c11240fa4dc1c994e15f8
- **PASS** `run9b-rtc-calibration.patch` inputs/run9b/rtc-calibration.patch SHA-256 35f800b1c1f3544f2b237879ee2d852e676aafab7bcdd1eed93f7f46a78f9586
- **PASS** `elish-rtc-init` patches/xnu/elish-rtc-init.patch SHA-256 a091290451711370070fea9014eaa6f7da4f560f1af8388e95ae366f7a71b36a
- **PASS** `elish-rtc-restore` patches/xnu/elish-rtc-restore.patch SHA-256 fbfb55a0a1cf1688384a4cddc7be33ee5b79041573707ad01779623cdc2c4f02
- **PASS** `mic-capture-v4` inputs/run10/mic-capture-v4.patch SHA-256 88cff2c6f4f094821c8c83d6a8c1e3269914a41abcaacb1b3d13c2a15fcba180
- **PASS** `periph-merge-run8` inputs/run10/periph-merge-run8.patch SHA-256 40eb6e46f8d46535eb193975ca73946815e958fb850dfe1292d6be4e3659219b
- **PASS** `run10-run-wsl.sh` inputs/run10/run-wsl.sh SHA-256 17aec32f965b683b337a597cb8fdd079863026b7a90681bef4bf42b851b29bf3
- **PASS** `run10-prepare-source.sh` inputs/run10/prepare-source.sh SHA-256 1971bf5478e14168607b35873a48e0af67093d0ae64beb02ffbb3bf52a8d9034
- **PASS** `run10-build-run10.py` inputs/run10/build-run10.py SHA-256 f792da94b42f49e357d5f9a0506f58cd3121fb4843699706d4d311f58f8cbfc5
- **PASS** `run10-pack-run10.py` inputs/run10/pack-run10.py SHA-256 3771172bba3bbfae6243928744b045695ba050de261d5001283b14e2f8c5a1a3
- **PASS** `run10-verify-hal-native.sh` inputs/run10/verify-hal-native.sh SHA-256 cacd19b0843ca680a70c7864c376e419f538c87c882961ce837f702027861272
- **PASS** `run10-compile-ButtonProbe` inputs/run10/compile-ButtonProbe.json SHA-256 58e51459cb150a89f8f0bb1e6638bacefbd9c036daf5a325d849d16a22fd6a88
- **PASS** `run10-compile-ElishBacklight` inputs/run10/compile-ElishBacklight.json SHA-256 e671fa5c950c61ab4b7d28e9390c513017f8bfc9a2e9949a9279661b080ea40a
- **PASS** `run10-compile-ElishBattery` inputs/run10/compile-ElishBattery.json SHA-256 0afb7a1f2d67dab5e052f24b8d35b4c79e353eba917ea66bac374ce0a80cb2da
- **PASS** `run10-compile-ElishPenCharger` inputs/run10/compile-ElishPenCharger.json SHA-256 5c084fd52b38f05e9e1fd6bd4368a096014188850e29150257c79d87cf7a3f13
- **PASS** `run10-compile-ElishPeripherals` inputs/run10/compile-ElishPeripherals.json SHA-256 20488f3fa5fefdd6d6564aeb56e4e4440ba8f0938fd6963e89306ffc85c324d0
- **PASS** `run10-compile-ElishPogo` inputs/run10/compile-ElishPogo.json SHA-256 15725aba9e55a9b3f71c07925bc7badbc84210c510af1f00d89c86b87d3092e8
- **PASS** `run10-compile-ElishPowerI2c` inputs/run10/compile-ElishPowerI2c.json SHA-256 3c38164d2a96b43f505894fe5878221b6c329ff56a6dbcdd54fecb1b19ed4979
- **PASS** `run10-compile-ElishStylus` inputs/run10/compile-ElishStylus.json SHA-256 3749c6d68a22c763c6ee969ba69b6db08e809168a20206c841f941190fce2ea3
- **PASS** `run10-compile-ElishTouchBridge` inputs/run10/compile-ElishTouchBridge.json SHA-256 0af5fd12c1246e8cc22e3f47ce342fe49980e2daf2f15d0d3c89420aa17305b6
- **PASS** `run10-compile-ElishUfs-late` inputs/run10/compile-ElishUfs-late.json SHA-256 2e1f098437c04eaf0674cc9cf1b2cb8117f60cea4df8cf02cb4ee5a8e10d8271
- **PASS** `run10-compile-ElishUfs` inputs/run10/compile-ElishUfs.json SHA-256 9eacd7e6156a8e1a68c16e23ca74b1e98d607b5db7702abdee7277732bcfc900
- **PASS** `run10-compile-HAL-link` inputs/run10/compile-HAL-link.json SHA-256 6553f96bea4b54ea99ac803c193ade20c2c88b9e758194c83e6b7d3125db64a8
- **PASS** `run10-compile-HAL-sign` inputs/run10/compile-HAL-sign.json SHA-256 35fc8ce0de522709b3e21104b494102caec458d517a61d2f70be1b439e4a41bd
- **PASS** `run10-compile-HidInputProbe` inputs/run10/compile-HidInputProbe.json SHA-256 d1f7674c9d028adb58c1c5b00a9272226d675a761e8704921b01ae1f166aaadf
- **PASS** `run10-compile-NativeHidInput-late` inputs/run10/compile-NativeHidInput-late.json SHA-256 86806addc0f28de7993f94f513b77b4aad742efbac99f0911e215553d04a1c7f
- **PASS** `run10-compile-NativeHidInput` inputs/run10/compile-NativeHidInput.json SHA-256 bfcd5430276867855f88b249b7bd7d5b48636461c43de44783bdc9dd7a5479ff
- **PASS** `run10-compile-NovatekNT36523` inputs/run10/compile-NovatekNT36523.json SHA-256 86843f0c26de486b2bc802a9b8465c810878e6e6ad558f3a0829fc8ba53dfd88
- **PASS** `run10-compile-QcomDwc3Host` inputs/run10/compile-QcomDwc3Host.json SHA-256 938b8d888d82f7ba1777c4de184977b6a621d4ad76dbb895c82a584765fe37d9
- **PASS** `run10-compile-ShengPlatformPower-late` inputs/run10/compile-ShengPlatformPower-late.json SHA-256 a471c768c554664487a0c60cbdacfbdfb70780bd6e57739faacf01de29aa4509
- **PASS** `run10-compile-ShengPlatformPower` inputs/run10/compile-ShengPlatformPower.json SHA-256 aaa8b9dd949ad3ce123c9aefc525e13df2ccc5c507b99a7880a49ec3a84b1451
- **PASS** `run10-compile-T970Apr` inputs/run10/compile-T970Apr.json SHA-256 07bac1161b8e15092556933a6920d52f136f91d12564a51c4e579937175c842e
- **PASS** `run10-compile-T970Audio` inputs/run10/compile-T970Audio.json SHA-256 c5405eefb84a77fbdc82b52511ae0007178b50fa174105da46304054599f29ba
- **PASS** `run10-compile-T970AudioPlugIn` inputs/run10/compile-T970AudioPlugIn.json SHA-256 7ebf43c505d1bcb74e29c8fa2bd20789501b46d76703ce0cc5cad623f5d68fea
- **PASS** `run10-compile-T970AudioService-late` inputs/run10/compile-T970AudioService-late.json SHA-256 e81f8bcbab85815108d902aae2feb33cb63acd25268e039a99dd9ad4574fef9b
- **PASS** `run10-compile-T970AudioService` inputs/run10/compile-T970AudioService.json SHA-256 826b430480a8dceb163117c69f0c5344e7fc33e1a1dce6d3af099c598bbe0364
- **PASS** `run10-compile-TouchState` inputs/run10/compile-TouchState.json SHA-256 5832c519e92650d402053e5f35f7e96f0f9a281aaed94752e1d6b5ed49e25a21
- **PASS** `run10b-stage2-fixes` inputs/run10b/stage2-fixes.patch SHA-256 1ba04136b43e0dc55021392100ef1ab3758d084a5751822afeef527a51902c61
- **PASS** `run10b-run-wsl.sh` inputs/run10b/run-wsl.sh SHA-256 26f45c3031abe252cd8dcfba05b52cb0a5849ec15268edf716bfe587668b0e88
- **PASS** `run10b-build-run10b.py` inputs/run10b/build-run10b.py SHA-256 10096d0e9e14c0deb22b17d1990a6205996f45e926d01d13fd40b5963eb449a8
- **PASS** `run10b-pack-run10.py` inputs/run10b/pack-run10.py SHA-256 16ebd881e4acb1d4d35e9af2cad93b7a5b088e43f16953e881d26d31f7904519
- **PASS** `run10b-record-source-delta.sh` inputs/run10b/record-source-delta.sh SHA-256 91a211e3a81b4464bbfe6250c7898248bb09ed57c9e53bc9ffa1496796879feb
- **PASS** `run12-run-wsl.sh` inputs/run12/run-wsl.sh SHA-256 76009eb9b1f5b60ecbefa6fbbf999e2d7fd1139989b3fa6a2a93944853e51679
- **PASS** `run12-pack-run12.py` inputs/run12/pack-run12.py SHA-256 6540e354e00e6a1d385d3dd3d2678e45883800c265890abf7518d7424692fb0f
- **PASS** `run13-run-wsl.sh` inputs/run13/run-wsl.sh SHA-256 210293c95fee58e043adb01300ec7e98d7273ed5e1f98551677024795647f998
- **PASS** `run13-pack-run13.py` inputs/run13/pack-run13.py SHA-256 238ce94bae2c54571e3063673f9dd10f18c61c1bd835fd67d4271bf21f0ba7c6
- **PASS** `run16-run-wsl.sh` inputs/run16/run-wsl.sh SHA-256 f97036cd775ca1f184129311b8a42b657a93daf8efc6020d804cb1091e188b1e
- **PASS** `run16-build-run16.py` inputs/run16/build-run16.py SHA-256 ee13197b5f5b8e94184f4acbd4374e9a576db427fce5de5c5dabe8307f150ee7
- **PASS** `run16-pack-run16.py` inputs/run16/pack-run16.py SHA-256 dae05f3c53b8e512ff6747c67ce8fc8304ed25f87e515e6839c9963490152e35
- **PASS** `run16-mic-wcd938x-fix-v2.patch` inputs/run16/mic-wcd938x-fix-v2.patch SHA-256 ef8c0c5476f3bf56b7d95ef15fc741092f0ffd1016afdcefce26c4321694e491
- **PASS** `run17c-run-wsl.sh` inputs/run17c/run-wsl.sh SHA-256 630949bfafcdbab80457f2a7324b966d7f1ad6f0acd958cbfaed19f41e09f517
- **PASS** `run17c-build-run17c.py` inputs/run17c/build-run17c.py SHA-256 690050f3fe24cd6048ecb0d2c0af83c4891a632bdaceedaf6b22ed5da5a8a9db
- **PASS** `run17c-pack-run17c.py` inputs/run17c/pack-run17c.py SHA-256 118dfaf41690bb0ed228f61f1ad4f9a630d45659fc0be6d5ae484b0e94a5d3bf
- **PASS** `run17c-pogo-xhci-bringup-v3.patch` inputs/run17c/pogo-xhci-bringup-v3.patch SHA-256 f3d05ef7d1ed94add70b44b1ae87c97fbc1b6e62ed2dd93c2af88de4901bd6b4
- **PASS** `run20-run-wsl.sh` inputs/run20/run-wsl.sh SHA-256 8ad874988da83d68a6fb8e441429149f125af7e1b9a41fe103b4271aad14cfd0
- **PASS** `run20-build-run20.py` inputs/run20/build-run20.py SHA-256 6104690e2a39a7602077c6e328f6b40758a8f6e85456e52e3963def9bf89f771
- **PASS** `run20-pack-run20.py` inputs/run20/pack-run20.py SHA-256 5133113c2e546af8b7f9bec8746cec37182dbe263c8cd80ec6cbbe066723c85a
- **PASS** `run20-haptics-stylus-bringup-v1.patch` inputs/run20/haptics-stylus-bringup-v1.patch SHA-256 cd15c4c60ddc4a579f51b7d499e65a56e67a7826273f64ad87fdb776856abf0b
- **PASS** `run25-build-run25.sh` inputs/run25/build-run25.sh SHA-256 79d38b2bca674c555716a69126542d5a759e4eb67344d244ae7b9df026f65f55
- **PASS** `run25-build-run25.py` inputs/run25/build-run25.py SHA-256 772610594aa76603476ef8a0bdfd78bdc1c576e5a41d5103c997bd4b48980e74
- **PASS** `run25-pack-run25.py` inputs/run25/pack-run25.py SHA-256 081c431f6f0c8a64b2b7ae62692ef3def4bc773230875ed7d715e9033a1191cf
- **PASS** `run25-als-backlight-run25-v1.patch` inputs/run25/als-backlight-run25-v1.patch SHA-256 b73adf5cfe4dbb32c13b41977f7a557a204758e5b74b6750f021476a960a2024
- **PASS** `run26-run26-wsl.sh` inputs/run26/run26-wsl.sh SHA-256 4ce9cd0cd41c9382a40d612ebb5da672ddb1190ca340d8f2cdd624d6d1daf9dc
- **PASS** `run26-pack-run26.py` inputs/run26/pack-run26.py SHA-256 6663fcbc69ce1fa0b345243559f6e57b7c9be1ed5725510f1647e3d035e003b3
- **PASS** `run26-verify-release-invariants.py` inputs/run26/verify-release-invariants.py SHA-256 6ae73973beedf817b120a4ae50069b8d905a50a5129d24bf5094ec3b48bb5b10
- **PASS** `run26-gpu-com12-diagnostics.patch` inputs/run26/gpu-com12-diagnostics.patch SHA-256 64c6de0b2346ba445a8799f56485d6e6ce6c5a31345a26eeb18f8b6b0ffa5b47
- **PASS** `run26-wifi-autojoin-service-fileops.patch` inputs/run26/wifi-autojoin-service-fileops.patch SHA-256 0087b3d71d5e732782a9878660cea71af34b725c020d314773d5a28c78aadfa2
- **PASS** `run26-kern-exec-addon-and-fileops.patch` inputs/run26/kern-exec-addon-and-fileops.patch SHA-256 33b05f25605a269b97606312dd28802d4b883d49981c44510b4b975172d70995
- **PASS** `run26-wifi-autojoin-ioctls.patch` inputs/run26/wifi-autojoin-ioctls.patch SHA-256 5d08d53a90d2aac250d35ebc312b4daabb64e51342572f1108bbc4a6bb95d6b4
- **PASS** `run26-ramoops-async.patch` inputs/run26/ramoops-async.patch SHA-256 da8669816986fcf831d160d3808fa57767161498d4a59031340e3187489c4728
- **PASS** `run26-wifi-autojoin-fileops-init.patch` inputs/run26/wifi-autojoin-fileops-init.patch SHA-256 e258d893a34ba6a3d7882708f89f52042edae6ac9e2db284e47ee904ccf0558f
- **PASS** `run26-build-kernel-run26.py` inputs/run26/build-kernel-run26.py SHA-256 bba8c38cf2fb52ede21876074aa622d7e43a7c246dfb8121dfdfe55b69dd122f
- **PASS** `run26-metal-plugin-cache-turnip-diagnostics.patch` inputs/run26/metal-plugin-cache-turnip-diagnostics.patch SHA-256 226ce4bd2c90e565af094413c4fb664bb42900b487565a57a257206697c41bc9
- **PASS** `run26-metal-frontend-rendering.patch` inputs/run26/metal-frontend-rendering.patch SHA-256 3060f66ac81944897264cacb1ee52946b4183898e7b693721570a20b1541ea4f
- **PASS** `run26-build-metal-run26.sh` inputs/run26/build-metal-run26.sh SHA-256 25b5e471b6fa5f1166d14aae04b15f5c52ca3e4fc22ffd368fdcd0a31792a271
- **PASS** `run26-build-metal-metadata.py` inputs/run26/build-metal-metadata.py SHA-256 8bd414dd48acf6bc902c47a6c5d4cc0158ca031009492a73dc635666dbb38a43
- **PASS** `run26-sign-metal-run26.sh` inputs/run26/sign-metal-run26.sh SHA-256 9757932204508fd771ea819987602302f7098ef4014ec05209c6d5b9ae5110b8
- **PASS** `run27-pack-run44.py` inputs/run27/pack-run44.py SHA-256 197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563
- **PASS** `run27-pack-b2-daily-addon.py` inputs/run27/pack-b2-daily-addon.py SHA-256 4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c
- **PASS** `run27-run44-wsl.sh` inputs/run27/run44-wsl.sh SHA-256 2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9
- **PASS** `run27-verify-release-invariants.py` inputs/run27/verify-release-invariants.py SHA-256 c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492
- **PASS** `run27-kernel-hotdebug-fast.patch` inputs/run27/kernel-hotdebug-fast.patch SHA-256 6a042642ec02094850322f09cec10605e56e633895c603ab12e04a5445442fc4
- **PASS** `run27-route-wb-rssi-bounds.patch` inputs/run27/route-wb-rssi-bounds.patch SHA-256 d295840f25fb315db8c116d99872ea8374f6aaee0057857645da035869f10283
- **PASS** `run27-usb-cdc-fast.patch` inputs/run27/usb-cdc-fast.patch SHA-256 23df40359107c2847a377806c2af5c02b0bb4684e4eb2912cea39cacf1d2f617
- **PASS** `run27-qcom-dwc3-chain-pipeline.patch` inputs/run27/qcom-dwc3-chain-pipeline.patch SHA-256 c94306d0891aec7c4b7a8d3adf46035d390716d176f9a0f789c6a49c19a72209
- **PASS** `run27-elish-ufs-debug-frame-continuity.patch` inputs/run27/elish-ufs-debug-frame-continuity.patch SHA-256 c266601a19357325fe833abfa79c8148eec8ae3bed853282e35f89e1bc683a86
- **PASS** `run27-elish-debug-device-512k-ring.patch` inputs/run27/elish-debug-device-512k-ring.patch SHA-256 99231afe9fdae46634be35984e6ec46b41ca47fdcbf4a1422c43cc7ba7be2f63
- **PASS** `run27-pmap-batch-wimg-flush.patch` inputs/run27/pmap-batch-wimg-flush.patch SHA-256 346e1a73706de14c50568fabf8650267c70102299ed9fe70d9ebeba692a75d90
- **PASS** `run27-native-legacy-display-uncached-read.patch` inputs/run27/native-legacy-display-uncached-read.patch SHA-256 8f5d6f73f16c6492b4915ce8da1852093fdee091f27cb1e4c5fb78f9971a5220
- **PASS** `run27-native-legacy-display-blank-backlight.patch` inputs/run27/native-legacy-display-blank-backlight.patch SHA-256 9e2102678291ebf576e2e33b756168842586216ec549cc9fa1e0e7a88a430345
- **PASS** `run27-gpu-memlimit-admission-and-gles.patch` inputs/run27/gpu-memlimit-admission-and-gles.patch SHA-256 9dca656d72033679a14b0b161ec1a525676c7bcaa488c54061fd552e698295fe
- **PASS** `run27-usb-unplug-recovery-and-no-spin.patch` inputs/run27/usb-unplug-recovery-and-no-spin.patch SHA-256 730452bf2921d3c470b0d146ff8a43a28cf2e9f1a76fb21d7101011f89c46ebd
- **PASS** `run27-backlight-bl-enable-and-buttons-reliability.patch` inputs/run27/backlight-bl-enable-and-buttons-reliability.patch SHA-256 b15ea67defae5d623b3331fb8cef97ae90ced13c4baa65e822cae2934aa52bbb
- **PASS** `run27-build-run44-kernel.py` inputs/run27/build-run44-kernel.py SHA-256 fe6009bd8438b48fe9ef0f474b56e89bab4c0a98891a541e6fb2d930eba43760
- **PASS** `run27-prepare-run44.sh` inputs/run27/prepare-run44.sh SHA-256 e30ceb7b4c281022d679d3e4739cace3a906a5cacc80c3bc8df37911a41b046f
- **PASS** `run27-safari-submission.patch` inputs/run27/safari-submission.patch SHA-256 c1b6ad6db7f98b57b156734bc956e4eb5428f7ecacf57d1d4099b04b0f7edd1f
- **PASS** `run27-safari-webkit-completion.patch` inputs/run27/safari-webkit-completion.patch SHA-256 88342ad7559fbcdc5337ca3e10713be8263bc53fe0ee7a0c7eec41186de15ad0
- **PASS** `run27-safari-surface-flush-fix.patch` inputs/run27/safari-surface-flush-fix.patch SHA-256 8fde0edc475eabe034f7ba779b3301271c6dbc181f97562dc5dc92cc4382e179
- **PASS** `run27-safari-tile-sync.patch` inputs/run27/safari-tile-sync.patch SHA-256 8b271dd2e3946c7f0bb23934b9b586103c2650a62263e5a9fac6becb0f4357b3
- **PASS** `run27-safari-bridge-wait-submitted.patch` inputs/run27/safari-bridge-wait-submitted.patch SHA-256 a93a8b7d59e0edb4f833a9f3b418f320054c5e5135221d4bda84ef9d671184cd
- **PASS** `run27-safari-host-page-shadow.patch` inputs/run27/safari-host-page-shadow.patch SHA-256 0d02a7a911fd494c9b6487222dc6cc1bbf2164fd48a313bcd807e83031ababaa
- **PASS** `run27-safari-bridge-host-policy.patch` inputs/run27/safari-bridge-host-policy.patch SHA-256 351917e74eb14ad45ab4e0cf53374c2af50c157cc4ca10ee6b81ecc4d8ff3bd4
- **PASS** `run27-safari-render-server-checked.patch` inputs/run27/safari-render-server-checked.patch SHA-256 93305f3f7ad70221c8d63895457c71292889c296933b5c540446e23b3696fbb9
- **PASS** `run27-safari-single-sync.patch` inputs/run27/safari-single-sync.patch SHA-256 c3dd9badcce148312d5c2c0a62d0e8bbf2e6175bd21f28e031aaccb26594abbb
- **PASS** `run27-metal-rotated-framebuffer-row-pitch.patch` inputs/run27/metal-rotated-framebuffer-row-pitch.patch SHA-256 633992f67910e84e1f8c14e447b718a5e451d82c33cfb5b28e191100072a4a27
- **PASS** `run27-metal-rotated-tiled-fastpath.patch` inputs/run27/metal-rotated-tiled-fastpath.patch SHA-256 1b4d98880ac728c60a71c70eb20a11a1a1f4a71d9da8fa3305085883859d458c
- **PASS** `run27-metal-sandbox-shader-cache.patch` inputs/run27/metal-sandbox-shader-cache.patch SHA-256 5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9
- **PASS** `run27-build-run44-graphics.sh` inputs/run27/build-run44-graphics.sh SHA-256 9ff2e5d8685a1a3742ae718f48a4c5b6a044382c67ee5fa0e618e266db26e596
- **PASS** `run27-graphics-metadata.py` inputs/run27/graphics-metadata.py SHA-256 4b7f28c2aa6ccf0663fe7b0caaec3b47d1b130e29e2e68f3ccfe698103747ebe
- **PASS** `run27-sign-run44.sh` inputs/run27/sign-run44.sh SHA-256 2d2769b23b2af7bb830aa8b088a905eac96b9270bb95bb3ca45c3f9daccadb25
- **PASS** `run27-adrenoprobed-hotdebug.patch` inputs/run27/adrenoprobed-hotdebug.patch SHA-256 89d85199eb8fd912c295ee49739832ecfea0c5754f251c34a5670d833ffe7019
- **PASS** `run27-native-elish-debug-binmode-persist.patch` inputs/run27/native-elish-debug-binmode-persist.patch SHA-256 6949fcb4fdc301917fb9669049b58942ca6dd4efb73cddc53296227920988b85
- **PASS** `run27-native-elish-debug-force-migration.patch` inputs/run27/native-elish-debug-force-migration.patch SHA-256 25c9c8dbf28c2e27b6c8a0daff00e06a7e26d42e930b94c4ec35c6c734698ef1
- **PASS** `run27-native-elish-debug-clear-migration.patch` inputs/run27/native-elish-debug-clear-migration.patch SHA-256 1503736396637e863bb018b8dcf312220ba67d4ea149b0d7ea0ba1eb384cbf11
- **PASS** `run27-build-daemon.sh` inputs/run27/build-daemon.sh SHA-256 2ab2d5e31fdbb4822b632db5ba8be8bdbee680ff60923df1155b0dc4dee86463
- **PASS** `run27-sign-daemon.sh` inputs/run27/sign-daemon.sh SHA-256 f00b23d400e87a48e22f9e94f78ca9a781212efe2179dc8ce7eef1255ed85ec2
- **PASS** `patches.closed_inventory` Every worktree patch is listed
- **PASS** `kernel.patches.inventory` ["apple-only-cpu-tunables", "architectural-timer-entry", "armvirt-platform-personality", "cxx-flag-dependencies", "disabled-deferred-reclaim", "external-archive-dependencies", "kernel-sdk-root", "local-availability", "mockfs-intermediate-lookup", "mockfs-memory-device-width", "mockfs-statfs", "mockfs-test-file", "mockfs-typed-allocation", "native-4k-bootstrap-capacity", "native-4k-signature-hash-cache", "native-4k-user-abi", "native-aes-personality", "native-arm-pan", "native-dt-panic-region", "native-lookup-trace", "native-priv-work-interval", "native-quiet-managed-page-report", "native-text-fixup", "native-trust-cache-runtime", "native-union-getattrlistbulk", "native-union-lower-directory", "native-work-interval-soft-fail", "native-work-interval-trace", "native-work-interval-instance", "non-apple-cache-monitor", "non-apple-iommu-bootstrap", "non-apple-pmap-field", "null-root-media", "offline-component-load-probes", "offline-legacy-start", "offline-native-gpu-broker", "offline-owner-boot-manifest", "offline-owner-cache-carrier", "offline-owner-root-binding-audit", "offline-owner-root-crypto-probe", "offline-owner-systemos-mount", "offline-owner-z-air-init", "offline-pgz-alignment-probe", "pgz-aligned-validation", "public-entitlements-header", "published-freezer-condition", "source-corecrypto14-bootstrap", "source-machine-layer", "source-pthread-bootstrap", "zzw-native-adreno-sandbox-grant", "zzwb-native-sandbox-grant-set-properties", "zzx-pmap-sync-64bit-pa", "zzy-native-gpu-addon-mount", "zzy-staged-system-apps", "zzyb-native-cryptex-os-view", "zzyc-owner-skip-launch-constraints", "native-smp-secondary", "native-smp-type-clusters", "sheng-platform-power", "zzz-boot-progress", "xnu-security-init", "xnu-sparse-index", "elish-no-dit", "elish-prng-random", "elish-ramoops-kprintf", "elish-bsd-init", "elish-rtc-init", "elish-adt-interrupt-parent", "t970-three-clusters", "elish-launchd-policy", "t970-sandbox-grant-entitlement", "t970-memory-outside", "t970-shutdown-failsafe", "t970-union-statfs-fsid", "t970-union-ro-create", "t970-wifi-service-mount", "t970-audio-addon-mount", "elish-bluetooth-launchd", "dpu-gop-guard", "dpu-cache-clean", "sensors-merge", "sensors-cb6-guard", "sensors-build-dedup", "release-recipe-consumers", "cpu-thermal-90-95-84", "wifi-ifup-notification", "wifi-autojoin-diagnostics-safe", "audio-async-amp-apr-fix", "battery-smb5-icl-fix", "t970-wifi-autojoin-trace", "wifi-running", "wifi-rates", "sensors-ipcc-shared-irq", "als-autobrightness", "wifi-autojoin-r3-fix", "rc7b-touch-audio-sleep-loc", "elish-sleep-gop", "elish-sleep-uart-sk", "rotation-live-fix", "als-live-fix", "als-run7b-backlight", "run8-sleep-loc", "backlight-transition-retry", "elish-rtc-restore", "rtc-wallclock-fix", "run9b-rtc-calibration.patch", "run9b-armdt-clock-bounds.patch", "mic-capture-v4", "periph-merge-run8", "run10b-stage2-fixes", "run16-mic-wcd938x-fix-v2.patch", "run17c-pogo-xhci-bringup-v3.patch", "run20-haptics-stylus-bringup-v1.patch", "run25-als-backlight-run25-v1.patch", "run26-gpu-com12-diagnostics.patch", "run26-wifi-autojoin-service-fileops.patch", "run26-kern-exec-addon-and-fileops.patch", "run26-wifi-autojoin-ioctls.patch", "run26-ramoops-async.patch", "run26-wifi-autojoin-fileops-init.patch", "run27-kernel-hotdebug-fast.patch", "run27-route-wb-rssi-bounds.patch", "run27-usb-cdc-fast.patch", "run27-qcom-dwc3-chain-pipeline.patch", "run27-elish-ufs-debug-frame-continuity.patch", "run27-elish-debug-device-512k-ring.patch", "run27-pmap-batch-wimg-flush.patch", "run27-native-legacy-display-uncached-read.patch", "run27-native-legacy-display-blank-backlight.patch", "run27-gpu-memlimit-admission-and-gles.patch", "run27-usb-unplug-recovery-and-no-spin.patch", "run27-backlight-bl-enable-and-buttons-reliability.patch"]
- **PASS** `kernel.scripts.inventory` ["build-kernel", "prepare-kernel", "core-patch-plan", "core-prepare-xnu", "core-kernel", "core-corecrypto", "core-native-aes", "build-root-policy", "core-build-arm-driver", "build-storage-bindings", "build-ufs", "core-build-mockfs", "build-power", "build-link-stubs", "core-build-pthread", "build-touch", "build-usb", "build-power-ux", "build-gop", "build-adreno", "build-audio", "build-bt", "build-wifi-probe", "build-wifi", "pack-persist", "core-payload", "pack-image-verify", "core-bootimg", "sprint-xnu-series", "build-sprint.sh", "pack-sprint.py", "run-preflight.sh", "run4-build-sprint.sh", "run4-pack-sprint.py", "run4-run-preflight.sh", "build-sheng-hid-input", "run5b-build-sprint.sh", "run5b-pack-sprint.py", "run5b-run-preflight.sh", "run7b-build-sprint.sh", "run7b-verify-wsl.py", "run7b-link-wsl.py", "run8-run-wsl.sh", "run8-pack-sprint.py", "run8-build-kernel.py", "run8-link-wsl.py", "run8-verify-baseline.py", "run9b-run-wsl.sh", "run9b-verify-wsl.py", "run9b-build-run9.py", "run9b-pack-run9.py", "run9b-verify-source-replay.sh", "run10-run-wsl.sh", "run10-prepare-source.sh", "run10-build-run10.py", "run10-compile-ButtonProbe", "run10-compile-ElishBacklight", "run10-compile-ElishBattery", "run10-compile-ElishPenCharger", "run10-compile-ElishPeripherals", "run10-compile-ElishPogo", "run10-compile-ElishPowerI2c", "run10-compile-ElishStylus", "run10-compile-ElishTouchBridge", "run10-compile-ElishUfs-late", "run10-compile-ElishUfs", "run10-compile-HidInputProbe", "run10-compile-NativeHidInput-late", "run10-compile-NativeHidInput", "run10-compile-NovatekNT36523", "run10-compile-QcomDwc3Host", "run10-compile-ShengPlatformPower-late", "run10-compile-ShengPlatformPower", "run10-compile-T970Apr", "run10-compile-T970Audio", "run10-compile-T970AudioService-late", "run10-compile-T970AudioService", "run10-compile-TouchState", "run10-pack-run10.py", "run10b-run-wsl.sh", "run10b-build-run10b.py", "run10b-pack-run10.py", "run10b-record-source-delta.sh", "run16-run-wsl.sh", "run16-build-run16.py", "run16-pack-run16.py", "run17c-run-wsl.sh", "run17c-build-run17c.py", "run17c-pack-run17c.py", "run20-run-wsl.sh", "run20-build-run20.py", "run20-pack-run20.py", "run25-build-run25.sh", "run25-build-run25.py", "run25-pack-run25.py", "run26-run26-wsl.sh", "run26-pack-run26.py", "run26-verify-release-invariants.py", "run26-build-kernel-run26.py", "run27-pack-run44.py", "run27-pack-b2-daily-addon.py", "run27-run44-wsl.sh", "run27-verify-release-invariants.py", "run27-build-run44-kernel.py", "run27-prepare-run44.sh"]
- **PASS** `NativeAdrenoMetal.patches.inventory` ["metal-features", "metal-cache", "metal-bo-publish", "translator-ios-vm", "0001-graphics-widgets", "safari-render-fix", "widget-renderer-fix", "widget-cache-retry", "run26-metal-plugin-cache-turnip-diagnostics.patch", "run26-metal-frontend-rendering.patch", "run27-safari-submission.patch", "run27-safari-webkit-completion.patch", "run27-safari-surface-flush-fix.patch", "run27-safari-tile-sync.patch", "run27-safari-bridge-wait-submitted.patch", "run27-safari-host-page-shadow.patch", "run27-safari-bridge-host-policy.patch", "run27-safari-render-server-checked.patch", "run27-safari-single-sync.patch", "run27-metal-rotated-framebuffer-row-pitch.patch", "run27-metal-rotated-tiled-fastpath.patch", "run27-metal-sandbox-shader-cache.patch"]
- **PASS** `NativeAdrenoMetal.scripts.inventory` ["build-metal-plugin", "build-metal-bridge", "run8-run-wsl.sh", "run8-pack-sprint.py", "run8-build-metal.sh", "run8-build-metal-metadata.py", "run8-sign-metal.sh", "run26-run26-wsl.sh", "run26-pack-run26.py", "run26-verify-release-invariants.py", "run26-build-metal-run26.sh", "run26-build-metal-metadata.py", "run26-sign-metal-run26.sh", "run27-pack-run44.py", "run27-pack-b2-daily-addon.py", "run27-run44-wsl.sh", "run27-verify-release-invariants.py", "run27-build-run44-graphics.sh", "run27-graphics-metadata.py", "run27-sign-run44.sh"]
- **PASS** `libvulkan_freedreno.patches.inventory` ["turnip-darwin-kmd", "turnip-retire-safe"]
- **PASS** `libvulkan_freedreno.scripts.inventory` ["build-turnip"]
- **PASS** `unixnu-wpa_supplicant.patches.inventory` ["supplicant-tkip"]
- **PASS** `unixnu-wpa_supplicant.scripts.inventory` ["prepare-supplicant"]
- **PASS** `T970Audio.patches.inventory` ["rc7b-touch-audio-sleep-loc", "mic-capture-v4", "run10b-stage2-fixes"]
- **PASS** `T970Audio.scripts.inventory` ["build-hal", "audio-pack", "run7b-verify-wsl.py", "run7b-pack-sprint.py", "run10-build-run10.py", "run10-compile-T970AudioPlugIn", "run10-compile-HAL-link", "run10-compile-HAL-sign", "run10-verify-hal-native.sh", "run10-pack-run10.py", "run10b-build-run10b.py", "run10b-pack-run10.py"]
- **PASS** `BTAudioHALPlugin.patches.inventory` []
- **PASS** `BTAudioHALPlugin.scripts.inventory` ["pack-daily-addon"]
- **PASS** `xpc/launchd.plist.patches.inventory` ["rtc-wallclock-fix", "wifi-ajprefs-trigger"]
- **PASS** `xpc/launchd.plist.scripts.inventory` ["pack-daily-addon", "run9b-pack-run9.py"]
- **PASS** `com.apple.jetsamproperties.J120.plist.patches.inventory` []
- **PASS** `com.apple.jetsamproperties.J120.plist.scripts.inventory` ["pack-daily-addon", "run5b-pack-sprint.py", "run27-pack-run44.py", "run27-pack-b2-daily-addon.py", "run27-run44-wsl.sh", "run27-verify-release-invariants.py"]
- **PASS** `DarwinBoot.patches.inventory` ["darwinboot-watchdog"]
- **PASS** `DarwinBoot.scripts.inventory` ["build-loader"]
- **PASS** `adrenoprobed.patches.inventory` ["run27-adrenoprobed-hotdebug.patch", "run27-native-elish-debug-binmode-persist.patch", "run27-native-elish-debug-force-migration.patch", "run27-native-elish-debug-clear-migration.patch"]
- **PASS** `adrenoprobed.scripts.inventory` ["build-metal-plugin", "run27-pack-run44.py", "run27-pack-b2-daily-addon.py", "run27-run44-wsl.sh", "run27-verify-release-invariants.py", "run27-build-daemon.sh", "run27-sign-daemon.sh"]
- **PASS** `slpi-firmware.patches.inventory` []
- **PASS** `slpi-firmware.scripts.inventory` ["pack-sprint.py"]
- **PASS** `wifi-prefs-summary.patches.inventory` ["wifi-native-diagnostics", "wifi-ajprefs-trigger"]
- **PASS** `wifi-prefs-summary.scripts.inventory` ["wifi-prefs-summary.c", "run4-build-native.sh", "run4-pack-sprint.py", "run9b-build-run9.py", "run9b-sign-daemons.sh", "run9b-pack-run9.py"]
- **PASS** `wifi-debug-template.patches.inventory` ["wifi-native-diagnostics"]
- **PASS** `wifi-debug-template.scripts.inventory` ["run4-pack-sprint.py"]
- **PASS** `elish-rtc-sync.patches.inventory` ["rtc-wallclock-fix", "run9b-rtc-calibration.patch"]
- **PASS** `elish-rtc-sync.scripts.inventory` ["run9b-verify-wsl.py", "run9b-sign-daemons.sh", "run9b-pack-run9.py"]
- **PASS** `xpc/launchd.plist.sig.patches.inventory` ["rtc-wallclock-fix", "wifi-ajprefs-trigger"]
- **PASS** `xpc/launchd.plist.sig.scripts.inventory` ["run9b-pack-run9.py"]
- **PASS** `Payloads/kernel.macho.trustcache.patches.inventory` ["rtc-wallclock-fix", "wifi-ajprefs-trigger", "run9b-rtc-calibration.patch", "mic-capture-v4", "run10b-stage2-fixes"]
- **PASS** `Payloads/kernel.macho.trustcache.scripts.inventory` ["run9b-pack-run9.py", "run10-pack-run10.py", "run10b-pack-run10.py", "run26-run26-wsl.sh", "run26-pack-run26.py", "run26-verify-release-invariants.py", "run27-pack-run44.py", "run27-pack-b2-daily-addon.py", "run27-run44-wsl.sh", "run27-verify-release-invariants.py"]
- **PASS** `daemons/org.unixnu.elish.rtc-sync.plist.patches.inventory` ["rtc-wallclock-fix"]
- **PASS** `daemons/org.unixnu.elish.rtc-sync.plist.scripts.inventory` ["run9b-pack-run9.py"]
- **PASS** `daemons/org.unixnu.elish.wifi-prefs-summary.plist.patches.inventory` ["wifi-ajprefs-trigger"]
- **PASS** `daemons/org.unixnu.elish.wifi-prefs-summary.plist.scripts.inventory` ["run9b-pack-run9.py"]
- **PASS** `Payloads/kernel.macho.adt.patches.inventory` ["periph-merge-run8"]
- **PASS** `Payloads/kernel.macho.adt.scripts.inventory` ["run10-pack-run10.py", "run12-run-wsl.sh", "run12-pack-run12.py", "run13-run-wsl.sh", "run13-pack-run13.py"]
- **PASS** `Payloads/kernel.macho.gpuaddon.patches.inventory` ["run26-metal-plugin-cache-turnip-diagnostics.patch", "run26-metal-frontend-rendering.patch", "run27-safari-submission.patch", "run27-safari-webkit-completion.patch", "run27-safari-surface-flush-fix.patch", "run27-safari-tile-sync.patch", "run27-safari-bridge-wait-submitted.patch", "run27-safari-host-page-shadow.patch", "run27-safari-bridge-host-policy.patch", "run27-safari-render-server-checked.patch", "run27-safari-single-sync.patch", "run27-metal-rotated-framebuffer-row-pitch.patch", "run27-metal-rotated-tiled-fastpath.patch", "run27-metal-sandbox-shader-cache.patch", "run27-adrenoprobed-hotdebug.patch", "run27-native-elish-debug-binmode-persist.patch", "run27-native-elish-debug-force-migration.patch", "run27-native-elish-debug-clear-migration.patch"]
- **PASS** `Payloads/kernel.macho.gpuaddon.scripts.inventory` ["run26-run26-wsl.sh", "run26-pack-run26.py", "run26-verify-release-invariants.py", "run27-pack-run44.py", "run27-pack-b2-daily-addon.py", "run27-run44-wsl.sh", "run27-verify-release-invariants.py"]
- **PASS** `build.kernel` {"artifact_sha256": "8f31aeb927302245dba82e19842da9b8f33709df6a96d8e339e0795e182cabfd", "patches": [{"id": "apple-only-cpu-tunables", "sha256": "91e431249a4d756bfca8b1800b4b283340c86d1899ec8196a2fe873e8d3c251e"}, {"id": "architectural-timer-entry", "sha256": "809b0c951545d889a2a37c730189283e7e890340894bab6d937c914dbd20b8e5"}, {"id": "armvirt-platform-personality", "sha256": "00e7054c9ff2ae82b66f27bfbefd7620e9000503ea5b38b80aa90aab1e4b7225"}, {"id": "cxx-flag-dependencies", "sha256": "a435e8797ed24a8338db53d0eaac49c163f90170c1fb7946d0c5cdee9d7d4b52"}, {"id": "disabled-deferred-reclaim", "sha256": "817a0b017aebb21f773aafe2b92a81be076abc66e29275d57220635339a407e1"}, {"id": "external-archive-dependencies", "sha256": "0a571de8361845266d7d419b0b3d5ebadbef986840c7e06eb981c0960d7fe374"}, {"id": "kernel-sdk-root", "sha256": "2bcf10f4bf171afbc358cb64e9bc742563dd21f5eadf0e7a17936e87fa8ba43d"}, {"id": "local-availability", "sha256": "a051857d524f8836068fd2f1182ebe9e9d9ccf28b9560fb27ad634b0cb93270e"}, {"id": "mockfs-intermediate-lookup", "sha256": "51a5b76873c2a39b777bd4f1f5e78730ce72e93d548de6fbe4655f107731fa00"}, {"id": "mockfs-memory-device-width", "sha256": "506f4ba36e30a700f0d27370d07abbde6e2c689d13fbad3400a6b940569ae30a"}, {"id": "mockfs-statfs", "sha256": "58c9a51909b12dca9cd1ac2fdb94be748b43be1c979383b9504a0304fb16a809"}, {"id": "mockfs-test-file", "sha256": "4a1ef86e0bdca7b633f59885961be1939574f8ba9814d1d75ebbfd0a7a8bd919"}, {"id": "mockfs-typed-allocation", "sha256": "44dfe8ea590336fae48a4d5f7b8fd478a435d591a34ba77fe1d0a961c630ad57"}, {"id": "native-4k-bootstrap-capacity", "sha256": "4ac39b497d88b28432bc7844c7137c8d2acc1992bef53f68c3512523a80b13a3"}, {"id": "native-4k-signature-hash-cache", "sha256": "a12be973c4eb525cb4309c759d5bae970b158f2928f284615ba6d6969f445eb4"}, {"id": "native-4k-user-abi", "sha256": "981ac483ae898426486aab475e22b2286bc1d820ad047c566182c3fbf435f6d4"}, {"id": "native-aes-personality", "sha256": "02fe52c87a6bd801e602d03b54ce51de1362a2f2c6f75f5fc08122d3901aefff"}, {"id": "native-arm-pan", "sha256": "7948f0ca8ad0ac5313a32bc8d9377290f88a7d64c880bbfac8e2b4c092e916f6"}, {"id": "native-dt-panic-region", "sha256": "b60c2a9a72ea23832f1e64348a5c5d1152cf05db6c156283dd8a93c804cd89cb"}, {"id": "native-lookup-trace", "sha256": "a9636d507e1d03fa87e79ec28d6f2007bb5f2563052e863a0de5b75cef21717f"}, {"id": "native-priv-work-interval", "sha256": "6250b487e67dd35e97da59cc79040aa5d73f11106fbe5bc07e81047c4c33e2ed"}, {"id": "native-quiet-managed-page-report", "sha256": "3044601dad4bcb731a46285e65e82129bbc3a6d5e85138e29543b06f18d13a3c"}, {"id": "native-text-fixup", "sha256": "c4dabb43d79fe23970ef24498f9cccaf15d1a9f6af23b7f2952bd75b3f248d9b"}, {"id": "native-trust-cache-runtime", "sha256": "19e000ca6f70a8ddfefa503d2936894dd8315fae3ca2fb3e50d666d65252de79"}, {"id": "native-union-getattrlistbulk", "sha256": "f5d665fd7250717cfacced8408a0b94f282eb2764e514f61a378f7d085c7a03b"}, {"id": "native-union-lower-directory", "sha256": "b39e077b190134caae1842d07758795bf15b408eb637701a41b603825e5d563b"}, {"id": "native-work-interval-soft-fail", "sha256": "b163b85e0340abf2da104527a3b5c3c4e72abe6cacabb3bacb6001e84a67f3fe"}, {"id": "native-work-interval-trace", "sha256": "f2c11511c172929572c3b075b0b0f3b8ae2c63d6f229c489c0339acc4f39815c"}, {"id": "native-work-interval-instance", "sha256": "807df62245701f999fb5c7033a9f03a4fab195e619a0c0607fd6481d19d4c1c8"}, {"id": "non-apple-cache-monitor", "sha256": "116ee4e61fb68e4a403049e349ceb23334e2eff0bec0eb11dc3bd5f3259fabdf"}, {"id": "non-apple-iommu-bootstrap", "sha256": "a53aaf1073976aed1561cb609763c7a4214e245a50fb534cc77b643808df9e70"}, {"id": "non-apple-pmap-field", "sha256": "82fe0a5021d59ddb766884f802f960ad67d61be63596f0bde136bf3875ff3ff8"}, {"id": "null-root-media", "sha256": "a67ce9afd5af8178e83089ace6ce5d21f5e820b69e4c70dfc2cdae1be274678a"}, {"id": "offline-component-load-probes", "sha256": "288ee8544fef056ebaf5da0d4740d0170788d3c14b6b3b78de140e7d966b8ecb"}, {"id": "offline-legacy-start", "sha256": "a6ed6012f215e2c13c09f1b89fe986616af0a0674b0f6e4afd2194d4b8de4c0c"}, {"id": "offline-native-gpu-broker", "sha256": "dc7590c3298ead78a843f098d3f47df57350e15b30746890b162a24b6eb182f5"}, {"id": "offline-owner-boot-manifest", "sha256": "840a73448459b0ddad1ad7d8525ffb3bd0826d58a7e732f8283a4222c2df175e"}, {"id": "offline-owner-cache-carrier", "sha256": "11b292274599c7161d5eaef627d11934166b136c5e8c31098bcabb2569da3d0e"}, {"id": "offline-owner-root-binding-audit", "sha256": "f77d07af625d8cf2404185717e58738841ff453735f260fd7dc3c4e8526a4e69"}, {"id": "offline-owner-root-crypto-probe", "sha256": "35415f0a13a2770d835f0e837ecc47e6fa51934a6faa1edfc6900e5f5d479e4d"}, {"id": "offline-owner-systemos-mount", "sha256": "42d5642e103d25955db2864ef4cb63a2c14ae94a43b71ac2418b1e587f8de46c"}, {"id": "offline-owner-z-air-init", "sha256": "5b1b1252a0614eee6926fb05def89c49008a6d891dc8760e7d126d1a444ac6d9"}, {"id": "offline-pgz-alignment-probe", "sha256": "632daaab2392352c69226670750285ead5bbf5aa90ea93198a7c79525a23ea0f"}, {"id": "pgz-aligned-validation", "sha256": "b1c0e2a78de033f9c9b234820e9be93756dcd6765af8a1ecb76b209476058f25"}, {"id": "public-entitlements-header", "sha256": "c6922bcfde308a02b39570f5f9af8d24e4cf4d88254a80e80218b6d410a784b8"}, {"id": "published-freezer-condition", "sha256": "644646451d10ea720414c8ed7b31a5aa63846018a3bb686b966565169fbc9688"}, {"id": "source-corecrypto14-bootstrap", "sha256": "76866e70f23362857d3b1d790b5fdc1f6076fcd21a7a305d805d3401e968d3c9"}, {"id": "source-machine-layer", "sha256": "1538783d2e5956f8ba65baeca4e9490711c43b8825123860847778b256291573"}, {"id": "source-pthread-bootstrap", "sha256": "1bbf00cc2b4e8f227dddf2807818d10e07325beea8e6c2c0b12106228d31d643"}, {"id": "zzw-native-adreno-sandbox-grant", "sha256": "07992b1f83014191fcf422d6924fa53b3008560d9eb73a4d2cf340941e564c56"}, {"id": "zzwb-native-sandbox-grant-set-properties", "sha256": "20ceb08c197d4da0f30e59a42db6a0ab8a2a3109218c3204e67ee2956423381b"}, {"id": "zzx-pmap-sync-64bit-pa", "sha256": "b8419e7779f49c9c5360a8ae8e9b52a78968511a9e24e43b9edb799793e04496"}, {"id": "zzy-native-gpu-addon-mount", "sha256": "106126120b68bd5a841e28e5db276680b03de1511e00ace59fdee58ff82c929d"}, {"id": "zzy-staged-system-apps", "sha256": "66ebb3560de7be02e391a5a93c7d84edcf08e508e2c1b005445538c11d09f373"}, {"id": "zzyb-native-cryptex-os-view", "sha256": "299b2c9b2e25168512e95340864b7ae728103164b942f18bb700285267e4836a"}, {"id": "zzyc-owner-skip-launch-constraints", "sha256": "860ee4868bdf227e3311ae1e8d647e55f04aa530c9a5a1ab4a892fe03bf117c4"}, {"id": "native-smp-secondary", "sha256": "cc16c2d53cbcc50eb2547e2c6f5b61f325348d07495378d9cdf187246b4d315c"}, {"id": "native-smp-type-clusters", "sha256": "52b04ec067c74afbe35be49a540b75ebbc5b9d0449ce237df1e82848541e57e4"}, {"id": "sheng-platform-power", "sha256": "6e68dbcdac670624f2a9806a61fef42110bfe6586029b3f1a0acb068c3a23ec2"}, {"id": "zzz-boot-progress", "sha256": "6e04d6ebe9035bb897920eceb3f6fddef1f5c6d0afa771a1f39dce741ee9b2be"}, {"id": "xnu-security-init", "sha256": "f9ea76df15b01c8073c0fe8e38a1c05ac9db9202c393811756f6b616275b4675"}, {"id": "xnu-sparse-index", "sha256": "d0a2da8ca1a0b4021629b0ecaadad20c0e6cf7b3205f8d780242a60034f44d91"}, {"id": "elish-no-dit", "sha256": "305fc8eda6e7c3cc65213f0276ccfd432d7bd1d925a24f646d75740c599c9387"}, {"id": "elish-prng-random", "sha256": "8c31d248afe4204330818bec1bdf3360b9473b380ad88932aab705a762a1e8d0"}, {"id": "elish-ramoops-kprintf", "sha256": "94f7eebdd9591dc77ec27b7570043721f2a82c96ed8728c3d200c8813a2340e9"}, {"id": "elish-bsd-init", "sha256": "79cf2db5571fe0c11d4f0ecd5260bbc387e236c66183755e0d24aa06cdbefc0d"}, {"id": "elish-rtc-init", "sha256": "a091290451711370070fea9014eaa6f7da4f560f1af8388e95ae366f7a71b36a"}, {"id": "elish-adt-interrupt-parent", "sha256": "d565667742aaacd8e5da8c775c1a9e065528b3b18c7b699b05c3a60f877760cc"}, {"id": "t970-three-clusters", "sha256": "65e66de0e2da1e0c24cb05893da9722a7a5ffeaa9aeb1fc461d88ae349671f8b"}, {"id": "elish-launchd-policy", "sha256": "4b25f6258f302901217f38f3259158634bb715f34990cda9bf31dfd905905f78"}, {"id": "t970-sandbox-grant-entitlement", "sha256": "91f81425ea10ffdc0511363e7606f5a26b6f8aad76e24e9a67700269e4257ae3"}, {"id": "t970-memory-outside", "sha256": "2b3387f1b2b1585b5baacf870ea163a6ec37a81d72017436552f7bfb43e4c164"}, {"id": "t970-shutdown-failsafe", "sha256": "adfdc553da09979bdc269b43b342e20dce19d54b5216ba30b82ae6a501fe0d1b"}, {"id": "t970-union-statfs-fsid", "sha256": "b937aeadafdff9da74a39d5bd6c9977a7ae579f86920a5da741dd416808df617"}, {"id": "t970-union-ro-create", "sha256": "4211c568e0adde4c3dcb277608687ee54b5cfc053adc147282cbfea8a77913f4"}, {"id": "t970-wifi-service-mount", "sha256": "a9decc43889c4f080ae464b4deda635527f022af64573a5bb3acd89c863f869c"}, {"id": "t970-audio-addon-mount", "sha256": "4e5f10581f62ac350f7bdffe4da6946de97f188cfb1f5e2a78147beeac09b441"}, {"id": "elish-bluetooth-launchd", "sha256": "a8f7d7a606c5817439154947beed30805b5112808b7deac42fb8d6ce3d0c9fd8"}, {"id": "dpu-gop-guard", "sha256": "13d61b2535ae5898e19165fbbfd189d1f0c37aa6a5ebaca58b27064f15cbc9f8"}, {"id": "dpu-cache-clean", "sha256": "2689407a0f071a99b8345702caf57c5b324c540f9ce520df299edaf0107b4a24"}, {"id": "sensors-merge", "sha256": "cb90dd4c54f045c0c3e60e31a5820f7e4595351a26f835bdccddb3a853ce0352"}, {"id": "sensors-cb6-guard", "sha256": "b118f885fe4a834c01dce477e40e256853e56d58b49ae2ef575ce59cab13f742"}, {"id": "sensors-build-dedup", "sha256": "8fa1353f00d1bf9da29ff1ede78cfc430c59ba610dcd377f2e676c4f9c5e7325"}, {"id": "release-recipe-consumers", "sha256": "2aa25ea7964b05d88bb765f055cc54fcf537058111f0665a7c8a7be0d911dea9"}, {"id": "cpu-thermal-90-95-84", "sha256": "21e583d43c3135826920c72335f92441ac00b189eca448103ccd46bd75fc8372"}, {"id": "wifi-ifup-notification", "sha256": "bd7dbceef744024400374619d2c2341a3cbcd10916e8084c4c40693fac452b43"}, {"id": "wifi-autojoin-diagnostics-safe", "sha256": "5971fb90a4a72a57c767c99e266a754fdf53d77a2bfb71dca9b2a22e800b9269"}, {"id": "audio-async-amp-apr-fix", "sha256": "f0aee04d9e82da6c6b42d9595dadc94de71951ee886d9b31bce996c433ced0ff"}, {"id": "battery-smb5-icl-fix", "sha256": "177069885a95389866c12e8a3400fc19a34450ddddb3c8bb5870744cf3658a83"}, {"id": "t970-wifi-autojoin-trace", "sha256": "f1b81008486fc518218fda18ca8e19924e50532bb3b90ef0cd594ce46935ab4f"}, {"id": "wifi-running", "sha256": "62cff9663b155b503ab5e785c31e17ff94e935f304437357a62a48cff2b2e58e"}, {"id": "wifi-rates", "sha256": "7f160838cef2d9311a0c5b601d69352db8a686d5aad55695d2a769279b06ae72"}, {"id": "sensors-ipcc-shared-irq", "sha256": "ee99b8267344bf2397eabc6d58a5b3ec4154b99a6f77d294ddb6232187ade03f"}, {"id": "als-autobrightness", "sha256": "7b96c88c5c45af4933b26e11ad1faf443d2fe93fbb232001bb401d4cf1c475aa"}, {"id": "wifi-autojoin-r3-fix", "sha256": "2ba4d57aa8ad5dee09cafa8c60dacc7be578e6991ebc5870865912fdcd056b45"}, {"id": "rc7b-touch-audio-sleep-loc", "sha256": "c0a5d95ab139db5dbc2f7313910af594c8f62747ce1f5cfea30a497b5f0c0b1c"}, {"id": "elish-sleep-gop", "sha256": "40c129131f63e6e5ca45fea6006f250415550f2bff91793a70733fbf77964ff2"}, {"id": "elish-sleep-uart-sk", "sha256": "d78fe80b7322a9da86e33bc21927caf751a6979ee498ddcc4fb3e4eeb32542d6"}, {"id": "rotation-live-fix", "sha256": "fa3fff5459b20c81822c76fb02b961a12c485a681b8b7ef1d5025d125df4cedb"}, {"id": "als-live-fix", "sha256": "7e30194f401fdb738930c58dcb822589199dd6534f436f2ca02baed8fe1e1e5d"}, {"id": "als-run7b-backlight", "sha256": "966fd63c3f162076bc5697109e7efba54a613ae671c51b9a91d515f83ffbf6a9"}, {"id": "run8-sleep-loc", "sha256": "475ae12e0ccd0fd81b20f7816ee7f12cb72dd0733dcb29c230e851ba12873d2f"}, {"id": "backlight-transition-retry", "sha256": "0845bb783af4647130a94acb48a97e1eac017acffb9304ae972e66efca1f4d97"}, {"id": "elish-rtc-restore", "sha256": "fbfb55a0a1cf1688384a4cddc7be33ee5b79041573707ad01779623cdc2c4f02"}, {"id": "rtc-wallclock-fix", "sha256": "eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210"}, {"id": "run9b-rtc-calibration.patch", "sha256": "35f800b1c1f3544f2b237879ee2d852e676aafab7bcdd1eed93f7f46a78f9586"}, {"id": "run9b-armdt-clock-bounds.patch", "sha256": "ce5c246a8a56401c44fc5731a5ac8e1614d277f2253c11240fa4dc1c994e15f8"}, {"id": "mic-capture-v4", "sha256": "88cff2c6f4f094821c8c83d6a8c1e3269914a41abcaacb1b3d13c2a15fcba180"}, {"id": "periph-merge-run8", "sha256": "40eb6e46f8d46535eb193975ca73946815e958fb850dfe1292d6be4e3659219b"}, {"id": "run10b-stage2-fixes", "sha256": "1ba04136b43e0dc55021392100ef1ab3758d084a5751822afeef527a51902c61"}, {"id": "run16-mic-wcd938x-fix-v2.patch", "sha256": "ef8c0c5476f3bf56b7d95ef15fc741092f0ffd1016afdcefce26c4321694e491"}, {"id": "run17c-pogo-xhci-bringup-v3.patch", "sha256": "f3d05ef7d1ed94add70b44b1ae87c97fbc1b6e62ed2dd93c2af88de4901bd6b4"}, {"id": "run20-haptics-stylus-bringup-v1.patch", "sha256": "cd15c4c60ddc4a579f51b7d499e65a56e67a7826273f64ad87fdb776856abf0b"}, {"id": "run25-als-backlight-run25-v1.patch", "sha256": "b73adf5cfe4dbb32c13b41977f7a557a204758e5b74b6750f021476a960a2024"}, {"id": "run26-gpu-com12-diagnostics.patch", "sha256": "64c6de0b2346ba445a8799f56485d6e6ce6c5a31345a26eeb18f8b6b0ffa5b47"}, {"id": "run26-wifi-autojoin-service-fileops.patch", "sha256": "0087b3d71d5e732782a9878660cea71af34b725c020d314773d5a28c78aadfa2"}, {"id": "run26-kern-exec-addon-and-fileops.patch", "sha256": "33b05f25605a269b97606312dd28802d4b883d49981c44510b4b975172d70995"}, {"id": "run26-wifi-autojoin-ioctls.patch", "sha256": "5d08d53a90d2aac250d35ebc312b4daabb64e51342572f1108bbc4a6bb95d6b4"}, {"id": "run26-ramoops-async.patch", "sha256": "da8669816986fcf831d160d3808fa57767161498d4a59031340e3187489c4728"}, {"id": "run26-wifi-autojoin-fileops-init.patch", "sha256": "e258d893a34ba6a3d7882708f89f52042edae6ac9e2db284e47ee904ccf0558f"}, {"id": "run27-kernel-hotdebug-fast.patch", "sha256": "6a042642ec02094850322f09cec10605e56e633895c603ab12e04a5445442fc4"}, {"id": "run27-route-wb-rssi-bounds.patch", "sha256": "d295840f25fb315db8c116d99872ea8374f6aaee0057857645da035869f10283"}, {"id": "run27-usb-cdc-fast.patch", "sha256": "23df40359107c2847a377806c2af5c02b0bb4684e4eb2912cea39cacf1d2f617"}, {"id": "run27-qcom-dwc3-chain-pipeline.patch", "sha256": "c94306d0891aec7c4b7a8d3adf46035d390716d176f9a0f789c6a49c19a72209"}, {"id": "run27-elish-ufs-debug-frame-continuity.patch", "sha256": "c266601a19357325fe833abfa79c8148eec8ae3bed853282e35f89e1bc683a86"}, {"id": "run27-elish-debug-device-512k-ring.patch", "sha256": "99231afe9fdae46634be35984e6ec46b41ca47fdcbf4a1422c43cc7ba7be2f63"}, {"id": "run27-pmap-batch-wimg-flush.patch", "sha256": "346e1a73706de14c50568fabf8650267c70102299ed9fe70d9ebeba692a75d90"}, {"id": "run27-native-legacy-display-uncached-read.patch", "sha256": "8f5d6f73f16c6492b4915ce8da1852093fdee091f27cb1e4c5fb78f9971a5220"}, {"id": "run27-native-legacy-display-blank-backlight.patch", "sha256": "9e2102678291ebf576e2e33b756168842586216ec549cc9fa1e0e7a88a430345"}, {"id": "run27-gpu-memlimit-admission-and-gles.patch", "sha256": "9dca656d72033679a14b0b161ec1a525676c7bcaa488c54061fd552e698295fe"}, {"id": "run27-usb-unplug-recovery-and-no-spin.patch", "sha256": "730452bf2921d3c470b0d146ff8a43a28cf2e9f1a76fb21d7101011f89c46ebd"}, {"id": "run27-backlight-bl-enable-and-buttons-reliability.patch", "sha256": "b15ea67defae5d623b3331fb8cef97ae90ced13c4baa65e822cae2934aa52bbb"}], "scripts": [{"id": "build-kernel", "sha256": "4a38d2ecb65afb69431833943a18c421a2590d0904dbab2bf89e76cb529d0a1f"}, {"id": "prepare-kernel", "sha256": "fccc2c59440efc3426bd949f5077525736a9238c16362213feade8091999a931"}, {"id": "core-patch-plan", "sha256": "e6c768618a784c7e7ce36c710afcd83b4d35e8b19c252e830ac0085b0b55d6b2"}, {"id": "core-prepare-xnu", "sha256": "934af647cd26ceeb33873d27db16a8a12f9f73da54c30c227a6b63c0fccc367b"}, {"id": "core-kernel", "sha256": "3b51cb94193cfb0c1d8dda29b75c3743ae697bf64d9543b0b408666fd17aa349"}, {"id": "core-corecrypto", "sha256": "1d0dfaf7b4ef550f9facea04bf25f64d1d8dabdc8668d5b61d3a52a0e4e76efa"}, {"id": "core-native-aes", "sha256": "e1c49d7753a072aad1081c2e83638be02a6aa0b19da6051a1e9c4e7aea72420d"}, {"id": "build-root-policy", "sha256": "f60781e1c4bad0776840ad003addf3978bbf34fb5c99bef8090b437d64754294"}, {"id": "core-build-arm-driver", "sha256": "88cedb0be52e5615afab011a575ad3ddd78196129cf99528da1340703e124a2a"}, {"id": "build-storage-bindings", "sha256": "202c80badbf04b19c9dec83ebc4ab6ef29b2a8c573532a043776bcc1c93feff5"}, {"id": "build-ufs", "sha256": "a004cac86de98568ed5c541998af0e4028b0b8fffb01e85786d04e9d7e495bef"}, {"id": "core-build-mockfs", "sha256": "4abc2db627798d185cba14e8a68d9519c921a25745febfadff73f950c84b4206"}, {"id": "build-power", "sha256": "828b196891370f3c4ca50e70e4061c4691611c847070f7479e6e2c10d10b368c"}, {"id": "build-link-stubs", "sha256": "edc488025df4ff849676f80b12709617478a3bca63655306945e3e48d2e3d36e"}, {"id": "core-build-pthread", "sha256": "bd330716f1b141240e50b57dcf2700af4049b58cbe66ecdecc62144deb5047a8"}, {"id": "build-touch", "sha256": "21889a8ba78bd128ef1570ef3459953e6b857cfe8e4d627d3a7e2b7f90c503b5"}, {"id": "build-usb", "sha256": "1f45d4e37dba465ce2529418e3d3f52e9cafdd1c311c5645b322bc866dd6bb22"}, {"id": "build-power-ux", "sha256": "ce78e7ab87cee81ee621b3889fbffd677acf96732e6a2e204fd2322678cb2fbf"}, {"id": "build-gop", "sha256": "96537cfdc1cb25a15ab5403aea75c0b10e4e44d5523e8fb8e173021ea3574d4e"}, {"id": "build-adreno", "sha256": "48999bec2e41e4793f4d5809459ac1e4afe15870a545268a08f629aaea944595"}, {"id": "build-audio", "sha256": "c51e8329c5d41395cdaf9b27683d786102c899e5cd4a7d8d4d60205743e1a451"}, {"id": "build-bt", "sha256": "513894181364c5fe32f365281dd33d18aeae472aab2ed4a0b980fa2478590579"}, {"id": "build-wifi-probe", "sha256": "5e3c9b4eec21db7dedfcd2789e579b86536bf13e449c0d17a8389921319ebbaa"}, {"id": "build-wifi", "sha256": "fd48b83aef6e9d5b763a002507c5156a20ed7403968e3366c3dcbe79cfbe50ff"}, {"id": "pack-persist", "sha256": "a2f4070797ecb0be30cd4f8615cb048282ece8366eaae65c1e9df2461fbe83a4"}, {"id": "core-payload", "sha256": "8db513dffe5aa883db168f02c8836ab21f869210888612847e19108a89ec7d4d"}, {"id": "pack-image-verify", "sha256": "4c29a4712e0c98f9a2427438c8396a385b58e8e68f9ce4d0208d355c4746a12d"}, {"id": "core-bootimg", "sha256": "c664459aa7df45b4d4e6c6fdefd6ccf46d5ec922508f84c50ea93732bb212ec1"}, {"id": "sprint-xnu-series", "sha256": "5ca80cca47a0fc6ff729f7da2cfa4b0432b15c4b571302173e718a81c13510b0"}, {"id": "build-sprint.sh", "sha256": "92e4597da2f9ad3ea2f8108a79558f6553f32e2bfa687c94b32233c901f545aa"}, {"id": "pack-sprint.py", "sha256": "7b178ea5dfb94c5fa7e0699c931709fcebf5b4cff2dbc0f252f6d9ca52524630"}, {"id": "run-preflight.sh", "sha256": "c01a900e4583af6bb56793cede5be1aace951b465a096c5441f3fb3cbdb57642"}, {"id": "run4-build-sprint.sh", "sha256": "932c76f36340331b12072ce7910d6a959749b7b2bc0fb4470cbf1f35bba45360"}, {"id": "run4-pack-sprint.py", "sha256": "4757be69efdd09af092d640db216028802c9329b7ba843b421a12ba2153a0a95"}, {"id": "run4-run-preflight.sh", "sha256": "808a441756fab586d47ef530c4b826e2c5f24dac7d75a351a84ce341986f1a0b"}, {"id": "build-sheng-hid-input", "sha256": "a0a4a35de31f8245110e9504ef637017cb2bb2cffb2aaea66c27ca68a22bc382"}, {"id": "run5b-build-sprint.sh", "sha256": "7b294ebe42895281d66c994858dbb15b39d3aaa0b2e5f7adda9d670651e61d68"}, {"id": "run5b-pack-sprint.py", "sha256": "cc3731560fd9cd87ab1b1878fc797c3642bb6e9770ca707798f1de520a4dc166"}, {"id": "run5b-run-preflight.sh", "sha256": "b2690a043a240cd8c4f69263f9a01dc6070f08f85bae91b77dd9adab287447e5"}, {"id": "run7b-build-sprint.sh", "sha256": "3bcc9a4bdf44f4e0cd9e289dd63f21b6af63feeb8d38bff0f0688e13edcd77ec"}, {"id": "run7b-verify-wsl.py", "sha256": "13507a82302400b28b0b68c5ea02f663b14150cf32dceac169885302bc51d730"}, {"id": "run7b-link-wsl.py", "sha256": "e09004ceadc6b737b9316f2c681077ace145a7d8d81e07fd97aa5b135045a204"}, {"id": "run8-run-wsl.sh", "sha256": "b961b8e79df5c0b995d4a5b8d936e2a29e9219ee07d6ca4e4682af907e470771"}, {"id": "run8-pack-sprint.py", "sha256": "8ea9524b0ade2931b263e2d5a4635d9c6c94cb438bcacbd885dd61122d4f658d"}, {"id": "run8-build-kernel.py", "sha256": "c9bdbf2fc73ecf94ec251a949c82edd258e491aea79ab560caa14cb5e0cb3076"}, {"id": "run8-link-wsl.py", "sha256": "3389789c5e8db015fa903319fbf011ea95a9336f03197c416a3a4669213b36ac"}, {"id": "run8-verify-baseline.py", "sha256": "53fc1dddc44c9939eec4363abb7e1bd86e63ab2e3db3383c9d6ac3f1816926d5"}, {"id": "run9b-run-wsl.sh", "sha256": "db605269aa5e499bbfbc7e5048bb2032b53f2b656f59641f54ff5f4b18b6908d"}, {"id": "run9b-verify-wsl.py", "sha256": "7afb1b74518b83aee3bbc75cadb5d788eb397f35c7cc4d0b06be6bbf9e504ec4"}, {"id": "run9b-build-run9.py", "sha256": "abc3426106cd1e4a45cb1ae86653ab4e011b98db2df4165ba9349e3c02092374"}, {"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}, {"id": "run9b-verify-source-replay.sh", "sha256": "8d75b1b2e25cf4a1efe08b534fca07deb50a5857c537b77227ff28037a3ef854"}, {"id": "run10-run-wsl.sh", "sha256": "17aec32f965b683b337a597cb8fdd079863026b7a90681bef4bf42b851b29bf3"}, {"id": "run10-prepare-source.sh", "sha256": "1971bf5478e14168607b35873a48e0af67093d0ae64beb02ffbb3bf52a8d9034"}, {"id": "run10-build-run10.py", "sha256": "f792da94b42f49e357d5f9a0506f58cd3121fb4843699706d4d311f58f8cbfc5"}, {"id": "run10-compile-ButtonProbe", "sha256": "58e51459cb150a89f8f0bb1e6638bacefbd9c036daf5a325d849d16a22fd6a88"}, {"id": "run10-compile-ElishBacklight", "sha256": "e671fa5c950c61ab4b7d28e9390c513017f8bfc9a2e9949a9279661b080ea40a"}, {"id": "run10-compile-ElishBattery", "sha256": "0afb7a1f2d67dab5e052f24b8d35b4c79e353eba917ea66bac374ce0a80cb2da"}, {"id": "run10-compile-ElishPenCharger", "sha256": "5c084fd52b38f05e9e1fd6bd4368a096014188850e29150257c79d87cf7a3f13"}, {"id": "run10-compile-ElishPeripherals", "sha256": "20488f3fa5fefdd6d6564aeb56e4e4440ba8f0938fd6963e89306ffc85c324d0"}, {"id": "run10-compile-ElishPogo", "sha256": "15725aba9e55a9b3f71c07925bc7badbc84210c510af1f00d89c86b87d3092e8"}, {"id": "run10-compile-ElishPowerI2c", "sha256": "3c38164d2a96b43f505894fe5878221b6c329ff56a6dbcdd54fecb1b19ed4979"}, {"id": "run10-compile-ElishStylus", "sha256": "3749c6d68a22c763c6ee969ba69b6db08e809168a20206c841f941190fce2ea3"}, {"id": "run10-compile-ElishTouchBridge", "sha256": "0af5fd12c1246e8cc22e3f47ce342fe49980e2daf2f15d0d3c89420aa17305b6"}, {"id": "run10-compile-ElishUfs-late", "sha256": "2e1f098437c04eaf0674cc9cf1b2cb8117f60cea4df8cf02cb4ee5a8e10d8271"}, {"id": "run10-compile-ElishUfs", "sha256": "9eacd7e6156a8e1a68c16e23ca74b1e98d607b5db7702abdee7277732bcfc900"}, {"id": "run10-compile-HidInputProbe", "sha256": "d1f7674c9d028adb58c1c5b00a9272226d675a761e8704921b01ae1f166aaadf"}, {"id": "run10-compile-NativeHidInput-late", "sha256": "86806addc0f28de7993f94f513b77b4aad742efbac99f0911e215553d04a1c7f"}, {"id": "run10-compile-NativeHidInput", "sha256": "bfcd5430276867855f88b249b7bd7d5b48636461c43de44783bdc9dd7a5479ff"}, {"id": "run10-compile-NovatekNT36523", "sha256": "86843f0c26de486b2bc802a9b8465c810878e6e6ad558f3a0829fc8ba53dfd88"}, {"id": "run10-compile-QcomDwc3Host", "sha256": "938b8d888d82f7ba1777c4de184977b6a621d4ad76dbb895c82a584765fe37d9"}, {"id": "run10-compile-ShengPlatformPower-late", "sha256": "a471c768c554664487a0c60cbdacfbdfb70780bd6e57739faacf01de29aa4509"}, {"id": "run10-compile-ShengPlatformPower", "sha256": "aaa8b9dd949ad3ce123c9aefc525e13df2ccc5c507b99a7880a49ec3a84b1451"}, {"id": "run10-compile-T970Apr", "sha256": "07bac1161b8e15092556933a6920d52f136f91d12564a51c4e579937175c842e"}, {"id": "run10-compile-T970Audio", "sha256": "c5405eefb84a77fbdc82b52511ae0007178b50fa174105da46304054599f29ba"}, {"id": "run10-compile-T970AudioService-late", "sha256": "e81f8bcbab85815108d902aae2feb33cb63acd25268e039a99dd9ad4574fef9b"}, {"id": "run10-compile-T970AudioService", "sha256": "826b430480a8dceb163117c69f0c5344e7fc33e1a1dce6d3af099c598bbe0364"}, {"id": "run10-compile-TouchState", "sha256": "5832c519e92650d402053e5f35f7e96f0f9a281aaed94752e1d6b5ed49e25a21"}, {"id": "run10-pack-run10.py", "sha256": "3771172bba3bbfae6243928744b045695ba050de261d5001283b14e2f8c5a1a3"}, {"id": "run10b-run-wsl.sh", "sha256": "26f45c3031abe252cd8dcfba05b52cb0a5849ec15268edf716bfe587668b0e88"}, {"id": "run10b-build-run10b.py", "sha256": "10096d0e9e14c0deb22b17d1990a6205996f45e926d01d13fd40b5963eb449a8"}, {"id": "run10b-pack-run10.py", "sha256": "16ebd881e4acb1d4d35e9af2cad93b7a5b088e43f16953e881d26d31f7904519"}, {"id": "run10b-record-source-delta.sh", "sha256": "91a211e3a81b4464bbfe6250c7898248bb09ed57c9e53bc9ffa1496796879feb"}, {"id": "run16-run-wsl.sh", "sha256": "f97036cd775ca1f184129311b8a42b657a93daf8efc6020d804cb1091e188b1e"}, {"id": "run16-build-run16.py", "sha256": "ee13197b5f5b8e94184f4acbd4374e9a576db427fce5de5c5dabe8307f150ee7"}, {"id": "run16-pack-run16.py", "sha256": "dae05f3c53b8e512ff6747c67ce8fc8304ed25f87e515e6839c9963490152e35"}, {"id": "run17c-run-wsl.sh", "sha256": "630949bfafcdbab80457f2a7324b966d7f1ad6f0acd958cbfaed19f41e09f517"}, {"id": "run17c-build-run17c.py", "sha256": "690050f3fe24cd6048ecb0d2c0af83c4891a632bdaceedaf6b22ed5da5a8a9db"}, {"id": "run17c-pack-run17c.py", "sha256": "118dfaf41690bb0ed228f61f1ad4f9a630d45659fc0be6d5ae484b0e94a5d3bf"}, {"id": "run20-run-wsl.sh", "sha256": "8ad874988da83d68a6fb8e441429149f125af7e1b9a41fe103b4271aad14cfd0"}, {"id": "run20-build-run20.py", "sha256": "6104690e2a39a7602077c6e328f6b40758a8f6e85456e52e3963def9bf89f771"}, {"id": "run20-pack-run20.py", "sha256": "5133113c2e546af8b7f9bec8746cec37182dbe263c8cd80ec6cbbe066723c85a"}, {"id": "run25-build-run25.sh", "sha256": "79d38b2bca674c555716a69126542d5a759e4eb67344d244ae7b9df026f65f55"}, {"id": "run25-build-run25.py", "sha256": "772610594aa76603476ef8a0bdfd78bdc1c576e5a41d5103c997bd4b48980e74"}, {"id": "run25-pack-run25.py", "sha256": "081c431f6f0c8a64b2b7ae62692ef3def4bc773230875ed7d715e9033a1191cf"}, {"id": "run26-run26-wsl.sh", "sha256": "4ce9cd0cd41c9382a40d612ebb5da672ddb1190ca340d8f2cdd624d6d1daf9dc"}, {"id": "run26-pack-run26.py", "sha256": "6663fcbc69ce1fa0b345243559f6e57b7c9be1ed5725510f1647e3d035e003b3"}, {"id": "run26-verify-release-invariants.py", "sha256": "6ae73973beedf817b120a4ae50069b8d905a50a5129d24bf5094ec3b48bb5b10"}, {"id": "run26-build-kernel-run26.py", "sha256": "bba8c38cf2fb52ede21876074aa622d7e43a7c246dfb8121dfdfe55b69dd122f"}, {"id": "run27-pack-run44.py", "sha256": "197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563"}, {"id": "run27-pack-b2-daily-addon.py", "sha256": "4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c"}, {"id": "run27-run44-wsl.sh", "sha256": "2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9"}, {"id": "run27-verify-release-invariants.py", "sha256": "c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492"}, {"id": "run27-build-run44-kernel.py", "sha256": "fe6009bd8438b48fe9ef0f474b56e89bab4c0a98891a541e6fb2d930eba43760"}, {"id": "run27-prepare-run44.sh", "sha256": "e30ceb7b4c281022d679d3e4739cace3a906a5cacc80c3bc8df37911a41b046f"}], "source_pins": {"als_patch_sha256": "b73adf5cfe4dbb32c13b41977f7a557a204758e5b74b6750f021476a960a2024", "armdt_sha256": "3c9d695a941a0894864587645d15a09d2057cbe512605c236058809c1d912b3f", "bluetooth": "a47409377c4f150fa8a92e5c6199a1c9bb376e2b", "button_probe_sha256": "2437f12def22e8973a772d00ef5269315480657251f5e3f2073fbbd1835a2243", "core": "8542980d02b4d2cc5c32ee3542de1760b2562aac", "device": "c581af28b1be8bb5b2e68ddf3bfb6106c57c1058", "donor": "iPad7,1/21H461", "elish_backlight_o_sha256": "bae713e72047306e6ee1d65ca8ffb9ed99dc83a91687f5b64079f57f3b40efce", "elish_haptics_o_sha256": "ecebaeeeb4e3979c93be72a18225ef4a3fabe5f8925d9764f9936cf9fadeb3bf", "elish_pen_charger_o_sha256": "dd0902c9777fc66fcad6332a4db09ddd6d2ada59152fda63a9dc9731300873b9", "elish_peripherals_o_sha256": "1a64c956bd020998b95b126142d636bc11293a98e9dc19a1117c57063be68495", "haptics_stylus_bringup_patch_sha256": "cd15c4c60ddc4a579f51b7d499e65a56e67a7826273f64ad87fdb776856abf0b", "kern_exec_sha256": "83db50cd48aaefbe5c24d3822ff8310795d9fc694899e148db439f30ae9f3ca3", "lib_elish_powerux_a_sha256": "81d800664d022e98a0bd6bf15fd3c458309fcbc44e030576677fc3c9d451cc70", "lib_native_legacy_display_a_sha256": "f666884aeeea775231ab952953106a8bd6811efc13f0c6120e89771a23e25e8a", "mic_wcd938x_fix_v2_patch_sha256": "ef8c0c5476f3bf56b7d95ef15fc741092f0ffd1016afdcefce26c4321694e491", "native_hid_input_late_o_sha256": "2a3fee2a8ec6a6729bcb1731dcad89c594af4faface4245947cd508d7c61ecb3", "pogo_xhci_bringup_patch_sha256": "f3d05ef7d1ed94add70b44b1ae87c97fbc1b6e62ed2dd93c2af88de4901bd6b4", "qcom_dwc3_host_o_sha256": "4ee2e9363c6910bcefa56508a74c039568eba86822d94155fd174ddfc86ab3c3", "run10_clang_sha256": "24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887", "run10_image_sha256": "b8d1762825d3674a641c3074fb4445a3477a6d9a6c7b124d073a001bab0dd59a", "run10_kernel_sha256": "2e4914c8039314f8c7a926048169cb3084d6ecad9e1754ce05fe28ced17b7489", "run10b_audio_source_sha256": "3139c13967e2158e62a746341f5e89ce136da63ee7818aaebdefb94b85732ef0", "run10b_touch_source_sha256": "8634a02a32a3a92d8b2febcc1b0c0df428cb76ee1c460409ee0b66f47f55df40", "run13_kernel_sha256": "7d3f96c1f0f202cb4b016870e09f37e40f2cab575ff10ccdc298f08000f3f5f2", "run16_kernel_sha256": "075898417b94781c2a88fe7bde94898c14766fad4719ec05f5bae44e923e2635", "run17c_kernel_sha256": "dc1555c8e1093d08d10fe2301633005ae18b584d066e4b95ee4850bfc678ac64", "run20_kernel_sha256": "7e56f119fcffa2d6ce6ffecf1b25d84be520ec0e1d35eac4ae516a372ec5cb32", "run25a_image_sha256": "eb2d4fe042129a2003c50b95be9e20b6974f2a00a30fc2f72e2d6d227469033b", "run25a_kernel_sha256": "4d7ecadd9f5788172a79887feac6c431ffdb4090c8f3537da47e153f38c8e2bc", "run25a_recipe_sha256": "5f21a899cfdc0dbcc76b1bc1cdb6c064b21107cf275f1892e284a1bcd0ed0e18", "run26_elish_ufs_sha256": "aac61e744b6f8775bc1b4c9902d14165de3d5a3b08e40bee0c408b662391edba", "run26_if_sha256": "77482f4f2e2ecb4f41eaac8806a2f14f2f782ae19bbf214939dc795ff81ebb75", "run26_image_sha256": "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f", "run26_kern_exec_sha256": "446a816467aea82660c500034e141c5bda27867d2ffb04dbb8483ffa242855dc", "run26_kernel_sha256": "3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09", "run26_link_receipt_sha256": "5c91648ad40988fbe9808e04a35903d6afa278f2a431b2906d63bc56abd0477c", "run26_pe_kprintf_sha256": "2b04a56ad348711e6ed4eafc72f78dbaca785772bd19f23ec0a3183cb06a1992", "run26_prelink_program_sha256": "b713fd76c35b392e43818631fca449cb9b5547fdb10cda43f7e1f2fedf382be5", "run26_recipe_sha256": "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768", "run26_reconstructed_link_inputs_sha256": "8fb662454e8453bb17e874667d52c551a3e0378488372702540eacb329498747", "run26_reused_round2_receipt_sha256": "e7b37c5ae4dac3b40fb49d2c448a35e3b4a07b1cc707e1f185ce7b29480255f1", "run43_ButtonProbe_cpp_sha256": "b4b1233d415465c8c26316543eab09fa4cb68041cd8e20e712fde2ee5671f3e4", "run43_ButtonProbe_o_sha256": "c1db3dfaa397f27d1c74cf6569542ddc30f6452be97cee29075216ae3dfc4bfa", "run43_ElishBacklight_cpp_sha256": "68a11e04327937795fb14f296c624648cc303d09219c9af434998eab775b69ce", "run43_ElishBacklight_o_sha256": "a9d68040cf80180fc0496b9472ee5bc447fc03b9ca93f3485d2de37079792426", "run43_ElishPowerI2c_cpp_sha256": "152900a0e129939cbf79eb5d9ddc8470bed489b3a0a28383f590bb571c9b058c", "run43_ElishPowerI2c_o_sha256": "97bda199cd036e4ed442253a640dee779d404fa488db86a3a0a924070ff29f1b", "run43_ElishUfs_cpp_sha256": "26464ca5510873f72f4ac62a99455ab9701842cb5bc7b9761a1239ca7ac49781", "run43_ElishUfs_late_o_sha256": "8fe5571565eddbbe02f9c6a27600ccf8117abbd62cb8898c2aaa154ca1f96f1d", "run43_GpuProbe_cpp_sha256": "167b404f09063ed4076c811c339d3cc08b9f1f940ea18fd39290f8750e5e95db", "run43_GpuProbe_o_sha256": "40ec6d9eeb8c7815fe2a4d01ea72af6c699807f29c442f52b205894baad73323", "run43_IOUserClient_cpo_sha256": "37035e95115f92035a9d853185acb63ac8d3acdd313f09565adbd7a96ec236f8", "run43_IOUserClient_cpp_sha256": "4970ab46e25572785ea23ca4ae5128edaf3adda66d7a0a5a6f8feb0caf9c378a", "run43_NativeLegacyDisplay_cpp_sha256": "d6549ac4bd940c66822c6d02eb94c097e09387f96173947775e88a22571da5c3", "run43_NativeLegacyDisplay_late_o_sha256": "04023079157f1c7614eeb8f072085bf8ea20af06d41f3d5e3d7e7d139ba5ad37", "run43_QcomDwc3_cpp_sha256": "9b1a73ed787ddf1b57642d9c4317aa2d897bcfcc79cc913f88225ca348d72c23", "run43_QcomDwc3_h_sha256": "8b88b5d6cdeb41a6ab6789d3766d7f7e338eb1a7217cf6543034f2b17ea918a8", "run43_QcomDwc3_o_sha256": "9bd24b4945ca108f01c407b550672fd3797ab560b74b3a7b50ba978d3e6e4530", "run43_T970WifiNet_cpp_sha256": "1efc70569b363047d25474e626d32d2509d2ff3b0cb2ea769f9274023414ad67", "run43_T970WifiNet_late_o_sha256": "609ae3feef462bd47b86b408cdb0d0ba94f51b08b8d78104fae172aba98b3f87", "run43_build_receipt_sha256": "93b37aa9cf5702cdd6f41f4683767e0e0cd0fa8170148044acc4682df6efc76d", "run43_elish_debug_device_inc_sha256": "a307a339f871c467a27b180dab0ba83590b0a4ac6401ab0f9e09d23f644491ab", "run43_iokit_rpc_c_sha256": "f40429ba5d65319f6722638739852c09ee21484355d2f59d4a31875cfeb275bf", "run43_iokit_rpc_o_sha256": "af8a96f77b374b766c40204c3a188046ce86487cd3e472a30cde7cba35079212", "run43_ipc_kobject_c_sha256": "24893175c9abd536fcaaf49783b4c9daa05c929b239f9dbea02784bc15341fc5", "run43_ipc_kobject_o_sha256": "d848fc7bc3d900ee978bce91d35802365cf69d5548eb338bc25951b7589011d6", "run43_kern_exec_c_sha256": "f4175824908e28207f5e8c8d67d915ae9a8b89befdcb5c0df1cfb74b2372fad2", "run43_kern_exec_o_sha256": "fbe9e378aaef25409050d631c6e7ea836d21352afdf5c322702b0295fff93105", "run43_kernel_macho_sha256": "8f31aeb927302245dba82e19842da9b8f33709df6a96d8e339e0795e182cabfd", "run43_libAdreno740_a_sha256": "371747860312264b05c502f79a0b69e5e90db65344effca3917603142d63db93", "run43_libElishAudio_a_sha256": "4c5d2bff29b8c18f1d3493a6d3c921b11e52fb609c46c3710596061c3a6ac193", "run43_libElishBluetooth_a_sha256": "f29fab779152523db8f769088a36f4e68a7219b21f29749db02d5d3d1b740d3e", "run43_libElishPowerUx_a_sha256": "df5e4e51caca2da8786943a81dbc902bf8574b6bb1799069b094e1ece21f5360", "run43_libNativeLegacyDisplay_late_a_sha256": "b3f2ae07f0909cbc6553d6da8c89a17786fd7d095981e1e3a2dff0707945b6f4", "run43_libNovatekNT36523_a_sha256": "5449562a177e38c13095aec9757f0631f8c8ebea78d0fe89f24e446b6edb77aa", "run43_libShengPlatformPower_a_sha256": "0af007c5fa9d973fafdd0d3547dc89c070cab3797919ad55e72e7f8eb7dbb51c", "run43_libShengUfs_a_sha256": "e112e58cdd04e43a7e6f27b0745c737086f4d2def2cbc970232a803961ea7135", "run43_libT970Wifi_a_sha256": "279b21fccf1bc2743d34ec3fcf8f6ec382159e42d51f526332a661ef8fbc7934", "run43_libUsbCdcAcm_a_sha256": "0cb68b5cd5e97195c8c708b07758180f9dea93a664b98ff3896e24724915544d", "run43_pmap_c_sha256": "2710dee44e770a104aad2e5c26134ee64de98d18862fb2cecec55000aba31fb2", "run43_pmap_o_sha256": "a21d099d70759b1b26fffaecedf1dacfcd422852827e95593ac54bad37817c3c", "run43_reviewed_fingerprints_sha256": "4b9451cec2453ea2bbe80c50cfc5fba8c2c007319c23c1c80a4ba0d9a29ad6dd", "run7b_image_sha256": "06acc51ba959c1051e670b973dcf8c4dca6b59f55c88618af38c0d5f0dba5667", "run7b_kernel_sha256": "80fb13270600af373af811f1a0213e59bf0e5fcb8c139b21eca28e9012fad6b4", "run8_image_sha256": "fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5", "run8_kernel_sha256": "8836ea77b4011301f4834ca2e6bd86258aa71478f162cfea9a05a00c97574f57", "run9b_clang_sha256": "24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887", "run9b_image_sha256": "49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db", "run9b_kernel_sha256": "3519e7e50c89f58691e2c4f7ba3c3b03d5818308fe9bb60a468ce6e1231f2339", "sheng_platform_power_late_o_sha256": "ea434bdb3aa0a64edef1b9ed3651013945db629ed73282ad8b8aaecf52e30c3c", "sm8250": "a67a9bf33e44b29c275d13225633ec3475c38461", "t970_audio_o_sha256": "abed88e67e2f9665b5344c4931f992bf18dbdb1fb1855ff4b7afb457df3775a7", "t970_sensors_o_sha256": "9ca441bc1b5c94d07d6b76b1ed42a1038e4a709a11ea51349478674554eeb452", "wifi": "28de7b91d7a880682b777e0e3564245a99dbc3f5", "xnu": "d8b80295118ef25ac3a784134bcf95cd8e88109f"}}
- **PASS** `build.NativeAdrenoMetal` {"artifact_sha256": "c0f73e962d72e4623500e62b8958cb8bcf19636bde7a7747b523b58decda0c37", "patches": [{"id": "metal-features", "sha256": "2570e8f14fee1528d210a9947d43ec69e4e82046497dc1c19d55f80dd889e44e"}, {"id": "metal-cache", "sha256": "c19eedd8ef0fbaa9be9db022aec0dca68e8abaa58454953845f9bc18d7b963b0"}, {"id": "metal-bo-publish", "sha256": "8a29e6e6684a0aa92741ae2f0084a8c0532b19a0f41222863aded524eecb9fba"}, {"id": "translator-ios-vm", "sha256": "bf4bab8436d79ae58e5bc4c6c2bcc08d50d225ac60f61bc7d32aa05eaa48556e"}, {"id": "0001-graphics-widgets", "sha256": "14de34811bfbc8c3d58b1c325c3561bc6a88eb1b94bd86ef3875ade66b38acc9"}, {"id": "safari-render-fix", "sha256": "f8ad204f62a67e8c408b5ef4a51bd70d1c4edcc8a8acc1f2160313d8e755b0da"}, {"id": "widget-renderer-fix", "sha256": "5bb19b89413d8a1eedc4774a110237aa2ea22b5b61e5d2ed32f956524866c9c7"}, {"id": "widget-cache-retry", "sha256": "33e70acb8a5e288586a7f16bf22fe962fed34cf3cb36fe91b18141a56f85b3aa"}, {"id": "run26-metal-plugin-cache-turnip-diagnostics.patch", "sha256": "226ce4bd2c90e565af094413c4fb664bb42900b487565a57a257206697c41bc9"}, {"id": "run26-metal-frontend-rendering.patch", "sha256": "3060f66ac81944897264cacb1ee52946b4183898e7b693721570a20b1541ea4f"}, {"id": "run27-safari-submission.patch", "sha256": "c1b6ad6db7f98b57b156734bc956e4eb5428f7ecacf57d1d4099b04b0f7edd1f"}, {"id": "run27-safari-webkit-completion.patch", "sha256": "88342ad7559fbcdc5337ca3e10713be8263bc53fe0ee7a0c7eec41186de15ad0"}, {"id": "run27-safari-surface-flush-fix.patch", "sha256": "8fde0edc475eabe034f7ba779b3301271c6dbc181f97562dc5dc92cc4382e179"}, {"id": "run27-safari-tile-sync.patch", "sha256": "8b271dd2e3946c7f0bb23934b9b586103c2650a62263e5a9fac6becb0f4357b3"}, {"id": "run27-safari-bridge-wait-submitted.patch", "sha256": "a93a8b7d59e0edb4f833a9f3b418f320054c5e5135221d4bda84ef9d671184cd"}, {"id": "run27-safari-host-page-shadow.patch", "sha256": "0d02a7a911fd494c9b6487222dc6cc1bbf2164fd48a313bcd807e83031ababaa"}, {"id": "run27-safari-bridge-host-policy.patch", "sha256": "351917e74eb14ad45ab4e0cf53374c2af50c157cc4ca10ee6b81ecc4d8ff3bd4"}, {"id": "run27-safari-render-server-checked.patch", "sha256": "93305f3f7ad70221c8d63895457c71292889c296933b5c540446e23b3696fbb9"}, {"id": "run27-safari-single-sync.patch", "sha256": "c3dd9badcce148312d5c2c0a62d0e8bbf2e6175bd21f28e031aaccb26594abbb"}, {"id": "run27-metal-rotated-framebuffer-row-pitch.patch", "sha256": "633992f67910e84e1f8c14e447b718a5e451d82c33cfb5b28e191100072a4a27"}, {"id": "run27-metal-rotated-tiled-fastpath.patch", "sha256": "1b4d98880ac728c60a71c70eb20a11a1a1f4a71d9da8fa3305085883859d458c"}, {"id": "run27-metal-sandbox-shader-cache.patch", "sha256": "5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9"}], "scripts": [{"id": "build-metal-plugin", "sha256": "793d5df49c8cbfd01ecf50d9864d944662c1a1df5042baf397d46c29c4f3c653"}, {"id": "build-metal-bridge", "sha256": "e57ad69b6cab168bb2b837ee2fb0df7173548efabaa0833af9ec85f7c7b218c1"}, {"id": "run8-run-wsl.sh", "sha256": "b961b8e79df5c0b995d4a5b8d936e2a29e9219ee07d6ca4e4682af907e470771"}, {"id": "run8-pack-sprint.py", "sha256": "8ea9524b0ade2931b263e2d5a4635d9c6c94cb438bcacbd885dd61122d4f658d"}, {"id": "run8-build-metal.sh", "sha256": "252b7c1f48122920bc192b81e76f11b9e6a927dc4cbd7de667ba945241557a7d"}, {"id": "run8-build-metal-metadata.py", "sha256": "8bd414dd48acf6bc902c47a6c5d4cc0158ca031009492a73dc635666dbb38a43"}, {"id": "run8-sign-metal.sh", "sha256": "397e564537c525a423b7aec255ceabb0661d5ce9cda1e60ae0ba2082c9488f69"}, {"id": "run26-run26-wsl.sh", "sha256": "4ce9cd0cd41c9382a40d612ebb5da672ddb1190ca340d8f2cdd624d6d1daf9dc"}, {"id": "run26-pack-run26.py", "sha256": "6663fcbc69ce1fa0b345243559f6e57b7c9be1ed5725510f1647e3d035e003b3"}, {"id": "run26-verify-release-invariants.py", "sha256": "6ae73973beedf817b120a4ae50069b8d905a50a5129d24bf5094ec3b48bb5b10"}, {"id": "run26-build-metal-run26.sh", "sha256": "25b5e471b6fa5f1166d14aae04b15f5c52ca3e4fc22ffd368fdcd0a31792a271"}, {"id": "run26-build-metal-metadata.py", "sha256": "8bd414dd48acf6bc902c47a6c5d4cc0158ca031009492a73dc635666dbb38a43"}, {"id": "run26-sign-metal-run26.sh", "sha256": "9757932204508fd771ea819987602302f7098ef4014ec05209c6d5b9ae5110b8"}, {"id": "run27-pack-run44.py", "sha256": "197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563"}, {"id": "run27-pack-b2-daily-addon.py", "sha256": "4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c"}, {"id": "run27-run44-wsl.sh", "sha256": "2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9"}, {"id": "run27-verify-release-invariants.py", "sha256": "c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492"}, {"id": "run27-build-run44-graphics.sh", "sha256": "9ff2e5d8685a1a3742ae718f48a4c5b6a044382c67ee5fa0e618e266db26e596"}, {"id": "run27-graphics-metadata.py", "sha256": "4b7f28c2aa6ccf0663fe7b0caaec3b47d1b130e29e2e68f3ccfe698103747ebe"}, {"id": "run27-sign-run44.sh", "sha256": "2d2769b23b2af7bb830aa8b088a905eac96b9270bb95bb3ca45c3f9daccadb25"}], "source_pins": {"adreno_metal": "c9ebd2fb17253996f0a8d835c9ab7c2f740778e1", "clang_sha256": "24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887", "combined_metal_source_id": "b90f326a894bf0ff938ff6519632acb8aea24912761445d3e97eb77aa2a52468", "deployment": "arm64-apple-ios17.0", "gop_wire_sha256": "c2dc30e003045211fb6107ad783f750ce41ca1906738a1c899e7dc7b980829d0", "run25a_image_sha256": "eb2d4fe042129a2003c50b95be9e20b6974f2a00a30fc2f72e2d6d227469033b", "run26_combined_metal_source_id": "f447d69dc9a3626f8f65a77a4831efa26000c4b592421647094558d519692766", "run26_image_sha256": "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f", "run26_metal_cdhash": "430b46ea233b9d93928c048a046b25867760784c", "run26_metal_inputs_sha256": "d0bbfdb98312a0cb711977c05b7c07228593689c069870c4ba2c64266664f940", "run26_recipe_sha256": "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768", "run26_rust_bridge_sha256": "4b3cc35173963f67b3103c098cd3a22c32af0932243909cb44ce4e69f39bf5f8", "run40_cdhash": "fbc86af0192f79fc99b39a7aea9dcba09b7da9c1", "run43_cdhash": "545b329ed32024eff29a8e6324d063c6958ec194", "run43_gpu_build_json_sha256": "0919b8d8b6dd4a27852ab29f03a239923cbbee99fb1da54e763ad1f3859a0baa", "run43_metal_patch_sha256": "633992f67910e84e1f8c14e447b718a5e451d82c33cfb5b28e191100072a4a27", "run43_native_adreno_metal_sha256": "c0f73e962d72e4623500e62b8958cb8bcf19636bde7a7747b523b58decda0c37", "run44_cache_patch_sha256": "5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9", "run44_tiled_patch_sha256": "1b4d98880ac728c60a71c70eb20a11a1a1f4a71d9da8fa3305085883859d458c", "run7b_image_sha256": "06acc51ba959c1051e670b973dcf8c4dca6b59f55c88618af38c0d5f0dba5667", "run7b_metal_source_id": "165cafe391ef582b67d29227da5c64b411f63cec010fbff0aedb13c5617cf870", "run8_combined_metal_source_id": "9c65b9e09682e8c05855cec729bdb24ff62af6f1372ce618361ffdd58450949d", "rust_bridge_sha256": "ee8d4e3a73ff5cb231b182debeb80540a618b111f4aeb0cd5fd095703f861b91", "sdk": "iPhoneOS17.5", "translator": "46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71"}}
- **PASS** `build.libvulkan_freedreno` {"artifact_sha256": "b04197819c1fbc9d6b51c64005cc5e927ccf2860749275304e24a67d61c71e1f", "patches": [{"id": "turnip-darwin-kmd", "sha256": "300a6be0b076c10e15c701a7d5c5f89f89fbe0bab44837329ed35474bf173861"}, {"id": "turnip-retire-safe", "sha256": "507faf65be7f7538834408e0912849c3ba80439acacd82035e8e3d5807eac3bc"}], "scripts": [{"id": "build-turnip", "sha256": "97ae7fcf7ff3475bb5bee481c1bc3cd3d564927821a21a6472c459a46cf5e294"}], "source_pins": {"darwin_donor": "4c41c849a6f1d035ceaf2e9b201ce97547de355ece61e5cd6d1ab176ef9732eb", "ios_bo_publish_sha256": "b04197819c1fbc9d6b51c64005cc5e927ccf2860749275304e24a67d61c71e1f", "mesa": "85fda3b36405bcaea8bffc64aa4f2651dc90770d"}}
- **PASS** `build.unixnu-wpa_supplicant` {"artifact_sha256": "60f1db823988e571fb054d89f8f2ad78341228b0ad57f9c7892d4c3206c41b04", "patches": [{"id": "supplicant-tkip", "sha256": "9f0b69dd9743d8d5fd8edda7c70eb362ec5ad032481a648ea9d838dc7a8ed86b"}], "scripts": [{"id": "prepare-supplicant", "sha256": "5f1866c09d5c747983dc55e6b3af9f4fa03ca4326c4acf7a188f1f737d3d7d70"}], "source_pins": {"adapter": "28de7b91d7a880682b777e0e3564245a99dbc3f5", "sdk": "iPhoneOS17.5", "source_lock_sha256": "f23882695f1c136c27b3f9cb36673bebad9ae1fc2af3fa787a98bd4add76c3c9", "wpa_supplicant_2_12_sha256": "08e23937e16d0155e55cab2b51f51fbe10d80a1aa91c4e15442645059b737ef6"}}
- **PASS** `build.T970Audio` {"artifact_sha256": "c34eb53ec20e3155aa4833673bc5de76750af2d78f1e0d14e7a95be38832f2e3", "patches": [{"id": "rc7b-touch-audio-sleep-loc", "sha256": "c0a5d95ab139db5dbc2f7313910af594c8f62747ce1f5cfea30a497b5f0c0b1c"}, {"id": "mic-capture-v4", "sha256": "88cff2c6f4f094821c8c83d6a8c1e3269914a41abcaacb1b3d13c2a15fcba180"}, {"id": "run10b-stage2-fixes", "sha256": "1ba04136b43e0dc55021392100ef1ab3758d084a5751822afeef527a51902c61"}], "scripts": [{"id": "build-hal", "sha256": "485bfebb3852cdf437f28a45ca62870ddaf34f008986e751b68b43fbf312905c"}, {"id": "audio-pack", "sha256": "0e357ebf7acca9385cf2a0789a2cbfe9835c9f77a9e42b2ba73eca2e13019d3d"}, {"id": "run7b-verify-wsl.py", "sha256": "13507a82302400b28b0b68c5ea02f663b14150cf32dceac169885302bc51d730"}, {"id": "run7b-pack-sprint.py", "sha256": "04f9a3e545304b5e32cb7e5d56e928da969e6ede50543499f765494d8ac8dac7"}, {"id": "run10-build-run10.py", "sha256": "f792da94b42f49e357d5f9a0506f58cd3121fb4843699706d4d311f58f8cbfc5"}, {"id": "run10-compile-T970AudioPlugIn", "sha256": "7ebf43c505d1bcb74e29c8fa2bd20789501b46d76703ce0cc5cad623f5d68fea"}, {"id": "run10-compile-HAL-link", "sha256": "6553f96bea4b54ea99ac803c193ade20c2c88b9e758194c83e6b7d3125db64a8"}, {"id": "run10-compile-HAL-sign", "sha256": "35fc8ce0de522709b3e21104b494102caec458d517a61d2f70be1b439e4a41bd"}, {"id": "run10-verify-hal-native.sh", "sha256": "cacd19b0843ca680a70c7864c376e419f538c87c882961ce837f702027861272"}, {"id": "run10-pack-run10.py", "sha256": "3771172bba3bbfae6243928744b045695ba050de261d5001283b14e2f8c5a1a3"}, {"id": "run10b-build-run10b.py", "sha256": "10096d0e9e14c0deb22b17d1990a6205996f45e926d01d13fd40b5963eb449a8"}, {"id": "run10b-pack-run10.py", "sha256": "16ebd881e4acb1d4d35e9af2cad93b7a5b088e43f16953e881d26d31f7904519"}], "source_pins": {"audio_abi_sha256": "abd8ab4223ae57c045b57af42ad6f8cd946b0afa017cbd86685df2ccc80ba8dc", "baseline_hal_sha256": "3847bb4e993371ca83e60ca44e1dbf0bee3621b52119ca3d3dd35c99e966fd49", "baseline_image_sha256": "49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db", "hal_source_sha256": "8e52d9adce0a0686c986dc087c24f14bb2546339dfb39f4acabca1d70c6703ea", "run10_clang_sha256": "24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887", "run10_image_sha256": "b8d1762825d3674a641c3074fb4445a3477a6d9a6c7b124d073a001bab0dd59a", "sdk": "iPhoneOS17.5", "signer_sha256": "dab9a7465f96aba3c81e793775510f745b91a46b6418e89f7317b5d8fc7bcea2", "target": "arm64-apple-ios17.0", "unsigned_hal_sha256": "6b082b6e309c1a0dfddbda0b2f8a96e91a1ec6698bdd7bafd5efb72c1584a48e"}}
- **PASS** `build.BTAudioHALPlugin` {"artifact_sha256": "1087ab17acc980cc6aa3b071c7357c4712010a53caf32b896597fd6811f8091c", "patches": [], "scripts": [{"id": "pack-daily-addon", "sha256": "686cd56dd7e005aa10941c920ae57b81eece0c10ce38960b351e9fbd45caf067"}], "source_pins": {"dmg_sha256": "3f99b859c9728379110b66657c7b15285bcb1925ad8b5726542e2cdcf8b1028d", "donor": "iPad7,1/21H461/044-76040-038.dmg"}}
- **PASS** `build.xpc/launchd.plist` {"artifact_sha256": "3b4b40049fa24bec2f397d42a90dc713652858dee36450790f0f9eb283a82666", "patches": [{"id": "rtc-wallclock-fix", "sha256": "eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210"}, {"id": "wifi-ajprefs-trigger", "sha256": "4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152"}], "scripts": [{"id": "pack-daily-addon", "sha256": "686cd56dd7e005aa10941c920ae57b81eece0c10ce38960b351e9fbd45caf067"}, {"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}], "source_pins": {"donor": "iPad7,1/21H461", "format": "VersionNumber 7", "run8_image_sha256": "fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5"}}
- **PASS** `build.com.apple.jetsamproperties.J120.plist` {"artifact_sha256": "b8e7e3e9876885318a0757e857506961ac41d285abed01cdffef7139d322c933", "patches": [], "scripts": [{"id": "pack-daily-addon", "sha256": "686cd56dd7e005aa10941c920ae57b81eece0c10ce38960b351e9fbd45caf067"}, {"id": "run5b-pack-sprint.py", "sha256": "cc3731560fd9cd87ab1b1878fc797c3642bb6e9770ca707798f1de520a4dc166"}, {"id": "run27-pack-run44.py", "sha256": "197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563"}, {"id": "run27-pack-b2-daily-addon.py", "sha256": "4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c"}, {"id": "run27-run44-wsl.sh", "sha256": "2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9"}, {"id": "run27-verify-release-invariants.py", "sha256": "c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492"}], "source_pins": {"baseline_image_sha256": "41a64efedd4eabe1cb2bfde7d8b24985db2653d51b8406b4eab682a3567b4a2c", "baseline_plist_sha256": "7d8b3676eff8209d5d34b0a04fc7b38b2b5941da9bb42e8ac2f1293dcdf84d83", "donor": "iPad7,1/21H461/J120", "plist_sha256": "2742636433d333c4440421b50892a4ad8ce628557541f55355e006bb9c545430", "run26_image_sha256": "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f", "run26_recipe_sha256": "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768", "run44_jetsam_plist_sha256": "b8e7e3e9876885318a0757e857506961ac41d285abed01cdffef7139d322c933"}}
- **PASS** `build.DarwinBoot` {"artifact_sha256": "c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58", "patches": [{"id": "darwinboot-watchdog", "sha256": "e40612ac83311493b9a953f2e33dd7261db824f133909024e54941381cfd2ecd"}], "scripts": [{"id": "build-loader", "sha256": "e10bf7acc30d6a2b2fc8ab3967e1d1e1fcaaa3d4429091005d2cfd800b55b35e"}], "source_pins": {"dtb_sha256": "b29eaea75088b73e5bc5a37efaef729f2f00f5e12a07ca3d2079676f0156eb9d", "fd_sha256": "2eeb1527b86ee5825e48389d6aaf40517426a351a03e3225856466f40c3de338", "uefi": "1f6a1520f84c699a6f748e7b0b0ee72b79c7997b"}}
- **PASS** `build.adrenoprobed` {"artifact_sha256": "27ed5bf3d488e3728ffab9c21989cc72673252eada1bc794898a786444fc5dfd", "patches": [{"id": "run27-adrenoprobed-hotdebug.patch", "sha256": "89d85199eb8fd912c295ee49739832ecfea0c5754f251c34a5670d833ffe7019"}, {"id": "run27-native-elish-debug-binmode-persist.patch", "sha256": "6949fcb4fdc301917fb9669049b58942ca6dd4efb73cddc53296227920988b85"}, {"id": "run27-native-elish-debug-force-migration.patch", "sha256": "25c9c8dbf28c2e27b6c8a0daff00e06a7e26d42e930b94c4ec35c6c734698ef1"}, {"id": "run27-native-elish-debug-clear-migration.patch", "sha256": "1503736396637e863bb018b8dcf312220ba67d4ea149b0d7ea0ba1eb384cbf11"}], "scripts": [{"id": "build-metal-plugin", "sha256": "793d5df49c8cbfd01ecf50d9864d944662c1a1df5042baf397d46c29c4f3c653"}, {"id": "run27-pack-run44.py", "sha256": "197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563"}, {"id": "run27-pack-b2-daily-addon.py", "sha256": "4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c"}, {"id": "run27-run44-wsl.sh", "sha256": "2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9"}, {"id": "run27-verify-release-invariants.py", "sha256": "c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492"}, {"id": "run27-build-daemon.sh", "sha256": "2ab2d5e31fdbb4822b632db5ba8be8bdbee680ff60923df1155b0dc4dee86463"}, {"id": "run27-sign-daemon.sh", "sha256": "f00b23d400e87a48e22f9e94f78ca9a781212efe2179dc8ce7eef1255ed85ec2"}], "source_pins": {"adreno_metal": "c9ebd2fb17253996f0a8d835c9ab7c2f740778e1", "deployment": "arm64-apple-ios17.0", "gop_wire_sha256": "c2dc30e003045211fb6107ad783f750ce41ca1906738a1c899e7dc7b980829d0", "run26_cdhash": "11009900fee2780b253d1cfb520a4199d28bc61c", "run26_image_sha256": "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f", "run26_recipe_sha256": "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768", "run40_cdhash": "f60d7fc24f5fab553142bee2bee4960b0b98ea06", "run41_cdhash": "f6dfdb9626fbc0d1e6e9441c73e1e8d93df2db59", "run42_cdhash": "310966096c2df8beeb4e1008efec5dbf94d1672e", "sdk": "iPhoneOS17.5", "translator": "46e7cc96a284150bdf19b4a6a7890b0a8bc0ef71"}}
- **PASS** `build.slpi-firmware` {"artifact_sha256": "628818315968d2c96867b9366eddf7453610b5a6ec8b77d6f4f91fc9dec34b5b", "patches": [], "scripts": [{"id": "pack-sprint.py", "sha256": "7b178ea5dfb94c5fa7e0699c931709fcebf5b4cff2dbc0f252f6d9ca52524630"}], "source_pins": {"image_sha256": "db2e893473b9c8cb9ba334cec4e71b0f58d6e71af601bbefc483d6d4039d0b1c", "manifest_sha256": "476a1304e6a88803c290f9b243810f365fab93892ff77936ea193552510d6727"}}
- **PASS** `build.wifi-prefs-summary` {"artifact_sha256": "f4cf717fb1cd75ddd64194a134613100d083161630bef5117e2872919eb8096e", "patches": [{"id": "wifi-native-diagnostics", "sha256": "f4b1e5b2b4d6814789584e98daf2768ec45a54653f30ba9ceed40d3aefe9acab"}, {"id": "wifi-ajprefs-trigger", "sha256": "4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152"}], "scripts": [{"id": "wifi-prefs-summary.c", "sha256": "95190012d0d093ead8d62cc2302325b83751f16b7078d87acd70b6e3ec63ad44"}, {"id": "run4-build-native.sh", "sha256": "0a8bcbf21c1849cd9638cfdb5a49e63dd25332a474a695c566e7320e351636a9"}, {"id": "run4-pack-sprint.py", "sha256": "4757be69efdd09af092d640db216028802c9329b7ba843b421a12ba2153a0a95"}, {"id": "run9b-build-run9.py", "sha256": "abc3426106cd1e4a45cb1ae86653ab4e011b98db2df4165ba9349e3c02092374"}, {"id": "run9b-sign-daemons.sh", "sha256": "0b9329b03697d46487f879d07d2872a3868ca1c33bfb3b1ca351d3d674dd2c96"}, {"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}], "source_pins": {"run9b_clang_sha256": "24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887", "sdk": "iPhoneOS17.5", "source_sha256": "95190012d0d093ead8d62cc2302325b83751f16b7078d87acd70b6e3ec63ad44", "target": "arm64-apple-ios17.0"}}
- **PASS** `build.wifi-debug-template` {"artifact_sha256": "3d8df36884e8a7b4184489de0a6237afcee1ce5c9a3d5bfbb4ef136e1c414acb", "patches": [{"id": "wifi-native-diagnostics", "sha256": "f4b1e5b2b4d6814789584e98daf2768ec45a54653f30ba9ceed40d3aefe9acab"}], "scripts": [{"id": "run4-pack-sprint.py", "sha256": "4757be69efdd09af092d640db216028802c9329b7ba843b421a12ba2153a0a95"}], "source_pins": {"template_sha256": "3d8df36884e8a7b4184489de0a6237afcee1ce5c9a3d5bfbb4ef136e1c414acb"}}
- **PASS** `build.elish-rtc-sync` {"artifact_sha256": "1c9e059b7a9a210e2ed379e630f6034d293ddd54152b1c14c24a2eef90f598d3", "patches": [{"id": "rtc-wallclock-fix", "sha256": "eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210"}, {"id": "run9b-rtc-calibration.patch", "sha256": "35f800b1c1f3544f2b237879ee2d852e676aafab7bcdd1eed93f7f46a78f9586"}], "scripts": [{"id": "run9b-verify-wsl.py", "sha256": "7afb1b74518b83aee3bbc75cadb5d788eb397f35c7cc4d0b06be6bbf9e504ec4"}, {"id": "run9b-sign-daemons.sh", "sha256": "0b9329b03697d46487f879d07d2872a3868ca1c33bfb3b1ca351d3d674dd2c96"}, {"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}], "source_pins": {"run9b_clang_sha256": "24e5191c0314410398a5cfa26670fe4a7306b7e3f3a93aace0a17fd757339887", "sdk": "iPhoneOS17.5", "source_sha256": "c74fb06614f941f1848d685a092ee8ebcde6e62c557c24b49843a8650abacaee"}}
- **PASS** `build.xpc/launchd.plist.sig` {"artifact_sha256": "b93319c0b8fbdea497a121def7d335d51768bb2d9b3e51e47b57f951f2e48cbb", "patches": [{"id": "rtc-wallclock-fix", "sha256": "eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210"}, {"id": "wifi-ajprefs-trigger", "sha256": "4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152"}], "scripts": [{"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}], "source_pins": {"run8_image_sha256": "fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5"}}
- **PASS** `build.Payloads/kernel.macho.trustcache` {"artifact_sha256": "40d66dca8973cd537e4d04c4b32544ea05ce2c3f2d43d6ba8a307af15890adc4", "patches": [{"id": "rtc-wallclock-fix", "sha256": "eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210"}, {"id": "wifi-ajprefs-trigger", "sha256": "4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152"}, {"id": "run9b-rtc-calibration.patch", "sha256": "35f800b1c1f3544f2b237879ee2d852e676aafab7bcdd1eed93f7f46a78f9586"}, {"id": "mic-capture-v4", "sha256": "88cff2c6f4f094821c8c83d6a8c1e3269914a41abcaacb1b3d13c2a15fcba180"}, {"id": "run10b-stage2-fixes", "sha256": "1ba04136b43e0dc55021392100ef1ab3758d084a5751822afeef527a51902c61"}], "scripts": [{"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}, {"id": "run10-pack-run10.py", "sha256": "3771172bba3bbfae6243928744b045695ba050de261d5001283b14e2f8c5a1a3"}, {"id": "run10b-pack-run10.py", "sha256": "16ebd881e4acb1d4d35e9af2cad93b7a5b088e43f16953e881d26d31f7904519"}, {"id": "run26-run26-wsl.sh", "sha256": "4ce9cd0cd41c9382a40d612ebb5da672ddb1190ca340d8f2cdd624d6d1daf9dc"}, {"id": "run26-pack-run26.py", "sha256": "6663fcbc69ce1fa0b345243559f6e57b7c9be1ed5725510f1647e3d035e003b3"}, {"id": "run26-verify-release-invariants.py", "sha256": "6ae73973beedf817b120a4ae50069b8d905a50a5129d24bf5094ec3b48bb5b10"}, {"id": "run27-pack-run44.py", "sha256": "197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563"}, {"id": "run27-pack-b2-daily-addon.py", "sha256": "4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c"}, {"id": "run27-run44-wsl.sh", "sha256": "2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9"}, {"id": "run27-verify-release-invariants.py", "sha256": "c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492"}], "source_pins": {"android_gki_helper_sha256": "6ee0b2e3c3323ae8fccf326bf9a526451eac977005efabf7d129b3063bcfb945", "android_mkbootimg_sha256": "37d84b3d162e0bc62e36c1f4e1c63c85ea0caa9f29be023eb2f8efe006ad948c", "audio_cdhash": "52ef2cdac91b14675284ad314efd5d59d042387d", "run10_image_sha256": "b8d1762825d3674a641c3074fb4445a3477a6d9a6c7b124d073a001bab0dd59a", "run25a_image_sha256": "eb2d4fe042129a2003c50b95be9e20b6974f2a00a30fc2f72e2d6d227469033b", "run26_image_sha256": "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f", "run26_metal_cdhash": "430b46ea233b9d93928c048a046b25867760784c", "run26_recipe_sha256": "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768", "run8_image_sha256": "fa0f61961db07faf2fdf4d8532d134622977329a1a44aebbfdb00d0c90de76c5", "run8_owner_pack_script_sha256": "8ea9524b0ade2931b263e2d5a4635d9c6c94cb438bcacbd885dd61122d4f658d", "run9b_image_sha256": "49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db"}}
- **PASS** `build.daemons/org.unixnu.elish.rtc-sync.plist` {"artifact_sha256": "729fbb1cd4229f3dbf53e30a8c086241eb8f962b99ebfd3becfe97a8860411a1", "patches": [{"id": "rtc-wallclock-fix", "sha256": "eceb67ba8f10ebe7333c996d87626c6ef13323902bcca548fddf1e5bed4c4210"}], "scripts": [{"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}], "source_pins": {"plist_sha256": "729fbb1cd4229f3dbf53e30a8c086241eb8f962b99ebfd3becfe97a8860411a1"}}
- **PASS** `build.daemons/org.unixnu.elish.wifi-prefs-summary.plist` {"artifact_sha256": "9ba99dc9065a6e9e2e2cc5dd1ee40fca94251ba4bbc0d1fa48666755ff0d892f", "patches": [{"id": "wifi-ajprefs-trigger", "sha256": "4ef559d02d7bfea9ef882ef22aa007c521c94afdd311d38ae6a4f0e551ca3152"}], "scripts": [{"id": "run9b-pack-run9.py", "sha256": "7286c1fef17433771d5b25c04a2a1d0a37d638af96623de3bc38726ef07d7b21"}], "source_pins": {"plist_sha256": "9ba99dc9065a6e9e2e2cc5dd1ee40fca94251ba4bbc0d1fa48666755ff0d892f"}}
- **PASS** `build.Payloads/kernel.macho.adt` {"artifact_sha256": "807f23d721b81c5f09528fd38e99e7d103fe355146f5a60ebbe0f7e2726bba0f", "patches": [{"id": "periph-merge-run8", "sha256": "40eb6e46f8d46535eb193975ca73946815e958fb850dfe1292d6be4e3659219b"}], "scripts": [{"id": "run10-pack-run10.py", "sha256": "3771172bba3bbfae6243928744b045695ba050de261d5001283b14e2f8c5a1a3"}, {"id": "run12-run-wsl.sh", "sha256": "76009eb9b1f5b60ecbefa6fbbf999e2d7fd1139989b3fa6a2a93944853e51679"}, {"id": "run12-pack-run12.py", "sha256": "6540e354e00e6a1d385d3dd3d2678e45883800c265890abf7518d7424692fb0f"}, {"id": "run13-run-wsl.sh", "sha256": "210293c95fee58e043adb01300ec7e98d7273ed5e1f98551677024795647f998"}, {"id": "run13-pack-run13.py", "sha256": "238ce94bae2c54571e3063673f9dd10f18c61c1bd835fd67d4271bf21f0ba7c6"}], "source_pins": {"board_sha256": "2d196d2051c7ba66b21ad4c8cb16edd4aa735d08aecfa3d75233a2dc082082f4", "elish_peripherals": 3, "run10b_image_sha256": "d72345563873f0901abd21ec3cdb2c53492c05620f0511fb86d3728839f497ac", "run12_image_sha256": "79e310af18d6126d5a6c619e313064b0f2ce2ef8741f9fd3ed63a1d3f44c9948", "run9b_image_sha256": "49185cb778ca2c3d704806fe8829ce15c50d946e73f90005a28e42818cc756db"}}
- **PASS** `build.Payloads/kernel.macho.gpuaddon` {"artifact_sha256": "27c5ece1854d8078b8dd6af2397a2999fcda9d5e632a51eed7ca68acaa063d04", "patches": [{"id": "run26-metal-plugin-cache-turnip-diagnostics.patch", "sha256": "226ce4bd2c90e565af094413c4fb664bb42900b487565a57a257206697c41bc9"}, {"id": "run26-metal-frontend-rendering.patch", "sha256": "3060f66ac81944897264cacb1ee52946b4183898e7b693721570a20b1541ea4f"}, {"id": "run27-safari-submission.patch", "sha256": "c1b6ad6db7f98b57b156734bc956e4eb5428f7ecacf57d1d4099b04b0f7edd1f"}, {"id": "run27-safari-webkit-completion.patch", "sha256": "88342ad7559fbcdc5337ca3e10713be8263bc53fe0ee7a0c7eec41186de15ad0"}, {"id": "run27-safari-surface-flush-fix.patch", "sha256": "8fde0edc475eabe034f7ba779b3301271c6dbc181f97562dc5dc92cc4382e179"}, {"id": "run27-safari-tile-sync.patch", "sha256": "8b271dd2e3946c7f0bb23934b9b586103c2650a62263e5a9fac6becb0f4357b3"}, {"id": "run27-safari-bridge-wait-submitted.patch", "sha256": "a93a8b7d59e0edb4f833a9f3b418f320054c5e5135221d4bda84ef9d671184cd"}, {"id": "run27-safari-host-page-shadow.patch", "sha256": "0d02a7a911fd494c9b6487222dc6cc1bbf2164fd48a313bcd807e83031ababaa"}, {"id": "run27-safari-bridge-host-policy.patch", "sha256": "351917e74eb14ad45ab4e0cf53374c2af50c157cc4ca10ee6b81ecc4d8ff3bd4"}, {"id": "run27-safari-render-server-checked.patch", "sha256": "93305f3f7ad70221c8d63895457c71292889c296933b5c540446e23b3696fbb9"}, {"id": "run27-safari-single-sync.patch", "sha256": "c3dd9badcce148312d5c2c0a62d0e8bbf2e6175bd21f28e031aaccb26594abbb"}, {"id": "run27-metal-rotated-framebuffer-row-pitch.patch", "sha256": "633992f67910e84e1f8c14e447b718a5e451d82c33cfb5b28e191100072a4a27"}, {"id": "run27-metal-rotated-tiled-fastpath.patch", "sha256": "1b4d98880ac728c60a71c70eb20a11a1a1f4a71d9da8fa3305085883859d458c"}, {"id": "run27-metal-sandbox-shader-cache.patch", "sha256": "5168c0918839fcfc788eb2046fca56437887a4e8c188b6cae3836c3f39d2c7f9"}, {"id": "run27-adrenoprobed-hotdebug.patch", "sha256": "89d85199eb8fd912c295ee49739832ecfea0c5754f251c34a5670d833ffe7019"}, {"id": "run27-native-elish-debug-binmode-persist.patch", "sha256": "6949fcb4fdc301917fb9669049b58942ca6dd4efb73cddc53296227920988b85"}, {"id": "run27-native-elish-debug-force-migration.patch", "sha256": "25c9c8dbf28c2e27b6c8a0daff00e06a7e26d42e930b94c4ec35c6c734698ef1"}, {"id": "run27-native-elish-debug-clear-migration.patch", "sha256": "1503736396637e863bb018b8dcf312220ba67d4ea149b0d7ea0ba1eb384cbf11"}], "scripts": [{"id": "run26-run26-wsl.sh", "sha256": "4ce9cd0cd41c9382a40d612ebb5da672ddb1190ca340d8f2cdd624d6d1daf9dc"}, {"id": "run26-pack-run26.py", "sha256": "6663fcbc69ce1fa0b345243559f6e57b7c9be1ed5725510f1647e3d035e003b3"}, {"id": "run26-verify-release-invariants.py", "sha256": "6ae73973beedf817b120a4ae50069b8d905a50a5129d24bf5094ec3b48bb5b10"}, {"id": "run27-pack-run44.py", "sha256": "197c583ff551b197bf703b147be7beefc1826512f6cd347196eb5e654aeee563"}, {"id": "run27-pack-b2-daily-addon.py", "sha256": "4a74d893a39a3fec003c974f23d091f7d99e8d2cd06345617fbfc8a698e47e1c"}, {"id": "run27-run44-wsl.sh", "sha256": "2f4fdc0b1d3f17b22763269e1191ac49d164e6cf1151092cb0f0d20feb8a8bf9"}, {"id": "run27-verify-release-invariants.py", "sha256": "c18d87b090f837d25d1e248fbfd86ed933bde6084451790f7d2af59b65647492"}], "source_pins": {"android_gki_helper_sha256": "6ee0b2e3c3323ae8fccf326bf9a526451eac977005efabf7d129b3063bcfb945", "android_mkbootimg_sha256": "37d84b3d162e0bc62e36c1f4e1c63c85ea0caa9f29be023eb2f8efe006ad948c", "run25a_image_sha256": "eb2d4fe042129a2003c50b95be9e20b6974f2a00a30fc2f72e2d6d227469033b", "run26_image_sha256": "72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f", "run26_metal_cdhash": "430b46ea233b9d93928c048a046b25867760784c", "run26_recipe_sha256": "1bcf1d8387794aaba2a9e9a1696bf8a099fc0e739bd116646f7e3969ae1a7768", "run8_owner_pack_script_sha256": "8ea9524b0ade2931b263e2d5a4635d9c6c94cb438bcacbd885dd61122d4f658d"}}

## Packed binaries and storage safety

- **PASS** `core.protected_diff` {"diff_sha256": "773f342bd99da2fb159203cb0fb8c811540eed0e0fdef3935b75ab55b27387fd", "staged_diff_empty": true}
- **PASS** `target.android` {"additional command line args": "", "boot header size": "1648", "boot image header version": "1", "boot magic": "ANDROID!", "command line args": "", "kernel load address": "0x00008000", "kernel tags load address": "0x01e00000", "kernel_size": "2170247", "os patch level": "None", "os version": "None", "page size": "4096", "product name": "", "ramdisk load address": "0x01000000", "ramdisk size": "197132288", "recovery dtbo offset": "0x0000000000000000", "recovery dtbo size": "0", "second bootloader load address": "0x00000000", "second bootloader size": "0"}
- **PASS** `target.fat` fsck.fat 4.2 (2021-01-31) target/ramdisk: 10 files, 79919/95873 clusters
- **PASS** `target.payload` {"missing": [], "unapproved": []}
- **PASS** `target.data_seed` 5b220d2a15a1b21a945b00fc2513ed4e01f3386e6b58007457548d8d98298bb6
- **PASS** `target.trust.addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 545b329ed32024eff29a8e6324d063c6958ec194
- **PASS** `target.trust.addons/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib` 1eeb828b66952126485fcd96e5a772bf9313a4c9
- **PASS** `target.trust.audio/BTAudioHALPlugin.driver/BTAudioHALPlugin` f841dfd56a05da8da996e74acf3dd6072dc0da58
- **PASS** `target.trust.audio/T970Audio.driver/T970Audio` 52ef2cdac91b14675284ad314efd5d59d042387d
- **PASS** `target.trust.bin/adrenoprobed` 310966096c2df8beeb4e1008efec5dbf94d1672e
- **PASS** `target.trust.bin/elish-rtc-sync` 24cf2d255895d4d89bd000f49aa2d08cfb576d9a
- **PASS** `target.trust.bt-bin/BlueTool` 9ff570b595a4332f2f828b3a061977618938ab2b
- **PASS** `target.trust.bt-bin/bluetoothd` 069721cfd98fd6b5152386cb4402cd9584bd663f
- **PASS** `target.trust.wifi-bin/unixnu-wpa_supplicant` acae41ca723dac370589d5640e1ce29069db8cbb
- **PASS** `target.trust.wifi-bin/wifi-prefs-summary` a08fba28076e19620ee29cc04c5e5663b140c693
- **PASS** `target.trust.xpc/launchd.plist` 1c4784fd1a156e36ced536de4d794082856169cc
- **PASS** `target.image_integrity` e1935d10a59bc2171d04166acaaffa7504394f6e20441cd3e261869adca39b03
- **PASS** `kernel.required_strings.[c3-gpu-publish] publish_calls=` '[c3-gpu-publish] publish_calls=' is present in kernel
- **PASS** `kernel.required_strings./sbin/launchd` '/sbin/launchd' is present in kernel
- **PASS** `kernel.required_strings.bindfs` 'bindfs' is present in kernel
- **PASS** `kernel.required_strings./System/Library/LaunchDaemons` '/System/Library/LaunchDaemons' is present in kernel
- **PASS** `kernel.required_strings./System/Library/Audio/Plug-Ins/HAL` '/System/Library/Audio/Plug-Ins/HAL' is present in kernel
- **PASS** `kernel.required_strings./System/Library/xpc` '/System/Library/xpc' is present in kernel
- **PASS** `kernel.required_strings./System/Library/Extensions` '/System/Library/Extensions' is present in kernel
- **PASS** `kernel.required_strings.[wifi-ajtrace]` '[wifi-ajtrace]' is present in kernel
- **PASS** `kernel.required_strings.[c3-battery] smb5 sample=` '[c3-battery] smb5 sample=' is present in kernel
- **PASS** `kernel.required_strings.[c3-scanout]` '[c3-scanout]' is present in kernel
- **PASS** `kernel.required_strings.HID ALS front copyEvent` 'HID ALS front copyEvent' is present in kernel
- **PASS** `kernel.required_strings.KTZ8866 write MSB failed` 'KTZ8866 write MSB failed' is present in kernel
- **PASS** `kernel.required_strings.display blank=%d saved=%u en=0x%02x verified=%d attempts=%u` 'display blank=%d saved=%u en=0x%02x verified=%d attempts=%u' is present in kernel
- **PASS** `kernel.required_strings.[c3-rtc] pm8150` '[c3-rtc] pm8150' is present in kernel
- **PASS** `kernel.required_strings.elish-rtc-set-sample` 'elish-rtc-set-sample' is present in kernel
- **PASS** `kernel.required_strings./private/var/preferences/elish-rtc-offset.dat` '/private/var/preferences/elish-rtc-offset.dat' is present in kernel
- **PASS** `kernel.required_strings.required launchd addon file` 'required launchd addon file' is present in kernel
- **PASS** `kernel.required_strings./System/Library/xpc union mount failed` '/System/Library/xpc union mount failed' is present in kernel
- **PASS** `kernel.required_strings.t970-audio-mic` 't970-audio-mic' is present in kernel
- **PASS** `kernel.required_strings.elish-peripherals` 'elish-peripherals' is present in kernel
- **PASS** `kernel.required_strings.[gpu-note]` '[gpu-note]' is present in kernel
- **PASS** `kernel.required_strings.[wifi-ajtrace] file` '[wifi-ajtrace] file' is present in kernel
- **PASS** `kernel.required_strings.[wifi-ajtrace] ioctl` '[wifi-ajtrace] ioctl' is present in kernel
- **PASS** `kernel.required_strings.Metal addon readback failed` 'Metal addon readback failed' is present in kernel
- **PASS** `kernel.required_strings.does not resolve to verified Data` 'does not resolve to verified Data' is present in kernel
- **PASS** `kernel.required_strings.cannot remove persistent FDR overlay` 'cannot remove persistent FDR overlay' is present in kernel
- **PASS** `kernel.required_strings.[usb-restore]` '[usb-restore]' is present in kernel
- **PASS** `kernel.required_strings.elish_dbg` 'elish_dbg' is present in kernel
- **PASS** `kernel.required_strings.NativeSandboxGrantMinMemMB` 'NativeSandboxGrantMinMemMB' is present in kernel
- **PASS** `kernel.required_strings.AppleMetalGLRenderer` 'AppleMetalGLRenderer' is present in kernel
- **PASS** `kernel.symbol.NativeAdrenoMemory::publishImported(` NativeAdrenoMemory::publishImported(
- **PASS** `kernel.symbol.NativeAdrenoVm::publishImported(` NativeAdrenoVm::publishImported(
- **PASS** `kernel.symbol._native_ufs_store_open` _native_ufs_store_open
- **PASS** `kernel.symbol._t970_wifi_stack_run` _t970_wifi_stack_run
- **PASS** `kernel.symbol._t970_sensors_start` _t970_sensors_start
- **PASS** `kernel.symbol._elish_haptics_start` _elish_haptics_start
- **PASS** `kernel.symbol.elish_slpi_dma_start(ElishSlpiDma*)` elish_slpi_dma_start(ElishSlpiDma*)
- **PASS** `kernel.symbol.elish_apps_smmu_lock()` elish_apps_smmu_lock()
- **PASS** `kernel.symbol._native_hid_als_start` _native_hid_als_start
- **PASS** `kernel.symbol._native_hid_als_invalidate` _native_hid_als_invalidate
- **PASS** `kernel.symbol._elish_rtc_probe` _elish_rtc_probe
- **PASS** `kernel.symbol._elish_rtc_restore_offset` _elish_rtc_restore_offset
- **PASS** `kernel.symbol._armdt_platform_clock_register` _armdt_platform_clock_register
- **PASS** `kernel.symbol._armdt_platform_clock_valid` _armdt_platform_clock_valid
- **PASS** `kernel.symbol._elish_peripheral_flags` _elish_peripheral_flags
- **PASS** `kernel.symbol._elish_pen_charger_start` _elish_pen_charger_start
- **PASS** `kernel.symbol._elish_pogo_start` _elish_pogo_start
- **PASS** `kernel.symbol._elish_wifi_fileop_trace_start` _elish_wifi_fileop_trace_start
- **PASS** `kernel.symbol._elish_wifi_service_mount_status` _elish_wifi_service_mount_status
- **PASS** `kernel.symbol._elish_ramoops_start` _elish_ramoops_start
- **PASS** `kernel.symbol._elish_ramoops_enqueue` _elish_ramoops_enqueue
- **PASS** `kernel.symbol._elish_ramoops_mapped` _elish_ramoops_mapped
- **PASS** `kernel.symbol._elish_ramoops_append` _elish_ramoops_append
- **PASS** `NativeAdrenoMetal.required_strings.org.unixnu.metal.t970` 'org.unixnu.metal.t970' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal (0002-adreno-metal-cache.patch)
- **PASS** `NativeAdrenoMetal.required_strings.supportsExtendedXR10Formats` 'supportsExtendedXR10Formats' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.tu-debug=` 'tu-debug=' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.NativeMetalWithhold` 'NativeMetalWithhold' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.NMB_WITHHOLD` 'NMB_WITHHOLD' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.apple-families` 'apple-families' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.NativeAdrenoMetal state` 'NativeAdrenoMetal state' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.com.apple.chrono.WidgetRenderer-Default` 'com.apple.chrono.WidgetRenderer-Default' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.NativeTurnipDebug` 'NativeTurnipDebug' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.r26 cache=` 'r26 cache=' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.useResources:count:usage:stages:` 'useResources:count:usage:stages:' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.required_strings.commitAndWaitUntilSubmitted` 'commitAndWaitUntilSubmitted' is present in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.forbidden_strings.deviceLinearReadOnlyTextureAlignmentBytes` 'deviceLinearReadOnlyTextureAlignmentBytes' is absent in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal (0001-adreno-metal.patch)
- **PASS** `NativeAdrenoMetal.forbidden_strings.minConstantBufferAlignmentBytes` 'minConstantBufferAlignmentBytes' is absent in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal (0001-adreno-metal.patch)
- **PASS** `NativeAdrenoMetal.forbidden_strings.BoPublish failed` 'BoPublish failed' is absent in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.forbidden_strings.BoPublish` 'BoPublish' is absent in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `NativeAdrenoMetal.forbidden_strings./private/var/ngpu/debug/surface-flush` '/private/var/ngpu/debug/surface-flush' is absent in addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal
- **PASS** `libvulkan_freedreno.symbol._tu_darwin_note` _tu_darwin_note
- **PASS** `unixnu-wpa_supplicant.required_strings.not allowed without TKIP as the pairwise cipher` 'not allowed without TKIP as the pairwise cipher' is present in wifi-bin/unixnu-wpa_supplicant
- **PASS** `unixnu-wpa_supplicant.symbol._sheng_associate` _sheng_associate
- **PASS** `T970Audio.symbol._T970Audio_Create` _T970Audio_Create
- **PASS** `BTAudioHALPlugin.symbol._AudioServerPlugIn_Create` _AudioServerPlugIn_Create
- **PASS** `adrenoprobed.required_strings./dev/elish_dbg` '/dev/elish_dbg' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.elish-debug=1` 'elish-debug=1' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.EDBB` 'EDBB' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.oslog-query` 'oslog-query' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.oslog-stream` 'oslog-stream' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.pluginkit` 'pluginkit' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.LoggingSupport` 'LoggingSupport' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings./private/var/tmp/elish-debug.lock` '/private/var/tmp/elish-debug.lock' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.CFPropertyListCreateWithData` 'CFPropertyListCreateWithData' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.screenshot` 'screenshot' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.screenshot-crop` 'screenshot-crop' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.tap` 'tap' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.swipe` 'swipe' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.force-migration` 'force-migration' is present in bin/adrenoprobed
- **PASS** `adrenoprobed.required_strings.clear-migration` 'clear-migration' is present in bin/adrenoprobed
- **PASS** `wifi-prefs-summary.required_strings.[wifi-ajprefs]` '[wifi-ajprefs]' is present in wifi-bin/wifi-prefs-summary
- **PASS** `wifi-prefs-summary.required_strings.com.apple.wifi.plist` 'com.apple.wifi.plist' is present in wifi-bin/wifi-prefs-summary
- **PASS** `wifi-prefs-summary.required_strings.com.apple.wifi-networks.plist` 'com.apple.wifi-networks.plist' is present in wifi-bin/wifi-prefs-summary
- **PASS** `wifi-prefs-summary.symbol._main` _main
- **PASS** `elish-rtc-sync.required_strings.[c3-rtc-sync]` '[c3-rtc-sync]' is present in bin/elish-rtc-sync
- **PASS** `elish-rtc-sync.required_strings./private/var/preferences/elish-rtc-offset.dat` '/private/var/preferences/elish-rtc-offset.dat' is present in bin/elish-rtc-sync
- **PASS** `elish-rtc-sync.symbol._main` _main
- **PASS** `kernel.macho_header` MH_MAGIC_64   ARM64        ALL  0x00     EXECUTE    25       5856   NOUNDEFS PIE
- **PASS** `kernel.undefined` {"count": 0, "symbols": []}
- **PASS** `kernel.integration` {"dit_instructions": 0, "executable_segments": {"__KLD": 16384, "__PLK_TEXT_EXEC": 20447232, "__TEXT_EXEC": 9830400}, "macho_noundefs": true, "undefined_symbols": 0, "unique_symbols": ["_elish_wifi_start", "_native_adreno_accelerator_allocate", "_native_adreno_bo_publish_stats", "_native_adreno_pool_stats_uncached", "_native_ram_block_volume_seed", "_native_ufs_store_gpt_check", "_native_ufs_store_mode", "_native_ufs_store_open", "_native_ufs_store_read", "_native_ufs_store_sync", "_native_ufs_store_write", "_native_ufs_store_write_cached", "_qcom_cmd_db_find", "_qcom_glink_channel", "_qcom_glink_init", "_qcom_glink_poll", "_qcom_glink_rx_avail", "_qcom_glink_send", "_qcom_glink_set_rx", "_qcom_glink_tx_avail", "_qcom_mdt_metadata", "_qcom_mdt_metadata_size", "_qcom_mdt_parse", "_qcom_mdt_place", "_qcom_mdt_span", "_qcom_mdt_split", "_qcom_mdt_split_read", "_qcom_rpmh_active_request", "_qcom_rpmh_finish", "_qcom_rpmh_level_index", "_qcom_smem_alloc", "_qcom_smem_find", "_qcom_smem_partition", "_qcom_smem_read32", "_qcom_smem_write32", "_qcom_smp2p_add_entry", "_qcom_smp2p_check_in", "_qcom_smp2p_find_in", "_qcom_smp2p_in_value", "_qcom_smp2p_init_out", "_qcom_smp2p_out_value", "_qcom_smp2p_service", "_qcom_smp2p_update", "_t970_adsp_start", "_t970_audio_start", "_t970_bluetooth_start", "_t970_rpmh_lock", "_t970_rpmh_unlock", "_t970_rpmh_write", "_t970_service_exec_exempt", "_t970_shutdown_failsafe", "_t970_wifi_stack_run"]}
- **PASS** `metal.bundle_seal` 545b329ed32024eff29a8e6324d063c6958ec194
- **PASS** `supplicant.adhoc` {"adhoc": true, "cdhash": "acae41ca723dac370589d5640e1ce29069db8cbb", "page_size": 4096}
- **PASS** `DarwinBoot.transport` c76e9f0bd0377f077e07899a748d480fa06af16c2d23dd6e9290dff1b9802a58
- **PASS** `bo_publish_selector_19` {"expected_sha256": "647509a53b53ffb102745a5e64bda6b95a415a0bb3189d9062933b8448191ec3", "observed_sha256": "647509a53b53ffb102745a5e64bda6b95a415a0bb3189d9062933b8448191ec3", "patterns": {"#0x4250\\b": true, "mov\\s+w1, #0x13\\b": true, "runCore": true}, "purpose": "AGXDeviceUserClient dispatch selects BoPublish at index 19", "symbol": "__ZN19AGXDeviceUserClient8runTimedEjPKvmPvmPy"}
- **PASS** `bo_publish_cache_clean` {"expected_sha256": "cc0d5d4e6afaa6f3ca69220038deecafc12b389455f09f7395139511cf0a7273", "observed_sha256": "cc0d5d4e6afaa6f3ca69220038deecafc12b389455f09f7395139511cf0a7273", "patterns": {"dc\\s+cvac": true}, "purpose": "Publish CPU-written imports with dc cvac before GPU consumption", "symbol": "__Z33NativeAdrenoMaintainPhysicalPagesym26NativeAdrenoCacheOperation"}
- **PASS** `bo_publish_import_bounds` {"expected_sha256": "9fd29ae6d5196db02dbeab9952fed7369f9376f4da5ccf2d6fce7f93ce70b627", "observed_sha256": "9fd29ae6d5196db02dbeab9952fed7369f9376f4da5ccf2d6fce7f93ce70b627", "patterns": {"NativeAdrenoMaintainPhysicalPages": true}, "purpose": "Clip BoPublish cache maintenance to the imported allocation's physical spans", "symbol": "__ZN18NativeAdrenoMemory15publishImportedEmm"}
- **PASS** `ufs_front_rear_guard` {"expected_sha256": "7b83a93ab61f59e131a1af851a9c16e5a899b48457cda4c9cd6717c1c2391f76", "observed_sha256": "7b83a93ab61f59e131a1af851a9c16e5a899b48457cda4c9cd6717c1c2391f76", "patterns": {"add\\s+\\w+, \\w+, #0x400\\b": true, "sub\\s+\\w+, \\w+, #0x400\\b": true}, "purpose": "Validate ElishUfs persistent bounds with 1024 4 KiB blocks at both edges", "symbol": "__ZN11elish_store10tailWindowEyyyyyRNS_6WindowE"}
- **PASS** `ufs_persist_uses_guard` {"expected_sha256": "014e91e6448416a4e26c07d1d59adbdabe5023d533a4e46d1c7cb3c3803b6e7a", "observed_sha256": "014e91e6448416a4e26c07d1d59adbdabe5023d533a4e46d1c7cb3c3803b6e7a", "patterns": {"tailWindow": true}, "purpose": "UFS persistent store open calls the guarded tailWindow calculation", "symbol": "_native_ufs_store_open"}
- **PASS** `wifi_op12_tkip_and_wpa1` {"expected_sha256": "820e7de1b74d998bfb27fe7fa43ab853afd2bb219791a95988babdc92fb6ae01", "observed_sha256": "820e7de1b74d998bfb27fe7fa43ab853afd2bb219791a95988babdc92fb6ae01", "patterns": {"#0xf64e\\b": true, "answer_bytes": true}, "purpose": "T970WifiNet operation 12 reports the 12-byte capability response with bits 1, 12, 13 and 15", "symbol": "__ZN12_GLOBAL__N_18if_ioctlEP7__ifnetmPv"}
- **PASS** `wifi_scan_ie_capacity` {"expected_sha256": "89c176466318596902a2fe92e7a561d0ea20a065eb1543bedcf5703e49b301f1", "observed_sha256": "89c176466318596902a2fe92e7a561d0ea20a065eb1543bedcf5703e49b301f1", "patterns": {"#0x400\\b": true}, "purpose": "T970WifiNet copies the scan IE payload with a 1024-byte clamp", "symbol": "__ZN12_GLOBAL__N_111fill_resultERNS_11scan_resultERK11nw_bss_info"}

## Boot argument consumers

- **PASS** `boot_args.bytes` 969
- **PASS** `boot_args.serial` {"board": "serial=3", "consumers": {"kernel": true}, "expected": "serial=3", "packed": "serial=3", "parser_evidence": "XNU arm_init.c"}
- **PASS** `boot_args.kt_fixed_zones` {"board": "kt_fixed_zones=120", "consumers": {"kernel": true}, "expected": "kt_fixed_zones=120", "packed": "kt_fixed_zones=120", "parser_evidence": "XNU kalloc.c"}
- **PASS** `boot_args.armcpu-edge` {"board": "armcpu-edge=1", "consumers": {"kernel": true}, "expected": "armcpu-edge=1", "packed": "armcpu-edge=1", "parser_evidence": "ArmCpu.cpp"}
- **PASS** `boot_args.cpufreq` {"board": "cpufreq=4", "consumers": {"kernel": true}, "expected": "cpufreq=4", "packed": "cpufreq=4", "parser_evidence": "CpuFreqProbe.cpp"}
- **PASS** `boot_args.cpufreq-cap` {"board": "cpufreq-cap=3200", "consumers": {"kernel": true}, "expected": "cpufreq-cap=3200", "packed": "cpufreq-cap=3200", "parser_evidence": "CpuFreqProbe.cpp"}
- **PASS** `boot_args.pmgr` {"board": "pmgr=2", "consumers": {"kernel": true}, "expected": "pmgr=2", "packed": "pmgr=2", "parser_evidence": "ShengPlatformPower.cpp"}
- **PASS** `boot_args.-no_slto_panic` {"board": "-no_slto_panic", "consumers": {"kernel": true}, "expected": "-no_slto_panic", "packed": "-no_slto_panic", "parser_evidence": "XNU startup.c debugger capability check"}
- **PASS** `boot_args.offline-mobile-graphics-load` {"board": "offline-mobile-graphics-load=1", "consumers": {"kernel": true}, "expected": "offline-mobile-graphics-load=1", "packed": "offline-mobile-graphics-load=1", "parser_evidence": "XNU bsd_init.c"}
- **PASS** `boot_args.offline-legacy-gop` {"board": "offline-legacy-gop=1", "consumers": {"kernel": true}, "expected": "offline-legacy-gop=1", "packed": "offline-legacy-gop=1", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-phase` {"board": "offline-legacy-phase=4", "consumers": {"kernel": true}, "expected": "offline-legacy-phase=4", "packed": "offline-legacy-phase=4", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-register` {"board": "offline-legacy-register=1", "consumers": {"kernel": true}, "expected": "offline-legacy-register=1", "packed": "offline-legacy-register=1", "parser_evidence": "XNU bsd_init.c and NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-unit-scale` {"board": "offline-legacy-unit-scale=2", "consumers": {"kernel": true}, "expected": "offline-legacy-unit-scale=2", "packed": "offline-legacy-unit-scale=2", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-pm` {"board": "offline-legacy-pm=1", "consumers": {"kernel": true}, "expected": "offline-legacy-pm=1", "packed": "offline-legacy-pm=1", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-validate` {"board": "offline-legacy-validate=1", "consumers": {"kernel": true}, "expected": "offline-legacy-validate=1", "packed": "offline-legacy-validate=1", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-transfer` {"board": "offline-legacy-transfer=1", "consumers": {"kernel": true}, "expected": "offline-legacy-transfer=1", "packed": "offline-legacy-transfer=1", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.offline-legacy-cpu-present` {"board": "offline-legacy-cpu-present=1", "consumers": {"kernel": true}, "expected": "offline-legacy-cpu-present=1", "packed": "offline-legacy-cpu-present=1", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.touch-hid` {"board": "touch-hid=1", "consumers": {"kernel": true}, "expected": "touch-hid=1", "packed": "touch-hid=1", "parser_evidence": "NativeHidInput.cpp and HidInputProbe.cpp"}
- **PASS** `boot_args.offline-key-events` {"board": "offline-key-events=1", "consumers": {"kernel": true}, "expected": "offline-key-events=1", "packed": "offline-key-events=1", "parser_evidence": "KeyStoreProbe.cpp"}
- **PASS** `boot_args.aks` {"board": "aks=1", "consumers": {"kernel": true}, "expected": "aks=1", "packed": "aks=1", "parser_evidence": "KeyStoreProbe.cpp"}
- **PASS** `boot_args.no-lc` {"board": "no-lc=1", "consumers": {"kernel": true}, "expected": "no-lc=1", "packed": "no-lc=1", "parser_evidence": "XNU mac_process.c"}
- **PASS** `boot_args.offline-apfs-load` {"board": "offline-apfs-load=1", "consumers": {"kernel": true}, "expected": "offline-apfs-load=1", "packed": "offline-apfs-load=1", "parser_evidence": "XNU bsd_init.c"}
- **PASS** `boot_args.offline-hid-input` {"board": "offline-hid-input=1", "consumers": {"kernel": true}, "expected": "offline-hid-input=1", "packed": "offline-hid-input=1", "parser_evidence": "HidInputProbe.cpp"}
- **PASS** `boot_args.elish-touch` {"board": "elish-touch=1", "consumers": {"kernel": true}, "expected": "elish-touch=1", "packed": "elish-touch=1", "parser_evidence": "ElishUfs.cpp"}
- **PASS** `boot_args.elish-usb-log` {"board": "elish-usb-log=1", "consumers": {"kernel": true}, "expected": "elish-usb-log=0", "packed": "elish-usb-log=0", "parser_evidence": "ElishUfs.cpp"}
- **PASS** `boot_args.elish-ufs-fast` {"board": "elish-ufs-fast=1", "consumers": {"kernel": true}, "expected": "elish-ufs-fast=1", "packed": "elish-ufs-fast=1", "parser_evidence": "ElishUfs.cpp"}
- **PASS** `boot_args.elish-ufs-root` {"board": "elish-ufs-root=1", "consumers": {"kernel": true}, "expected": "elish-ufs-root=1", "packed": "elish-ufs-root=1", "parser_evidence": "ElishUfs.cpp"}
- **PASS** `boot_args.data-persist` {"board": "data-persist=2", "consumers": {"kernel": true}, "expected": "data-persist=2", "packed": "data-persist=2", "parser_evidence": "PersistentStore.h"}
- **PASS** `boot_args.elish-gui-probe-seconds` {"board": "elish-gui-probe-seconds=600", "consumers": {"kernel": true}, "expected": "elish-gui-probe-seconds=0", "packed": "elish-gui-probe-seconds=0", "parser_evidence": "ElishUfs.cpp and CpuFreqProbe.cpp"}
- **PASS** `boot_args.elish-hil-run` {"board": "elish-hil-run=b2da7a000000044a", "consumers": {"kernel": true}, "expected": "elish-hil-run=b2da7a000000044a", "packed": "elish-hil-run=b2da7a000000044a", "parser_evidence": "GpuProbe.cpp"}
- **PASS** `boot_args.elish-buttons` {"board": "elish-buttons=2", "consumers": {"kernel": true}, "expected": "elish-buttons=2", "packed": "elish-buttons=2", "parser_evidence": "ButtonProbe.cpp"}
- **PASS** `boot_args.elish-backlight` {"board": "elish-backlight=1", "consumers": {"kernel": true}, "expected": "elish-backlight=1", "packed": "elish-backlight=1", "parser_evidence": "ElishBacklight.cpp"}
- **PASS** `boot_args.elish-battery` {"board": "elish-battery=1", "consumers": {"kernel": true}, "expected": "elish-battery=1", "packed": "elish-battery=1", "parser_evidence": "ElishBattery.cpp"}
- **PASS** `boot_args.elish-hall` {"board": "elish-hall=1", "consumers": {"kernel": true}, "expected": "elish-hall=1", "packed": "elish-hall=1", "parser_evidence": "NativeHidInput.cpp and ButtonProbe.cpp"}
- **PASS** `boot_args.elish-haptics` {"board": "elish-haptics=1", "consumers": {"kernel": true}, "expected": "elish-haptics=1", "packed": "elish-haptics=1", "parser_evidence": "ElishHaptics.cpp"}
- **PASS** `boot_args.t970-fsid` {"board": "t970-fsid=1", "consumers": {"kernel": true}, "expected": "t970-fsid=1", "packed": "t970-fsid=1", "parser_evidence": "XNU vfs_syscalls.c"}
- **PASS** `boot_args.t970-sensors` {"board": "t970-sensors=20", "consumers": {"kernel": true}, "expected": "t970-sensors=20", "packed": "t970-sensors=20", "parser_evidence": "T970Sensors.cpp and NativeHidInput.cpp"}
- **PASS** `boot_args.t970-adsp` {"board": "t970-adsp=2", "consumers": {"kernel": true}, "expected": "t970-adsp=2", "packed": "t970-adsp=2", "parser_evidence": "T970Adsp.cpp"}
- **PASS** `boot_args.t970-audio` {"board": "t970-audio=32", "consumers": {"kernel": true}, "expected": "t970-audio=32", "packed": "t970-audio=32", "parser_evidence": "XNU kern_exec.c and T970Audio.cpp"}
- **PASS** `boot_args.t970-bt` {"board": "t970-bt=257", "consumers": {"kernel": true}, "expected": "t970-bt=257", "packed": "t970-bt=257", "parser_evidence": "XNU kern_exec.c and T970Bluetooth.cpp"}
- **PASS** `boot_args.t970-wifi` {"board": "t970-wifi=6", "consumers": {"kernel": true}, "expected": "t970-wifi=6", "packed": "t970-wifi=6", "parser_evidence": "T970WifiProbe.cpp"}
- **PASS** `boot_args.t970-wifi-svc` {"board": "t970-wifi-svc=1", "consumers": {"kernel": true}, "expected": "t970-wifi-svc=1", "packed": "t970-wifi-svc=1", "parser_evidence": "XNU kern_exec.c and mac_vfs.c"}
- **PASS** `boot_args.pipa-gpu` {"board": "pipa-gpu=12", "consumers": {"kernel": true}, "expected": "pipa-gpu=12", "packed": "pipa-gpu=12", "parser_evidence": "GpuProbe.cpp"}
- **PASS** `boot_args.pipa-ddr-vote` {"board": "pipa-ddr-vote=1", "consumers": {"kernel": true}, "expected": "pipa-ddr-vote=1", "packed": "pipa-ddr-vote=1", "parser_evidence": "GpuProbe.cpp"}
- **PASS** `boot_args.gpu-addon` {"board": "gpu-addon=1", "consumers": {"kernel": true}, "expected": "gpu-addon=1", "packed": "gpu-addon=1", "parser_evidence": "XNU kern_exec.c native_gpu_addon_prepare"}
- **PASS** `boot_args.fb-gpu` {"board": "fb-gpu=1", "consumers": {"kernel": true}, "expected": "fb-gpu=1", "packed": "fb-gpu=1", "parser_evidence": "NativeGOPPresenter.cpp and LegacyDisplayProbe.cpp"}
- **PASS** `boot_args.dpu-scanout` {"board": "dpu-scanout=2", "consumers": {"kernel": true}, "expected": "dpu-scanout=2", "packed": "dpu-scanout=2", "parser_evidence": "NativeLegacyDisplay.cpp and DpuWindow.h"}
- **PASS** `boot_args.vsync` {"board": "vsync=60", "consumers": {"kernel": true}, "expected": "vsync=60", "packed": "vsync=60", "parser_evidence": "NativeLegacyDisplay.cpp (PE_parse_boot_argn). NativeAdrenoMetalPlugin.mm compiles its parser only under TARGET_OS_OSX."}
- **PASS** `boot_args.memory-outside` {"board": "memory-outside=1", "consumers": {"kernel": true}, "expected": "memory-outside=1", "packed": "memory-outside=1", "parser_evidence": "XNU arm_vm_init.c"}
- **PASS** `boot_args.memory-outside-floor` {"board": "memory-outside-floor=2836M", "consumers": {"kernel": true}, "expected": "memory-outside-floor=2836M", "packed": "memory-outside-floor=2836M", "parser_evidence": "XNU arm_vm_init.c and machine_routines.c. XNU bootargs.c getval accepts 2836M"}
- **PASS** `boot_args.boot-payload-release` {"board": "boot-payload-release=1", "consumers": {"kernel": true}, "expected": "boot-payload-release=1", "packed": "boot-payload-release=1", "parser_evidence": "NativeRamBlock.cpp"}
- **PASS** `boot_args.smp` {"board": "smp=1", "consumers": {"kernel": true}, "expected": "smp=1", "packed": "smp=1", "parser_evidence": "ArmCpu.cpp"}
- **PASS** `boot_args.t970-wifi-ajtrace` {"board": "t970-wifi-ajtrace=1", "consumers": {"kernel": true}, "expected": "t970-wifi-ajtrace=1", "packed": "t970-wifi-ajtrace=1", "parser_evidence": "KeyStoreProbe.cpp, T970WifiNet.cpp and t970-wifi-autojoin-trace.patch"}
- **PASS** `boot_args.elish-smb5-icl` {"board": "elish-smb5-icl=1", "consumers": {"kernel": true}, "expected": "elish-smb5-icl=1", "packed": "elish-smb5-icl=1", "parser_evidence": "ElishBattery.cpp parses the flag and starts the guarded SMB5 ICL monitor"}
- **PASS** `boot_args.elish-display-sleep` {"board": "elish-display-sleep=1", "consumers": {"kernel": true}, "expected": "elish-display-sleep=1", "packed": "elish-display-sleep=1", "parser_evidence": "NativeLegacyDisplay.cpp"}
- **PASS** `boot_args.elish-locationd` {"board": "elish-locationd=1", "consumers": {"kernel": true}, "expected": "elish-locationd=1", "packed": "elish-locationd=1", "parser_evidence": "XNU kern_exec.c"}
- **PASS** `boot_args.t970-audio-mic` {"board": "t970-audio-mic=1", "consumers": {"kernel": true}, "expected": "t970-audio-mic=1", "packed": "t970-audio-mic=1", "parser_evidence": "T970Audio.cpp (PE_parse_boot_argn t970-audio-mic)"}
- **PASS** `boot_args.elish-debug` {"board": "elish-debug=1", "consumers": {"adrenoprobed": true, "kernel": true}, "expected": "elish-debug=1", "packed": "elish-debug=1", "parser_evidence": "elish_debug_device.inc and NativeElishDebug.mm check elish-debug (idle LAN diagnostics enabled; USB CDC disabled on -nodog.img)"}

## Text fixup ledger

- **PASS** `text_fixups.board.dyld_shared_cache_arm64.15,421e8bc` dyld_shared_cache_arm64.15,421e8bc,28ad1bb0008544f9,c0035fd6008544f9
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.13,1b05bec` dyld_shared_cache_arm64.13,1b05bec,44008052,24008052
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.13,1b05b08` dyld_shared_cache_arm64.13,1b05b08,44008052,24008052
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.31,40c448` dyld_shared_cache_arm64.31,40c448,4001899ac2fc1736e7ffff17,4001899ae8ffff17e7ffff17
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,27cfe84` dyld_shared_cache_arm64.03,27cfe84,f39c35f060423839c0010034,f39c35f07f423839c0010034
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,27cfebc` dyld_shared_cache_arm64.03,27cfebc,e8079f1a68423839e80740f9,e8079f1a7f423839e80740f9
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,272df00` dyld_shared_cache_arm64.03,272df00,08a2359000813039e00313aa,08a235901f813039e00313aa
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,272dea4` dyld_shared_cache_arm64.03,272dea4,08a2359000412539e00313aa,08a235901f412539e00313aa
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,28d6ae4` dyld_shared_cache_arm64.03,28d6ae4,490932b028013b39fd7bc1a8,490932b03f013b39fd7bc1a8
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,28d7b7c` dyld_shared_cache_arm64.03,28d7b7c,4809329000813b39fd7bc1a8,480932901f813b39fd7bc1a8
- **PASS** `text_fixups.board.dyld_shared_cache_arm64.03,28d7ce0` dyld_shared_cache_arm64.03,28d7ce0,2900805209c12339c0035fd6,290080521fc12339c0035fd6
- **PASS** `text_fixups.board.exact_order` 11
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.15,421e8bc` dyld_shared_cache_arm64.15,421e8bc,28ad1bb0008544f9,c0035fd6008544f9
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.13,1b05bec` dyld_shared_cache_arm64.13,1b05bec,44008052,24008052
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.13,1b05b08` dyld_shared_cache_arm64.13,1b05b08,44008052,24008052
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.31,40c448` dyld_shared_cache_arm64.31,40c448,4001899ac2fc1736e7ffff17,4001899ae8ffff17e7ffff17
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,27cfe84` dyld_shared_cache_arm64.03,27cfe84,f39c35f060423839c0010034,f39c35f07f423839c0010034
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,27cfebc` dyld_shared_cache_arm64.03,27cfebc,e8079f1a68423839e80740f9,e8079f1a7f423839e80740f9
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,272df00` dyld_shared_cache_arm64.03,272df00,08a2359000813039e00313aa,08a235901f813039e00313aa
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,272dea4` dyld_shared_cache_arm64.03,272dea4,08a2359000412539e00313aa,08a235901f412539e00313aa
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,28d6ae4` dyld_shared_cache_arm64.03,28d6ae4,490932b028013b39fd7bc1a8,490932b03f013b39fd7bc1a8
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,28d7b7c` dyld_shared_cache_arm64.03,28d7b7c,4809329000813b39fd7bc1a8,480932901f813b39fd7bc1a8
- **PASS** `text_fixups.packed.dyld_shared_cache_arm64.03,28d7ce0` dyld_shared_cache_arm64.03,28d7ce0,2900805209c12339c0035fd6,290080521fc12339c0035fd6
- **PASS** `text_fixups.packed.exact_order` 11
- **PASS** `adt.persistent_data` Persistent packed Data mapping
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.15.421e8bc` {"actual": "28ad1bb0008544f9", "expected": "28ad1bb0008544f9"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.13.1b05bec` {"actual": "44008052", "expected": "44008052"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.13.1b05b08` {"actual": "44008052", "expected": "44008052"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.31.40c448` {"actual": "4001899ac2fc1736e7ffff17", "expected": "4001899ac2fc1736e7ffff17"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.27cfe84` {"actual": "f39c35f060423839c0010034", "expected": "f39c35f060423839c0010034"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.27cfebc` {"actual": "e8079f1a68423839e80740f9", "expected": "e8079f1a68423839e80740f9"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.272df00` {"actual": "08a2359000813039e00313aa", "expected": "08a2359000813039e00313aa"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.272dea4` {"actual": "08a2359000412539e00313aa", "expected": "08a2359000412539e00313aa"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.28d6ae4` {"actual": "490932b028013b39fd7bc1a8", "expected": "490932b028013b39fd7bc1a8"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.28d7b7c` {"actual": "4809329000813b39fd7bc1a8", "expected": "4809329000813b39fd7bc1a8"}
- **PASS** `text_fixups.donor.dyld_shared_cache_arm64.03.28d7ce0` {"actual": "2900805209c12339c0035fd6", "expected": "2900805209c12339c0035fd6"}

## Overlay and Jetsam policy

- **PASS** `launchd_mount_order` {"expected_sha256": "f8444574502e27926c2ebbd65d2e00625531c9aece9aaf94ab5cb249c74d9bb8", "observed_sha256": "f8444574502e27926c2ebbd65d2e00625531c9aece9aaf94ab5cb249c74d9bb8", "patterns": {"<_elish_rtc_restore_offset>": true, "<_load_init_program_at_path>": true, "<_native_gpu_addon_prepare>": true}, "purpose": "Prepare owner Data and addon mounts before exec of /sbin/launchd", "symbol": "_load_init_program"}
- **PASS** `mounts_prepared` {"expected_sha256": "efe8472ed0825d01e0c14bc85b2b801a15d0e9d7298794de9b4d01e1a0f3d5f3", "observed_sha256": "efe8472ed0825d01e0c14bc85b2b801a15d0e9d7298794de9b4d01e1a0f3d5f3", "patterns": {"<_native_gpu_addon_mount>": true, "<_panic>": true}, "purpose": "Require stage 5 and status 0 for the LaunchDaemons read-only union before launchd", "symbol": "_native_gpu_addon_prepare"}
- **PASS** `union_readonly` {"expected_sha256": "977b516f07c2195b9f2e5a9b9c11fb8d354de1b674ade736cd98d152ed28d680", "observed_sha256": "977b516f07c2195b9f2e5a9b9c11fb8d354de1b674ade736cd98d152ed28d680", "patterns": {"<_mount>": true, "<_vnode_lookup>": true, "mov\\s+w8, #0x21\\b": true}, "purpose": "Use MNT_RDONLY | MNT_UNION and probe lower and upper entries", "symbol": "_native_gpu_addon_mount"}
- **PASS** `overlay.paths` {"missing": [], "unapproved": []}
- **PASS** `overlay.mode.addons/NativeAdrenoMetal.bundle/Info.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.addons/NativeAdrenoMetal.bundle/_CodeSignature/CodeResources` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.addons/NativeAdrenoMetal.bundle/gpu-build.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.addons/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.addons/NativeAdrenoMetal.publish` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.audio/BTAudioHALPlugin.driver/BTAudioHALPlugin` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.audio/BTAudioHALPlugin.driver/Info.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.audio/BTAudioHALPlugin.driver/SpatialAudio.loctable` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.audio/BTAudioHALPlugin.driver/_CodeSignature/CodeResources` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.audio/T970Audio.driver/Info.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.audio/T970Audio.driver/T970Audio` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.audio/T970Audio.driver/_CodeSignature/CodeResources` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.bin/adrenoprobed` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.bin/elish-rtc-sync` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.bt-bin/BlueTool` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.bt-bin/bluetoothd` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.daemons/com.apple.jetsamproperties.J120.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.daemons/org.blu-sharky.adrenoprobed.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.daemons/org.unixnu.elish.rtc-sync.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.daemons/org.unixnu.elish.wifi-prefs-summary.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.diagnostics/com.apple.MobileWiFi.debug.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.etc/wifi/wpa_supplicant.conf` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/adsp/adsp.mbn` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/adsp/adspr.jsn` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/adsp/adspua.jsn` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/amss20.bin` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/bd_k81.elf` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/bd_k81a.elf` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/htbtfw20.tlv` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/htnv20.bin` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/m3.bin` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/qca6390/regdb.bin` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/ak991x_dri_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/bu27030_0_back.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/lsm6dso_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_ak991x_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_bu27030_0_back.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_lsm6dso_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_power_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_sx932x_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_sx932x_1.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sm8250_tcs3701.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_amd.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_amd_sw_disabled.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_aod.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_ccd.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_ccd_v3_walk.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_cm.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_dae.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_dbtap.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_device_orient.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_diag_filter.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_dpc.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_fmv.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_geomag_rv.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_gyro_cal.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_mag_cal.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_nonui.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_oem13.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_pedometer.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_rmd.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_rotv.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_sar_algo.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_sar_algo_1.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_screen_down.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_smd.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_tilt.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_tilt_sw_disabled.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sns_tilt_to_wake.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sx932x_0.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/sx932x_1.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/config/tcs3701.json` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/sensors/sns_reg_config` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/slpi.mbn` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/slpir.jsn` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.firmware/slpi/slpius.jsn` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.wifi-bin/unixnu-wpa_supplicant` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.wifi-bin/wifi-prefs-summary` {"actual": "0o755", "expected": "0o755"}
- **PASS** `overlay.mode.xpc/launchd.plist` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.mode.xpc/launchd.plist.sig` {"actual": "0o644", "expected": "0o644"}
- **PASS** `overlay.stock.audio/BTAudioHALPlugin.driver/BTAudioHALPlugin` 1087ab17acc980cc6aa3b071c7357c4712010a53caf32b896597fd6811f8091c
- **PASS** `overlay.stock.audio/BTAudioHALPlugin.driver/Info.plist` 816e2fb94822684a0bd06d279a2588488edef10e546000eb347197e5a22ad784
- **PASS** `overlay.stock.audio/BTAudioHALPlugin.driver/SpatialAudio.loctable` c71cbe8493b26f0abaee14b2219ab900c87c0fd6cf159cd5ef9cb788cca08930
- **PASS** `overlay.stock.audio/BTAudioHALPlugin.driver/_CodeSignature/CodeResources` 3c727b0f043e463c0227db49cef54c5567715986d08a46c98923c9bb73585e5a
- **PASS** `overlay.stock_hal_cdhash` f841dfd56a05da8da996e74acf3dd6072dc0da58
- **PASS** `overlay.required./System/Library/Audio/Plug-Ins/HAL/BTAudioHALPlugin.driver` audio/BTAudioHALPlugin.driver
- **PASS** `overlay.lower./System/Library/Audio/Plug-Ins/HAL/BuiltinAudioPlugin.driver` Union must expose stock lower entry BuiltinAudioPlugin.driver
- **PASS** `overlay.lower./System/Library/xpc/extensions.plist` Union must expose stock lower entry extensions.plist
- **PASS** `overlay.lower./System/Library/LaunchDaemons/com.apple.backboardd.plist` Union must expose stock lower entry com.apple.backboardd.plist
- **PASS** `overlay.lower./System/Library/LaunchDaemons/com.apple.iomfb_fdr_loader.plist` Union must expose stock lower entry com.apple.iomfb_fdr_loader.plist
- **PASS** `overlay.lower./System/Library/Extensions/AGXMetalA10.bundle` Union must expose stock lower entry AGXMetalA10.bundle
- **PASS** `overlay.lower./Library/Wallpaper/Collections/iPadOS_17~ipad.wallpaperCollection/Wallpapers/7570.iPadOS_17_Flat-1024w-1366h@2x~ipad.wallpaper/7570.iPadOS_17_Flat_Background-1024w-1366h@2x~ipad.ca/assets/J120.HEIC` Union must expose stock lower entry assets/J120.HEIC
- **PASS** `overlay.lower./private/preboot/Cryptexes` Union must expose stock lower entry Cryptexes
- **PASS** `jetsam.com.apple.WebKit.GPU` {"expected": {"ActiveSoftMemoryLimit": 512, "InactiveHardMemoryLimit": 512}, "packed": {"ActiveSoftMemoryLimit": 512, "InactiveHardMemoryLimit": 512}}
- **PASS** `jetsam.Daemon.com.apple.SpringBoard` {"expected": {"ActiveSoftMemoryLimit": 768, "EnergyEfficiencyMode": "UserInterface", "InactiveHardMemoryLimit": -1, "InactiveSoftMemoryLimit": 512, "JetsamPriority": 160, "ThreadLimit": 512}, "packed": {"ActiveSoftMemoryLimit": 768, "EnergyEfficiencyMode": "UserInterface", "InactiveHardMemoryLimit": -1, "InactiveSoftMemoryLimit": 512, "JetsamPriority": 160, "ThreadLimit": 512}}
- **PASS** `jetsam.SystemApp.com.apple.chrono.WidgetRenderer-Default` {"expected": {"ActiveSoftMemoryLimit": 384, "EnergyEfficiencyMode": "UserInterface", "InactiveSoftMemoryLimit": 256, "JetsamPriority": 150}, "packed": {"ActiveSoftMemoryLimit": 384, "EnergyEfficiencyMode": "UserInterface", "InactiveSoftMemoryLimit": 256, "JetsamPriority": 150}}
- **PASS** `jetsam.SystemXPCService.com.apple.MapKit.SnapshotService` {"expected": {"ActiveSoftMemoryLimit": 384, "InactiveHardMemoryLimit": 384}, "packed": {"ActiveSoftMemoryLimit": 384, "InactiveHardMemoryLimit": 384}}
- **PASS** `jetsam.XPCService.com.apple.springboard.SBRendererService` {"expected": {"ActiveSoftMemoryLimit": 512, "InactiveHardMemoryLimit": 256}, "packed": {"ActiveSoftMemoryLimit": 512, "InactiveHardMemoryLimit": 256}}
- **PASS** `jetsam.Extension.com.apple.posterkit.provider` {"expected": {"ActiveHardMemoryLimit": -1, "ActiveSoftMemoryLimit": 256, "InactiveHardMemoryLimit": 256, "PosterProvider_EditingSoftMemoryLimit": -1, "PosterProvider_Rendering_EntitledSoftMemoryLimit": 200, "PosterProvider_Rendering_NominalSoftMemoryLimit": 30, "PosterProvider_Rendering_PhotosSoftMemoryLimit": 250, "PosterProvider_Updating_EntitledSoftMemoryLimit": 30, "PosterProvider_Updating_PhotosSoftMemoryLimit": 250}, "packed": {"ActiveHardMemoryLimit": -1, "ActiveSoftMemoryLimit": 256, "InactiveHardMemoryLimit": 256, "PosterProvider_EditingSoftMemoryLimit": -1, "PosterProvider_Rendering_EntitledSoftMemoryLimit": 200, "PosterProvider_Rendering_NominalSoftMemoryLimit": 30, "PosterProvider_Rendering_PhotosSoftMemoryLimit": 250, "PosterProvider_Updating_EntitledSoftMemoryLimit": 30, "PosterProvider_Updating_PhotosSoftMemoryLimit": 250}}
- **PASS** `jetsam.stock_policy` 8977139b01989738b042a53f791a99023f84dea5967bc05c5269073bf4146217
- **PASS** `launchd.job.org.unixnu.wifi.supplicant` {"label": "org.unixnu.wifi.supplicant", "matching_jobs": 1, "program": ["/private/var/ngpu/wifi-bin/unixnu-wpa_supplicant"]}
- **PASS** `launchd.noop.org.unixnu.wifi.supplicant.JetsamProperties` JetsamProperties must be supplied through effective J120 policy for org.unixnu.wifi.supplicant
- **PASS** `jetsam.org.unixnu.wifi.supplicant.JetsamPriority` {"minimum": 140, "packed": 140}
- **PASS** `jetsam.org.unixnu.wifi.supplicant.ActiveSoftMemoryLimit` {"minimum": 64, "packed": 64}
- **PASS** `jetsam.org.unixnu.wifi.supplicant.InactiveHardMemoryLimit` {"minimum": 64, "packed": 64}
- **PASS** `jetsam.org.unixnu.wifi.supplicant.spawn` {"j120_pressure_exit": false, "job": "Interactive", "job_pressure_exit": false}
- **PASS** `launchd.job.org.unixnu.bluetooth.bluetool` {"label": "org.unixnu.bluetooth.bluetool", "matching_jobs": 1, "program": ["/private/var/ngpu/bt-bin/BlueTool"]}
- **PASS** `launchd.noop.org.unixnu.bluetooth.bluetool.JetsamProperties` JetsamProperties must be supplied through effective J120 policy for org.unixnu.bluetooth.bluetool
- **PASS** `jetsam.org.unixnu.bluetooth.bluetool.JetsamPriority` {"minimum": 120, "packed": 120}
- **PASS** `jetsam.org.unixnu.bluetooth.bluetool.ActiveSoftMemoryLimit` {"minimum": 64, "packed": 64}
- **PASS** `jetsam.org.unixnu.bluetooth.bluetool.InactiveHardMemoryLimit` {"minimum": 64, "packed": 64}
- **PASS** `jetsam.org.unixnu.bluetooth.bluetool.spawn` {"j120_pressure_exit": false, "job": "Interactive", "job_pressure_exit": false}
- **PASS** `launchd.program.com.apple.iomfb_fdr_loader` {"expected": ["/usr/bin/IOMFB_FDR_Loader", "--launchd_boot"], "matching_jobs": 1, "packed": ["/usr/bin/IOMFB_FDR_Loader", "--launchd_boot"]}
- **PASS** `launchd.program.org.blu-sharky.adrenoprobed` {"expected": ["/private/var/ngpu/bin/adrenoprobed"], "matching_jobs": 1, "packed": ["/private/var/ngpu/bin/adrenoprobed"]}
- **PASS** `launchd.overlay_program.org.blu-sharky.adrenoprobed` {"addon_executable": "bin/adrenoprobed", "program": ["/private/var/ngpu/bin/adrenoprobed"]}
- **PASS** `launchd.bluetool_provider` ["/System/Library/LaunchDaemons/org.unixnu.bluetooth.bluetool.plist"]

## Cross-version semantic diff

- **PASS** `baseline.android` {"additional command line args": "", "boot header size": "1648", "boot image header version": "1", "boot magic": "ANDROID!", "command line args": "", "kernel load address": "0x00008000", "kernel tags load address": "0x01e00000", "kernel_size": "2170247", "os patch level": "None", "os version": "None", "page size": "4096", "product name": "", "ramdisk load address": "0x01000000", "ramdisk size": "201326592", "recovery dtbo offset": "0x0000000000000000", "recovery dtbo size": "0", "second bootloader load address": "0x00000000", "second bootloader size": "0"}
- **PASS** `baseline.fat` fsck.fat 4.2 (2021-01-31) baseline/ramdisk: 10 files, 79891/97913 clusters
- **PASS** `baseline.payload` {"missing": [], "unapproved": []}
- **PASS** `baseline.data_seed` 5b220d2a15a1b21a945b00fc2513ed4e01f3386e6b58007457548d8d98298bb6
- **PASS** `baseline.trust.addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal` 430b46ea233b9d93928c048a046b25867760784c
- **PASS** `baseline.trust.addons/NativeAdrenoMetal.bundle/libvulkan_freedreno.dylib` 1eeb828b66952126485fcd96e5a772bf9313a4c9
- **PASS** `baseline.trust.audio/BTAudioHALPlugin.driver/BTAudioHALPlugin` f841dfd56a05da8da996e74acf3dd6072dc0da58
- **PASS** `baseline.trust.audio/T970Audio.driver/T970Audio` 52ef2cdac91b14675284ad314efd5d59d042387d
- **PASS** `baseline.trust.bin/adrenoprobed` 11009900fee2780b253d1cfb520a4199d28bc61c
- **PASS** `baseline.trust.bin/elish-rtc-sync` 24cf2d255895d4d89bd000f49aa2d08cfb576d9a
- **PASS** `baseline.trust.bt-bin/BlueTool` 9ff570b595a4332f2f828b3a061977618938ab2b
- **PASS** `baseline.trust.bt-bin/bluetoothd` 069721cfd98fd6b5152386cb4402cd9584bd663f
- **PASS** `baseline.trust.wifi-bin/unixnu-wpa_supplicant` acae41ca723dac370589d5640e1ce29069db8cbb
- **PASS** `baseline.trust.wifi-bin/wifi-prefs-summary` a08fba28076e19620ee29cc04c5e5663b140c693
- **PASS** `baseline.trust.xpc/launchd.plist` 1c4784fd1a156e36ced536de4d794082856169cc
- **PASS** `baseline.image_integrity` 72a1768a3f10c85e38c6a9b2b5af3cc498a893da1f348572a70bc3e72e23914f
- **PASS** `baseline.semantic_diff` {"changes": 62, "sections": ["addon", "adt", "boot_args", "cdhashes", "j120", "launchd"]}

## Semantic changes

### Changed `addon / addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal / bytes`

```json
{
  "after": 25407984,
  "before": 25391296
}
```

### Changed `addon / addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal / sha256`

```json
{
  "after": "c0f73e962d72e4623500e62b8958cb8bcf19636bde7a7747b523b58decda0c37",
  "before": "5a13bee5c99fb5ffd368ea0c95ea4366532a2dd48ca268ebd2f0d26262ab0ab4"
}
```

### Changed `addon / addons/NativeAdrenoMetal.bundle/_CodeSignature/CodeResources / sha256`

```json
{
  "after": "beeff3379b179897e47cd6d0049c0850c953a71713a09b07220d511098bf6d8e",
  "before": "d668cf7c8ba49da7011b4788a81b5b308f24386453437b209e7d62b1306e8836"
}
```

### Changed `addon / addons/NativeAdrenoMetal.bundle/gpu-build.json / bytes`

```json
{
  "after": 644,
  "before": 460
}
```

### Changed `addon / addons/NativeAdrenoMetal.bundle/gpu-build.json / sha256`

```json
{
  "after": "0919b8d8b6dd4a27852ab29f03a239923cbbee99fb1da54e763ad1f3859a0baa",
  "before": "e04d455dc921fa92e2bb1fe2f7b264fb93da278a586aef80afd3182db30828b6"
}
```

### Changed `addon / bin/adrenoprobed / bytes`

```json
{
  "after": 164880,
  "before": 111920
}
```

### Changed `addon / bin/adrenoprobed / sha256`

```json
{
  "after": "27ed5bf3d488e3728ffab9c21989cc72673252eada1bc794898a786444fc5dfd",
  "before": "8abee47dcda1a3f4972a28944b8a7afe69168eb5fcd49aa7c8fda846d5bcd0c2"
}
```

### Changed `addon / daemons/com.apple.jetsamproperties.J120.plist / bytes`

```json
{
  "after": 45147,
  "before": 45142
}
```

### Changed `addon / daemons/com.apple.jetsamproperties.J120.plist / sha256`

```json
{
  "after": "b8e7e3e9876885318a0757e857506961ac41d285abed01cdffef7139d322c933",
  "before": "00e923539d9349c4fd92e521ea9b259ab6230a2a9876816e0cb0d1eb522b0447"
}
```

### Changed `android / ramdisk size`

```json
{
  "after": "197132288",
  "before": "201326592"
}
```

### Changed `binary_markers / NativeAdrenoMetal / BoPublish`

```json
{
  "after": false,
  "before": true
}
```

### Changed `binary_markers / adrenoprobed / /dev/elish_dbg`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / /private/var/tmp/elish-debug.lock`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / CFPropertyListCreateWithData`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / EDBB`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / LoggingSupport`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / clear-migration`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / elish-debug=1`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / force-migration`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / oslog-query`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / oslog-stream`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / pluginkit`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / screenshot`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / screenshot-crop`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / swipe`

```json
{
  "after": true,
  "before": false
}
```

### Changed `binary_markers / adrenoprobed / tap`

```json
{
  "after": true,
  "before": false
}
```

### Changed `boot_args`

```json
{
  "after": "serial=3 kt_fixed_zones=120 armcpu-edge=1 cpufreq=4 cpufreq-cap=3200 pmgr=2 -no_slto_panic offline-mobile-graphics-load=1 offline-legacy-gop=1 offline-legacy-phase=4 offline-legacy-register=1 offline-legacy-unit-scale=2 offline-legacy-pm=1 offline-legacy-validate=1 offline-legacy-transfer=1 offline-legacy-cpu-present=1 touch-hid=1 offline-key-events=1 aks=1 no-lc=1 offline-apfs-load=1 offline-hid-input=1 elish-touch=1 elish-usb-log=0 elish-ufs-fast=1 elish-ufs-root=1 data-persist=2 elish-gui-probe-seconds=0 elish-hil-run=b2da7a000000044a elish-buttons=2 elish-backlight=1 elish-battery=1 elish-hall=1 t970-fsid=1 t970-adsp=2 t970-audio=32 t970-bt=257 t970-wifi=6 t970-wifi-svc=1 t970-sensors=20 elish-haptics=1 pipa-gpu=12 pipa-ddr-vote=1 gpu-addon=1 fb-gpu=1 dpu-scanout=2 vsync=60 memory-outside=1 memory-outside-floor=2836M boot-payload-release=1 smp=1 t970-wifi-ajtrace=1 elish-smb5-icl=1 elish-display-sleep=1 elish-locationd=1 t970-audio-mic=1 elish-debug=1",
  "before": "serial=3 kt_fixed_zones=120 armcpu-edge=1 cpufreq=4 cpufreq-cap=3200 pmgr=2 -no_slto_panic offline-mobile-graphics-load=1 offline-legacy-gop=1 offline-legacy-phase=4 offline-legacy-register=1 offline-legacy-unit-scale=2 offline-legacy-pm=1 offline-legacy-validate=1 offline-legacy-transfer=1 offline-legacy-cpu-present=1 touch-hid=1 offline-key-events=1 aks=1 no-lc=1 offline-apfs-load=1 offline-hid-input=1 elish-touch=1 elish-touch-diag=0 elish-usb-log=1 elish-ufs-fast=1 elish-ufs-root=1 data-persist=2 elish-gui-probe-seconds=300 elish-hil-run=b2da7a0000000004 elish-buttons=2 elish-backlight=1 elish-battery=1 elish-hall=1 t970-fsid=1 t970-adsp=2 t970-audio=32 t970-bt=257 t970-wifi=6 t970-wifi-svc=1 t970-sensors=20 elish-haptics=1 pipa-gpu=12 pipa-ddr-vote=1 gpu-addon=1 fb-gpu=1 dpu-scanout=2 vsync=60 memory-outside=1 memory-outside-floor=0xb1400000 boot-payload-release=1 smp=1 t970-wifi-ajtrace=1 elish-smb5-icl=1 elish-display-sleep=1 elish-locationd=1 t970-audio-mic=1"
}
```

### Changed `boot_configuration / entry`

```json
{
  "after": [
    {
      "args": "serial=3 kt_fixed_zones=120 armcpu-edge=1 cpufreq=4 cpufreq-cap=3200 pmgr=2 -no_slto_panic offline-mobile-graphics-load=1 offline-legacy-gop=1 offline-legacy-phase=4 offline-legacy-register=1 offline-legacy-unit-scale=2 offline-legacy-pm=1 offline-legacy-validate=1 offline-legacy-transfer=1 offline-legacy-cpu-present=1 touch-hid=1 offline-key-events=1 aks=1 no-lc=1 offline-apfs-load=1 offline-hid-input=1 elish-touch=1 elish-usb-log=0 elish-ufs-fast=1 elish-ufs-root=1 data-persist=2 elish-gui-probe-seconds=0 elish-hil-run=b2da7a000000044a elish-buttons=2 elish-backlight=1 elish-battery=1 elish-hall=1 t970-fsid=1 t970-adsp=2 t970-audio=32 t970-bt=257 t970-wifi=6 t970-wifi-svc=1 t970-sensors=20 elish-haptics=1 pipa-gpu=12 pipa-ddr-vote=1 gpu-addon=1 fb-gpu=1 dpu-scanout=2 vsync=60 memory-outside=1 memory-outside-floor=2836M boot-payload-release=1 smp=1 t970-wifi-ajtrace=1 elish-smb5-icl=1 elish-display-sleep=1 elish-locationd=1 t970-audio-mic=1 elish-debug=1",
      "id": "xnu",
      "initrd": "Payloads/scratch-data.img",
      "path": "Payloads/kernel.macho",
      "title": "UniXNU",
      "type": "xnu"
    },
    {
      "action": "reset",
      "id": "reset",
      "title": "Restart",
      "type": "action"
    },
    {
      "action": "shutdown",
      "id": "shutdown",
      "title": "Power off",
      "type": "action"
    }
  ],
  "before": [
    {
      "args": "serial=3 kt_fixed_zones=120 armcpu-edge=1 cpufreq=4 cpufreq-cap=3200 pmgr=2 -no_slto_panic offline-mobile-graphics-load=1 offline-legacy-gop=1 offline-legacy-phase=4 offline-legacy-register=1 offline-legacy-unit-scale=2 offline-legacy-pm=1 offline-legacy-validate=1 offline-legacy-transfer=1 offline-legacy-cpu-present=1 touch-hid=1 offline-key-events=1 aks=1 no-lc=1 offline-apfs-load=1 offline-hid-input=1 elish-touch=1 elish-touch-diag=0 elish-usb-log=1 elish-ufs-fast=1 elish-ufs-root=1 data-persist=2 elish-gui-probe-seconds=300 elish-hil-run=b2da7a0000000004 elish-buttons=2 elish-backlight=1 elish-battery=1 elish-hall=1 t970-fsid=1 t970-adsp=2 t970-audio=32 t970-bt=257 t970-wifi=6 t970-wifi-svc=1 t970-sensors=20 elish-haptics=1 pipa-gpu=12 pipa-ddr-vote=1 gpu-addon=1 fb-gpu=1 dpu-scanout=2 vsync=60 memory-outside=1 memory-outside-floor=0xb1400000 boot-payload-release=1 smp=1 t970-wifi-ajtrace=1 elish-smb5-icl=1 elish-display-sleep=1 elish-locationd=1 t970-audio-mic=1",
      "id": "xnu",
      "initrd": "Payloads/scratch-data.img",
      "path": "Payloads/kernel.macho",
      "title": "UniXNU",
      "type": "xnu"
    },
    {
      "action": "reset",
      "id": "reset",
      "title": "Restart",
      "type": "action"
    },
    {
      "action": "shutdown",
      "id": "shutdown",
      "title": "Power off",
      "type": "action"
    }
  ]
}
```

### Added `boot_tokens / elish-debug`

```json
{
  "after": "elish-debug=1"
}
```

### Changed `boot_tokens / elish-gui-probe-seconds`

```json
{
  "after": "elish-gui-probe-seconds=0",
  "before": "elish-gui-probe-seconds=300"
}
```

### Changed `boot_tokens / elish-hil-run`

```json
{
  "after": "elish-hil-run=b2da7a000000044a",
  "before": "elish-hil-run=b2da7a0000000004"
}
```

### Removed `boot_tokens / elish-touch-diag`

```json
{
  "before": "elish-touch-diag=0"
}
```

### Changed `boot_tokens / elish-usb-log`

```json
{
  "after": "elish-usb-log=0",
  "before": "elish-usb-log=1"
}
```

### Changed `boot_tokens / memory-outside-floor`

```json
{
  "after": "memory-outside-floor=2836M",
  "before": "memory-outside-floor=0xb1400000"
}
```

### Changed `cdhashes / addons/NativeAdrenoMetal.bundle/NativeAdrenoMetal`

```json
{
  "after": "545b329ed32024eff29a8e6324d063c6958ec194",
  "before": "430b46ea233b9d93928c048a046b25867760784c"
}
```

### Changed `cdhashes / bin/adrenoprobed`

```json
{
  "after": "310966096c2df8beeb4e1008efec5dbf94d1672e",
  "before": "11009900fee2780b253d1cfb520a4199d28bc61c"
}
```

### Changed `j120 / Version4 / Daemon / Override / com.apple.SpringBoard / ActiveSoftMemoryLimit`

```json
{
  "after": 768,
  "before": 415
}
```

### Changed `j120 / Version4 / Daemon / Override / com.apple.SpringBoard / InactiveSoftMemoryLimit`

```json
{
  "after": 512,
  "before": 320
}
```

### Changed `j120 / Version4 / Extension / Override / com.apple.posterkit.provider / ActiveSoftMemoryLimit`

```json
{
  "after": 256,
  "before": 15
}
```

### Changed `j120 / Version4 / Extension / Override / com.apple.posterkit.provider / InactiveHardMemoryLimit`

```json
{
  "after": 256,
  "before": 15
}
```

### Changed `j120 / Version4 / SystemApp / Override / com.apple.chrono.WidgetRenderer-Default / ActiveSoftMemoryLimit`

```json
{
  "after": 384,
  "before": 98
}
```

### Changed `j120 / Version4 / SystemApp / Override / com.apple.chrono.WidgetRenderer-Default / InactiveSoftMemoryLimit`

```json
{
  "after": 256,
  "before": 45
}
```

### Changed `j120 / Version4 / SystemXPCService / Override / com.apple.MapKit.SnapshotService / ActiveSoftMemoryLimit`

```json
{
  "after": 384,
  "before": 200
}
```

### Changed `j120 / Version4 / SystemXPCService / Override / com.apple.MapKit.SnapshotService / InactiveHardMemoryLimit`

```json
{
  "after": 384,
  "before": 14
}
```

### Changed `j120 / Version4 / XPCService / Override / com.apple.springboard.SBRendererService / ActiveSoftMemoryLimit`

```json
{
  "after": 512,
  "before": 300
}
```

### Changed `j120 / Version4 / XPCService / Override / com.apple.springboard.SBRendererService / InactiveHardMemoryLimit`

```json
{
  "after": 256,
  "before": 16
}
```

### Changed `j120_overrides / com.apple.SpringBoard / ActiveSoftMemoryLimit`

```json
{
  "after": 768,
  "before": 415
}
```

### Changed `j120_overrides / com.apple.SpringBoard / InactiveSoftMemoryLimit`

```json
{
  "after": 512,
  "before": 320
}
```

### Changed `kernel_functions / bo_publish_selector_19 / sha256`

```json
{
  "after": "647509a53b53ffb102745a5e64bda6b95a415a0bb3189d9062933b8448191ec3",
  "before": "1253be9a26605a25558aeeb918aba84f739f31bd19912cf3187a4724f7f78860"
}
```

### Changed `kernel_functions / launchd_mount_order / sha256`

```json
{
  "after": "f8444574502e27926c2ebbd65d2e00625531c9aece9aaf94ab5cb249c74d9bb8",
  "before": "03434a34a4d13eb2b36d9c2a020c704780555ded752941d4ebe235471f2a016f"
}
```

### Changed `kernel_functions / mounts_prepared / sha256`

```json
{
  "after": "efe8472ed0825d01e0c14bc85b2b801a15d0e9d7298794de9b4d01e1a0f3d5f3",
  "before": "8b57f3b587d17c0944e6716c872dd7d7b9517e2b17116cded399c7ae83f3df61"
}
```

### Changed `kernel_functions / ufs_persist_uses_guard / sha256`

```json
{
  "after": "014e91e6448416a4e26c07d1d59adbdabe5023d533a4e46d1c7cb3c3803b6e7a",
  "before": "571e598ebfd97352367b77e7dccddb1381f07c0fde5c542a2cec744aee72a134"
}
```

### Changed `kernel_functions / union_readonly / sha256`

```json
{
  "after": "977b516f07c2195b9f2e5a9b9c11fb8d354de1b674ade736cd98d152ed28d680",
  "before": "afb5d692e1d5389e5e6f003d7ac0c6592c1b4f06e5bc43dbc7aa79472db60593"
}
```

### Changed `kernel_functions / wifi_op12_tkip_and_wpa1 / sha256`

```json
{
  "after": "820e7de1b74d998bfb27fe7fa43ab853afd2bb219791a95988babdc92fb6ae01",
  "before": "d10a8082affec1cad6d6912e736641207b8be99b2783626a768cbac8ea532f75"
}
```

### Removed `owner_trust / cdhashes / 11009900fee2780b253d1cfb520a4199d28bc61c`

```json
{
  "before": true
}
```

### Added `owner_trust / cdhashes / 310966096c2df8beeb4e1008efec5dbf94d1672e`

```json
{
  "after": true
}
```

### Removed `owner_trust / cdhashes / 430b46ea233b9d93928c048a046b25867760784c`

```json
{
  "before": true
}
```

### Added `owner_trust / cdhashes / 545b329ed32024eff29a8e6324d063c6958ec194`

```json
{
  "after": true
}
```

### Changed `owner_trust / modules`

```json
{
  "after": [
    "323e463b4ad04596e0d490ecac603caa9b6eed524a0fc0d21ff0656d681874b7",
    "da88460e6e513438d5307e5c526f76497a74754476a24da29f239f0c90120fc2",
    "d121ba89167e03aafd00fa687c30cd8ebc4ccafd10c1408adb2ba3de12403651",
    "5af3e34331fd47c3950351cfdaaed42b169c9bad9d79f020586e0cfcc424d7ce",
    "9ac0e0ea2bbcfc1a6a21060093a9479fa8ccc4a2a4a20ae9689830c55c844b94",
    "e0646756a1f6e4fb46587f88e1a73a449cb58fbf6f57926e1f448fba562cb1e6",
    "b06f960e3994f2e56f36ad39685fd5ff975474143cd317184a27809bf24b0025"
  ],
  "before": [
    "323e463b4ad04596e0d490ecac603caa9b6eed524a0fc0d21ff0656d681874b7",
    "da88460e6e513438d5307e5c526f76497a74754476a24da29f239f0c90120fc2",
    "d121ba89167e03aafd00fa687c30cd8ebc4ccafd10c1408adb2ba3de12403651",
    "5af3e34331fd47c3950351cfdaaed42b169c9bad9d79f020586e0cfcc424d7ce",
    "afda3eb43e352e1480d10e82bacee3f5eed6cbfef37d292fe5e8a61bbdc14d66",
    "e0646756a1f6e4fb46587f88e1a73a449cb58fbf6f57926e1f448fba562cb1e6",
    "b06f960e3994f2e56f36ad39685fd5ff975474143cd317184a27809bf24b0025"
  ]
}
```

### Changed `payload_hashes / Payloads/kernel.macho`

```json
{
  "after": "8f31aeb927302245dba82e19842da9b8f33709df6a96d8e339e0795e182cabfd",
  "before": "3cdd2724a11c88787e7858f193f8b2b8abc7e7a5c4aaeb84ce325533d8b5bb09"
}
```

### Changed `payload_hashes / Payloads/kernel.macho.gpuaddon`

```json
{
  "after": "27c5ece1854d8078b8dd6af2397a2999fcda9d5e632a51eed7ca68acaa063d04",
  "before": "04ad7fa0822b1e3207828c382e0d640a638a12637b646dad8022a2f8def2503d"
}
```

### Changed `payload_hashes / Payloads/kernel.macho.trustcache`

```json
{
  "after": "40d66dca8973cd537e4d04c4b32544ea05ce2c3f2d43d6ba8a307af15890adc4",
  "before": "9e621d6f77ccfd5063887ef8cca8f4d496411e71f9be39675a3320f4e530c170"
}
```

