#!/usr/bin/env python3
"""Generate build_v83_iauth_kernel.py from proven build_v81_pen3.py.
Expands kernel Apple ID sandbox + DYLD injection hooks for FULL tiann/iauth v0.6.0:
- kern_exec.c: full AuthCompat.plist + Elish target whitelist, log idroid-* daemon exec
- mac_vfs.c: exempt idroid-anisetted / idroid-nacd / idroid-fairplayd / idroid-auth-selftest;
             allow auth-compat.log, idroid_sinf_*, /private/var/hakios_sapd/idroid-auth/*
- mac_socket.c: allow loopback 127.0.0.1 ports 6969 (anisetted), 19836 (nacd), 6968 (fairplayd)
Keeps ALL v81-pen3 stylus, CLPC/DCVS, GPU, Audio, and Anti-Cheat invariants 100% untouched.
"""
from pathlib import Path

SRC = Path('/mnt/c/Users/he/.config/alma/scratch/UniXNU-elish/scripts/wsl/elish-v81-pen-recipes/build_v81_pen3.py')
DST = Path('/mnt/c/Users/he/.gemini/antigravity-cli/brain/64877d48-a6ac-4afa-bae0-a7f5d08b750f/scratch/build_v83_iauth_kernel.py')

txt = SRC.read_text(encoding='utf-8').replace('\r\n', '\n')


def rep(old: str, new: str, label: str):
    global txt
    cnt = txt.count(old)
    assert cnt == 1, f'Anchor mismatch ({cnt}) for {label}'
    txt = txt.replace(old, new, 1)


# 0. Isolated workdir
rep(
    "WORK = Path('/tmp/elish-v81-pen-build')",
    "WORK = Path('/tmp/elish-v83-iauth-build')",
    'workdir',
)

# 1. kern_exec.c: full AuthCompat.plist + Elish target whitelist
rep(
    r"""    '\tstatic const char *const k_targets[] = {\n'
    '\t\t"akd", "accountsd", "appleaccountd", "Preferences",\n'
    '\t\t"AuthKitUIService", "cdpd", "cloudd", "bird", "apsd",\n'
    '\t\t"ind", "familycircled", "AppStore", "appstored",\n'
    '\t\t"amsaccountsd", "amsengagementd", "AMSUIAuthenticationViewService",\n'
    '\t\t"AMSEngagementViewService", "StoreKitUIService", "StoreKitUISceneService",\n'
    '\t\t"itunesstored", "storekitd", "jetpackassetd",\n'
    '\t\t"com.apple.sbd", "ProtectedCloudKeySyncing", "absd",\n'
    '\t\t"followupd", "appleidsetupd",\n'
    '\t\t"Weather", "weatherd", "WeatherWidget", "WeatherPoster",\n'
    '\t};\n'""",
    r"""    '\tstatic const char *const k_targets[] = {\n'
    '\t\t"akd", "accountsd", "appleaccountd", "Preferences",\n'
    '\t\t"AuthKitUIService", "cdpd", "cloudd", "bird", "apsd",\n'
    '\t\t"ind", "familycircled", "identityservicesd", "mobileactivationd",\n'
    '\t\t"AppStore", "appstored", "installd",\n'
    '\t\t"amsaccountsd", "amsengagementd", "AMSUIAuthenticationViewService",\n'
    '\t\t"AMSEngagementViewService", "StoreKitUIService", "StoreKitUISceneService",\n'
    '\t\t"itunesstored", "storekitd", "jetpackassetd",\n'
    '\t\t"Stocks", "Music", "MobileStore", "Setup", "PurpleBuddy",\n'
    '\t\t"com.apple.sbd", "ProtectedCloudKeySyncing", "absd",\n'
    '\t\t"followupd", "appleidsetupd",\n'
    '\t\t"Weather", "weatherd", "WeatherWidget", "WeatherPoster",\n'
    '\t\t"idroid-auth-selftest",\n'
    '\t};\n'""",
    'kern_exec k_targets',
)

rep(
    r"""    '\t\tif (imgp->ip_strings != NULL && strnstr(imgp->ip_strings, "redwood_anisetted", 256) != NULL) {\n'
    '\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\telish_ramoops_log("[elish-appleid] exec redwood_anisetted ok");\n'
    '\t\t}\n'""",
    r"""    '\t\tif (imgp->ip_strings != NULL &&\n'
    '\t\t    (strnstr(imgp->ip_strings, "idroid-anisetted", 256) != NULL ||\n'
    '\t\t     strnstr(imgp->ip_strings, "idroid-nacd", 256) != NULL ||\n'
    '\t\t     strnstr(imgp->ip_strings, "idroid-fairplayd", 256) != NULL)) {\n'
    '\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\tchar dmsg[128];\n'
    '\t\t\tsnprintf(dmsg, sizeof(dmsg), "[elish-iauth] exec %.80s ok", imgp->ip_strings);\n'
    '\t\t\telish_ramoops_log(dmsg);\n'
    '\t\t}\n'""",
    'kern_exec idroid daemon log',
)

# 2. mac_vfs.c: exempt all 4 idroid-* binaries + allow auth-compat.log / idroid-auth/* / idroid_sinf_*
rep(
    "    '\tif (strcmp(path, \"/private/var/ngpu/bin/redwood_anisetted\") == 0) {\\n'\n"
    "    '\t\treturn 1;\\n'\n"
    "    '\t}',",
    "    '\tif (strcmp(path, \"/private/var/ngpu/bin/idroid-anisetted\") == 0 ||\\n'\n"
    "    '\t    strcmp(path, \"/private/var/ngpu/bin/idroid-nacd\") == 0 ||\\n'\n"
    "    '\t    strcmp(path, \"/private/var/ngpu/bin/idroid-fairplayd\") == 0 ||\\n'\n"
    "    '\t    strcmp(path, \"/private/var/ngpu/bin/idroid-auth-selftest\") == 0) {\\n'\n"
    "    '\t\treturn 1;\\n'\n"
    "    '\t}',",
    'mac_vfs exempt idroid daemons',
)

rep(
    r"""    '\t\t\t    (strcmp(vpath, "/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/ngpu/addons/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-appleid.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish_storefront.txt") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-anisette-url.txt") == 0)) {\n'
    '\t\t\t\tstatic int sb_open_log = 0;\n'""",
    r"""    '\t\t\t    (strcmp(vpath, "/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/ngpu/addons/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log.1") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-selftest.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-appleid.log") == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/tmp/idroid_sinf_", 29) == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/hakios_sapd/idroid-auth", 36) == 0)) {\n'
    '\t\t\t\tstatic int sb_open_log = 0;\n'""",
    'mac_vfs allow iauth open',
)

rep(
    r"""    '\t\tif (elish_appleid_is_target_name(pname) &&\n'
    '\t\t    (strcmp(cnp->cn_nameptr, "elish-appleid.log") == 0 ||\n'
    '\t\t     strcmp(cnp->cn_nameptr, "elish_storefront.txt") == 0)) {\n'
    '\t\t\tchar dpath[64];\n'
    '\t\t\tint dlen = sizeof(dpath);\n'
    '\t\t\tif (vn_getpath(dvp, dpath, &dlen) == 0 && strcmp(dpath, "/private/var/tmp") == 0) {\n'
    '\t\t\t\terror = 0;\n'
    '\t\t\t}\n'
    '\t\t}\n'""",
    r"""    '\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\tchar dpath[128];\n'
    '\t\t\tint dlen = sizeof(dpath);\n'
    '\t\t\tif (vn_getpath(dvp, dpath, &dlen) == 0) {\n'
    '\t\t\t\tif (strcmp(dpath, "/private/var/tmp") == 0 &&\n'
    '\t\t\t\t    (strcmp(cnp->cn_nameptr, "auth-compat.log") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "auth-compat.log.1") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "auth-selftest.log") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "elish-appleid.log") == 0 ||\n'
    '\t\t\t\t     strncmp(cnp->cn_nameptr, "idroid_sinf_", 12) == 0)) {\n'
    '\t\t\t\t\terror = 0;\n'
    '\t\t\t\t} else if (strcmp(dpath, "/private/var/hakios_sapd/idroid-auth") == 0 &&\n'
    '\t\t\t\t    (strcmp(cnp->cn_nameptr, "storefront.txt") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "identity.json") == 0 ||\n'
    '\t\t\t\t     strcmp(cnp->cn_nameptr, "auth_native_mode.txt") == 0)) {\n'
    '\t\t\t\t\terror = 0;\n'
    '\t\t\t\t}\n'
    '\t\t\t}\n'
    '\t\t}\n'""",
    'mac_vfs allow iauth create',
)

rep(
    r"""    '\t\t\t    (strcmp(vpath, "/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/ngpu/addons/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-appleid.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish_storefront.txt") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-anisette-url.txt") == 0)) {\n'
    '\t\t\t\terror = 0;\n'""",
    r"""    '\t\t\t    (strcmp(vpath, "/System/Library/Extensions/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/ngpu/addons/ElishAppleID.bundle/libelish_appleid.dylib") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-compat.log.1") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/auth-selftest.log") == 0 ||\n'
    '\t\t\t     strcmp(vpath, "/private/var/tmp/elish-appleid.log") == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/tmp/idroid_sinf_", 29) == 0 ||\n'
    '\t\t\t     strncmp(vpath, "/private/var/hakios_sapd/idroid-auth", 36) == 0)) {\n'
    '\t\t\t\terror = 0;\n'""",
    'mac_vfs allow iauth stat',
)

# 3. mac_socket.c: allow loopback ports 6969, 19836, 6968
rep(
    r"""    '\t\tif (sin->sin_addr.s_addr == htonl(INADDR_LOOPBACK) && sin->sin_port == htons(6969)) {\n'
    '\t\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\t\tstatic int sb_conn_log = 0;\n'
    '\t\t\t\tif (sb_conn_log++ < 16) {\n'
    '\t\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\t\tchar smsg[128];\n'
    '\t\t\t\t\tsnprintf(smsg, sizeof(smsg), "[elish-appleid-sb] allow connect %s -> 127.0.0.1:6969 (err=%d)", pname, error);\n'""",
    r"""    '\t\tif (sin->sin_addr.s_addr == htonl(INADDR_LOOPBACK) &&\n'
    '\t\t    (sin->sin_port == htons(6969) || sin->sin_port == htons(19836) || sin->sin_port == htons(6968))) {\n'
    '\t\t\textern bool elish_appleid_is_target_name(const char *name);\n'
    '\t\t\tchar pname[2 * MAXCOMLEN + 1] = {};\n'
    '\t\t\tproc_selfname(pname, sizeof(pname));\n'
    '\t\t\tif (elish_appleid_is_target_name(pname)) {\n'
    '\t\t\t\tstatic int sb_conn_log = 0;\n'
    '\t\t\t\tif (sb_conn_log++ < 24) {\n'
    '\t\t\t\t\textern void elish_ramoops_log(const char *);\n'
    '\t\t\t\t\tchar smsg[128];\n'
    '\t\t\t\t\tsnprintf(smsg, sizeof(smsg), "[elish-iauth-sb] allow connect %s -> 127.0.0.1:%u (err=%d)", pname, ntohs(sin->sin_port), error);\n'""",
    'mac_socket allow iauth ports',
)

# 3b. kern_exit.c: log exit status & OS_REASON for idroid-* daemons (catches Jetsam/CS_KILL immediately)
rep(
    "    '\tif (strncmp(p->p_comm, \"redwood\", 7) == 0) {\\n'",
    "    '\tif (strncmp(p->p_comm, \"idroid-\", 7) == 0) {\\n'",
    'kern_exit log idroid exit',
)

# 4. NovatekNT36523 v83-pen4: deferred p==0 buffer (ZERO end-of-stroke hover tail + ZERO mid-stroke break)
rep(
    "    'constexpr uint64_t kPenGlitchGraceMs = 52ULL;\\n'\n"
    "    'constexpr uint32_t kPenLiftJumpRaw = 4800u;',",
    "    'constexpr uint64_t kPenGlitchGraceMs = 52ULL;\\n'\n"
    "    'constexpr uint32_t kPenLiftJumpRaw = 1800u;\\n'\n"
    "    'constexpr uint32_t kPenDropBufCap = 16u;\\n'\n"
    "    'struct PenDropPt { uint32_t px; uint32_t py; int8_t tx; int8_t ty; bool btn1; bool btn2; };',",
    'pen4 constants and PenDropPt',
)

rep(
    "    'thread_call_t gPenReleaseCall;\\n'\n"
    "    'bool gPenIdLogged;',",
    "    'thread_call_t gPenReleaseCall;\\n'\n"
    "    'PenDropPt gPenDropBuf[kPenDropBufCap];\\n'\n"
    "    'uint32_t gPenDropBufCount;\\n'\n"
    "    'bool gPenIdLogged;',",
    'pen4 drop buffer globals',
)

rep(
    "    gPenFfDropFrames = 0;\n"
    "    gPenP0DropFrames = 0;\n"
    "    if (!gPenActive) {",
    "    gPenFfDropFrames = 0;\n"
    "    gPenP0DropFrames = 0;\n"
    "    gPenDropBufCount = 0;\n"
    "    if (!gPenActive) {",
    'pen4 reset drop buf in release',
)

rep(
    "    if (gPenPendingFf && gPenActive) {\n"
    "        const uint64_t ms = gPenFfDropStartTick ? elapsedMsSince(gPenFfDropStartTick, readCntfrq()) : 0ULL;\n"
    "        ++gPenLiftsFf;\n"
    "        if (gPenDropLogCount < 40u) {\n"
    "            char b[160];\n"
    "            snprintf(b, sizeof(b),\n"
    "                \"[elish-pen-drop] lift=ff frames=%u ms=%llu (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)\",\n"
    "                gPenFfDropFrames, static_cast<unsigned long long>(ms),\n"
    "                gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);\n"
    "            elish_ramoops_log(b);\n"
    "            ++gPenDropLogCount;\n"
    "        }\n"
    "        sendPenReleaseLocked();\n"
    "    }",
    "    if ((gPenPendingFf || gPenInP0Drop) && gPenActive) {\n"
    "        const bool wasFf = gPenPendingFf;\n"
    "        const uint64_t t0 = wasFf ? gPenFfDropStartTick : gPenP0DropStartTick;\n"
    "        const uint64_t ms = t0 ? elapsedMsSince(t0, readCntfrq()) : 0ULL;\n"
    "        if (wasFf) ++gPenLiftsFf; else ++gPenLiftsP0;\n"
    "        if (gPenDropLogCount < 40u) {\n"
    "            char b[160];\n"
    "            snprintf(b, sizeof(b),\n"
    "                \"[elish-pen-drop] lift=%s_tmr frames=%u ms=%llu buf=%u (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)\",\n"
    "                wasFf ? \"ff\" : \"p0\", wasFf ? gPenFfDropFrames : gPenP0DropFrames,\n"
    "                static_cast<unsigned long long>(ms), gPenDropBufCount,\n"
    "                gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);\n"
    "            elish_ramoops_log(b);\n"
    "            ++gPenDropLogCount;\n"
    "        }\n"
    "        sendPenReleaseLocked();\n"
    "    }",
    'pen4 timer handles both ff and p0',
)

rep(
    "    if (rawTip) {\n"
    "        if (gPenInP0Drop) {\n"
    "            if (jumpDist > kPenLiftJumpRaw) {\n"
    "                // Moved to a new letter during p0 grace: lift cleanly at old point first\n"
    "                sendPenReleaseLocked();\n"
    "            } else {\n"
    "                const uint64_t ms = gPenP0DropStartTick ? elapsedMsSince(gPenP0DropStartTick, readCntfrq()) : 0ULL;\n"
    "                ++gPenBridgedP0;\n"
    "                if (ms > gPenMaxBridgeMs) gPenMaxBridgeMs = static_cast<uint32_t>(ms);\n"
    "                if (gPenDropLogCount < 40u) {\n"
    "                    char b[160];\n"
    "                    snprintf(b, sizeof(b),\n"
    "                        \"[elish-pen-drop] bridged=p0 frames=%u ms=%llu tx=%d ty=%d p=%u (p0=%u ff=%u)\",\n"
    "                        gPenP0DropFrames, static_cast<unsigned long long>(ms), tx, ty, press,\n"
    "                        gPenBridgedP0, gPenBridgedFf);\n"
    "                    elish_ramoops_log(b);\n"
    "                    ++gPenDropLogCount;\n"
    "                }\n"
    "            }\n"
    "            gPenInP0Drop = false;\n"
    "            gPenP0DropFrames = 0;\n"
    "        }\n"
    "        gLastTipPx = px;\n"
    "        gLastTipPy = py;\n"
    "        gLastPenPress = press;\n"
    "        gPenTipDown = true;\n"
    "    } else if (gPenTipDown) {\n"
    "        // Transient p==0 while tip was down: hold tip=1 up to 48 ms unless pen jumped away (>~40px)\n"
    "        if (!gPenInP0Drop) {\n"
    "            gPenInP0Drop = true;\n"
    "            gPenP0DropStartTick = readCntpct();\n"
    "            gPenP0DropFrames = 1;\n"
    "        } else {\n"
    "            ++gPenP0DropFrames;\n"
    "        }\n"
    "        const uint64_t ms = elapsedMsSince(gPenP0DropStartTick, readCntfrq());\n"
    "        if (ms < kPenGlitchGraceMs && jumpDist <= kPenLiftJumpRaw) {\n"
    "            tip = true;\n"
    "            outPress = gLastPenPress ? gLastPenPress : 512u;\n"
    "        } else {\n"
    "            ++gPenLiftsP0;\n"
    "            if (gPenDropLogCount < 40u) {\n"
    "                char b[160];\n"
    "                snprintf(b, sizeof(b),\n"
    "                    \"[elish-pen-drop] lift=p0 frames=%u ms=%llu jmp=%u tx=%d ty=%d (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)\",\n"
    "                    gPenP0DropFrames, static_cast<unsigned long long>(ms), jumpDist, tx, ty,\n"
    "                    gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);\n"
    "                elish_ramoops_log(b);\n"
    "                ++gPenDropLogCount;\n"
    "            }\n"
    "            gPenInP0Drop = false;\n"
    "            gPenP0DropFrames = 0;\n"
    "            gPenTipDown = false;\n"
    "            tip = false;\n"
    "            outPress = 0;\n"
    "        }\n"
    "    }",
    "    if (rawTip) {\n"
    "        if (gPenInP0Drop) {\n"
    "            if (gPenReleaseCall) thread_call_cancel(gPenReleaseCall);\n"
    "            const uint64_t ms = gPenP0DropStartTick ? elapsedMsSince(gPenP0DropStartTick, readCntfrq()) : 0ULL;\n"
    "            if (jumpDist > kPenLiftJumpRaw || ms >= kPenGlitchGraceMs) {\n"
    "                // Real lift + new stroke: discard hover tail and lift cleanly at exact last touch point\n"
    "                sendPenReleaseLocked();\n"
    "            } else {\n"
    "                // Confirmed mid-stroke WGP dropout: replay smooth buffered trajectory before current tip\n"
    "                ++gPenBridgedP0;\n"
    "                if (ms > gPenMaxBridgeMs) gPenMaxBridgeMs = static_cast<uint32_t>(ms);\n"
    "                const uint32_t nbuf = gPenDropBufCount;\n"
    "                uint32_t prevX = gLastTipPx;\n"
    "                uint32_t prevY = gLastTipPy;\n"
    "                const uint32_t p0 = gLastPenPress ? gLastPenPress : press;\n"
    "                for (uint32_t bi = 0; bi < nbuf; ++bi) {\n"
    "                    const PenDropPt &pt = gPenDropBuf[bi];\n"
    "                    const uint32_t step = (pt.px > prevX ? pt.px - prevX : prevX - pt.px) +\n"
    "                                          (pt.py > prevY ? pt.py - prevY : prevY - pt.py);\n"
    "                    if (step > 600u) continue;\n"
    "                    prevX = pt.px;\n"
    "                    prevY = pt.py;\n"
    "                    const uint32_t bhx = (pt.px * 32767u) / (kPenMaxX - 1u);\n"
    "                    const uint32_t bhy = (pt.py * 32767u) / (kPenMaxY - 1u);\n"
    "                    const uint32_t bhxC = bhx > 32767u ? 32767u : bhx;\n"
    "                    const uint32_t bhyC = bhy > 32767u ? 32767u : bhy;\n"
    "                    const uint32_t ip = (p0 * (nbuf - bi) + press * (bi + 1u)) / (nbuf + 1u);\n"
    "                    const uint64_t bpacked =\n"
    "                        static_cast<uint64_t>(bhxC & 0x7fffu) |\n"
    "                        (static_cast<uint64_t>(bhyC & 0x7fffu) << 15) |\n"
    "                        (static_cast<uint64_t>((ip > 4095u ? 4095u : ip) & 0xfffu) << 30) |\n"
    "                        (static_cast<uint64_t>(static_cast<uint32_t>(static_cast<int>(pt.tx)) & 0x7fu) << 42) |\n"
    "                        (static_cast<uint64_t>(static_cast<uint32_t>(static_cast<int>(pt.ty)) & 0x7fu) << 49) |\n"
    "                        (1ULL << 56) |\n"
    "                        (pt.btn1 ? (1ULL << 57) : 0ULL) |\n"
    "                        (1ULL << 58) |\n"
    "                        (pt.btn2 ? (1ULL << 59) : 0ULL);\n"
    "                    elishPenPublish(bpacked);\n"
    "                }\n"
    "                if (gPenDropLogCount < 40u) {\n"
    "                    char b[160];\n"
    "                    snprintf(b, sizeof(b),\n"
    "                        \"[elish-pen-drop] bridged=p0 frames=%u buf=%u ms=%llu tx=%d ty=%d p=%u (p0=%u ff=%u)\",\n"
    "                        gPenP0DropFrames, nbuf, static_cast<unsigned long long>(ms), tx, ty, press,\n"
    "                        gPenBridgedP0, gPenBridgedFf);\n"
    "                    elish_ramoops_log(b);\n"
    "                    ++gPenDropLogCount;\n"
    "                }\n"
    "            }\n"
    "            gPenInP0Drop = false;\n"
    "            gPenP0DropFrames = 0;\n"
    "            gPenDropBufCount = 0;\n"
    "        }\n"
    "        gLastTipPx = px;\n"
    "        gLastTipPy = py;\n"
    "        gLastPenPress = press;\n"
    "        gPenTipDown = true;\n"
    "    } else if (gPenTipDown) {\n"
    "        // Deferred p==0 grace: NEVER publish unconfirmed hover coords as tip=1 (eliminates end-of-stroke tails!)\n"
    "        if (!gPenInP0Drop) {\n"
    "            gPenInP0Drop = true;\n"
    "            gPenP0DropStartTick = readCntpct();\n"
    "            gPenP0DropFrames = 1;\n"
    "            gPenDropBufCount = 0;\n"
    "            if (gPenReleaseCall) {\n"
    "                uint64_t deadline = 0;\n"
    "                clock_interval_to_deadline(static_cast<uint32_t>(kPenGlitchGraceMs), NSEC_PER_MSEC, &deadline);\n"
    "                thread_call_enter_delayed(gPenReleaseCall, deadline);\n"
    "            }\n"
    "        } else {\n"
    "            ++gPenP0DropFrames;\n"
    "        }\n"
    "        const uint64_t ms = elapsedMsSince(gPenP0DropStartTick, readCntfrq());\n"
    "        if (ms < kPenGlitchGraceMs && jumpDist <= kPenLiftJumpRaw) {\n"
    "            if (gPenDropBufCount < kPenDropBufCap) {\n"
    "                gPenDropBuf[gPenDropBufCount++] = PenDropPt{px, py, static_cast<int8_t>(tx), static_cast<int8_t>(ty), btn1, btn2};\n"
    "            }\n"
    "            return true;\n"
    "        } else {\n"
    "            if (gPenReleaseCall) thread_call_cancel(gPenReleaseCall);\n"
    "            ++gPenLiftsP0;\n"
    "            if (gPenDropLogCount < 40u) {\n"
    "                char b[160];\n"
    "                snprintf(b, sizeof(b),\n"
    "                    \"[elish-pen-drop] lift=p0 frames=%u buf=%u ms=%llu jmp=%u tx=%d ty=%d (bridged p0=%u ff=%u lifts p0=%u ff=%u max_ms=%u)\",\n"
    "                    gPenP0DropFrames, gPenDropBufCount, static_cast<unsigned long long>(ms), jumpDist, tx, ty,\n"
    "                    gPenBridgedP0, gPenBridgedFf, gPenLiftsP0, gPenLiftsFf, gPenMaxBridgeMs);\n"
    "                elish_ramoops_log(b);\n"
    "                ++gPenDropLogCount;\n"
    "            }\n"
    "            // Emit clean tip-up at the EXACT last physical touch point (discard hover tail!)\n"
    "            const uint64_t liftBase =\n"
    "                static_cast<uint64_t>(gLastPenX & 0x7fffu) |\n"
    "                (static_cast<uint64_t>(gLastPenY & 0x7fffu) << 15);\n"
    "            elishPenPublish(liftBase | (1ULL << 58));\n"
    "            gPenInP0Drop = false;\n"
    "            gPenP0DropFrames = 0;\n"
    "            gPenDropBufCount = 0;\n"
    "            gPenTipDown = false;\n"
    "            if (dist == 0u) {\n"
    "                elishPenPublish(liftBase);\n"
    "                gPenActive = false;\n"
    "                return true;\n"
    "            }\n"
    "            tip = false;\n"
    "            outPress = 0;\n"
    "        }\n"
    "    }",
    'pen4 deferred p0 buffer zero-tail',
)

# 5. Output paths: emit kbase directly from v81-pen3-debug-hil.img
rep(
    "src_hil = REPO / '.local/images/elish-clpc-v80-rc2/elish-clpc-v80-rc2-debug-hil.img'\n"
    "src_nodog = REPO / '.local/images/elish-clpc-v80-rc2/elish-clpc-v80-rc2-nodog.img'\n"
    "out_hil = REPO / '.local/images/elish-clpc-v81-pen3/elish-clpc-v81-pen3-debug-hil.img'\n"
    "out_nodog = REPO / '.local/images/elish-clpc-v81-pen3/elish-clpc-v81-pen3-nodog.img'\n"
    "sha_hil = repack_image(src_hil, out_hil)\n"
    "sha_nodog = repack_image(src_nodog, out_nodog)\n"
    "print(f'PACKED_V81_PEN3_HIL={out_hil} sha256={sha_hil}')\n"
    "print(f'PACKED_V81_PEN3_NODOG={out_nodog} sha256={sha_nodog}')",
    "src_hil = REPO / '.local/images/elish-clpc-v81-pen3/elish-clpc-v81-pen3-debug-hil.img'\n"
    "out_hil = REPO / '.local/images/elish-clpc-v83-iauth-kbase/elish-clpc-v83-iauth-kbase-debug-hil.img'\n"
    "sha_hil = repack_image(src_hil, out_hil)\n"
    "print(f'PACKED_V83_IAUTH_KBASE_HIL={out_hil} sha256={sha_hil}')",
    'output paths',
)

DST.write_text(txt, encoding='utf-8')
print(f'WROTE {DST} ({len(txt)} bytes)')
