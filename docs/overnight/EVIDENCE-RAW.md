# 关键证据逐字摘录（raw）

> **抢救版。** 原始文件在 `.local/dag-bangdream/`（`.gitignore`，正在被清理）。
> 本文件只放**原始行**，不加解释；解释在 `DELIVERY-20261212.md`。
> 判据：`DELIVERY` 里的任何数字，若能在这里找到原始行 → 已验证；找不到 → 未验证。
> 设备 `551038f4`，镜像 `usb-edb25-188m-boot-watchdog-debug-hil.img`（sha256 `643ad5d9…`），`fastboot boot` 软启动。

---

## 0. 镜像启动参数（`R03/args-extracted.txt`，55 token / 908 B）

```
elish-gui-probe-seconds=420      ← 出现 3 次（消费者：ElishUfs.cpp / CpuFreqProbe.cpp）
amfi_allow_any_signature=1       ← 多出（v3 HAL 能被加载的前提）
t970-usb=0                       ← 多出；实测不影响 CDC / 热替换
```
缺失项（逐条对着源码判过）：`t970-mic`、`elish-display-sleep`、`elish-haptics`、`elish-locationd`、`elish-smb5-icl`、`elish-hil-run`。

**寿命窗口（420 s）的证据分级**：
- **一级**：`elish-gui-probe-seconds=420` 在镜像 args 里出现 3 次（上面引文）。消费者是内核 `ElishUfs.cpp` / `CpuFreqProbe.cpp`。
- **二级**：boot1 最后一条 `[c3-gui] t=420`、boot2 `t=417`（来自 `overnight/board.md` 的表格）。**原始 console 已随 `.local` 清理，这两行现在无法复核。**
- ⇒ 结论只能写成"**推断**：GUI 探测窗口同时是寿命上限"，不是已证事实。

---

## 1. 黑屏出帧：`R03/ra8.log`（全文，30×1 s 采样，含活性对照）

```
=== launch game ===
open-app: {"ok": true, "ms": 257, "len": 54, "text": "opened via FBSSystemService(unlock): com.bilibili.star"}
waiting 25s for it to settle...
=== 30 x 1s sampling (delta | log-growth as liveness control) ===
  i     t  dVal  dFmt  dOp   dCal    dFw  logdelta
  - 99 baseline val=278 fmt=276 op=18/13 gr=16 cal=4339 fw=10604 size=573325
  1   102    48    48    0    391   2484       834
  2   102     0     0    0      0      0      1798
  3   102     0     0    0      0      0         0
  4   105    17    17    0    142    791      1014
  5   105     0     0    0      0      0      1639
  6   105     0     0    0      0      0       158
  7   108    49    49    0    391   2435       924
  8   108     0     0    0      0      0       157
  9   108     0     0    0      0      0       526
 10   111    48    48    0    383   2464      1082
 11   111     0     0    0      0      0       476
 12   111     0     0    0      0      0      1876
 13   114    49    49    0    393   2443       928
 14   114     0     0    0      0      0       238
 15   114     0     0    0      0      0      1639
 16   117    48    48    0    480   2535      1085
 17   117     0     0    0      0      0         0
 18   117     0     0    0      0      0      1798
 19   120    48    48    0    423   2459      1213
 20   120     0     0    0      0      0         0
 21   120     0     0    0      0      0      1875
 22   123    49    49    0    434   2437       840
 23   123     0     0    0      0      0       157
 24   123     0     0    0      0      0      1715
 25   126    48    48    0    402   2481      1011
 26   126     0     0    0      0      0         0
 27   126     0     0    0      0      0       236
 28   129    48    48    0    384   2471       906
 29   129     0     0    0      0      0       530
 30   129     0     0    0      0      0        79
validation changed on 10/30 seconds
final: val=730 fmt=728 op=18/13 cal=8162 fw=33604
```

**读法**：`val` 278→730，30 s ⇒ **15.07 fps**（每 3 s 桶 +48/+49）；`op=18/13` 与 `gr=16` **30 s 一动不动**，`cal` +3823；`logdelta` 每桶 834–1213 B ⇒ 日志线程活着（活性对照成立，那次"全零"不作数）。

---

## 2. 桌面滑动：`R03/slide.log`（全文，`t=198` 起 26 s，0.5 s 采样）

```
t=198 val=1917 fmt=1914 direct=1913 cal=None
+  0.5s t=198 dVal=0 dFmt=0 dCal=None
+  1.0s t=198 dVal=0 dFmt=0 dCal=None
+  1.5s t=198 dVal=0 dFmt=0 dCal=None
+  2.0s t=201 dVal=60 dFmt=60 dCal=None
+  2.5s t=201 dVal=0 dFmt=0 dCal=None
+  3.0s t=201 dVal=0 dFmt=0 dCal=None
+  3.5s t=201 dVal=0 dFmt=0 dCal=None
+  4.0s t=201 dVal=0 dFmt=0 dCal=None
+  4.5s t=201 dVal=0 dFmt=0 dCal=None
+  5.0s t=204 dVal=60 dFmt=60 dCal=None
+  5.6s t=204 dVal=0 dFmt=0 dCal=None
+  6.1s t=204 dVal=0 dFmt=0 dCal=None
+  6.6s t=204 dVal=0 dFmt=0 dCal=None
+  7.1s t=204 dVal=0 dFmt=0 dCal=None
+  7.6s t=207 dVal=59 dFmt=0 dCal=None
+  8.1s t=207 dVal=0 dFmt=59 dCal=None
+  8.6s t=207 dVal=0 dFmt=0 dCal=None
+  9.1s t=207 dVal=0 dFmt=0 dCal=None
+  9.6s t=207 dVal=0 dFmt=0 dCal=None
+ 10.1s t=207 dVal=0 dFmt=0 dCal=None
+ 10.6s t=210 dVal=60 dFmt=60 dCal=None
+ 11.1s t=210 dVal=0 dFmt=0 dCal=None
+ 11.6s t=210 dVal=0 dFmt=0 dCal=None
+ 12.1s t=210 dVal=0 dFmt=0 dCal=None
+ 12.6s t=210 dVal=0 dFmt=0 dCal=None
+ 13.1s t=210 dVal=0 dFmt=0 dCal=None
+ 13.6s t=213 dVal=60 dFmt=60 dCal=None
+ 14.1s t=213 dVal=0 dFmt=0 dCal=None
+ 14.6s t=213 dVal=0 dFmt=0 dCal=None
+ 15.1s t=213 dVal=0 dFmt=0 dCal=None
+ 15.6s t=213 dVal=0 dFmt=0 dCal=None
+ 16.1s t=213 dVal=0 dFmt=0 dCal=None
+ 16.7s t=216 dVal=59 dFmt=59 dCal=None
+ 17.2s t=216 dVal=0 dFmt=0 dCal=None
+ 17.7s t=216 dVal=0 dFmt=0 dCal=None
+ 18.2s t=216 dVal=0 dFmt=0 dCal=None
+ 18.7s t=216 dVal=0 dFmt=0 dCal=None
+ 19.2s t=216 dVal=0 dFmt=0 dCal=None
+ 19.7s t=219 dVal=60 dFmt=60 dCal=None
+ 20.2s t=219 dVal=0 dFmt=0 dCal=None
+ 20.7s t=219 dVal=0 dFmt=0 dCal=None
+ 21.2s t=219 dVal=0 dFmt=0 dCal=None
+ 21.7s t=219 dVal=0 dFmt=0 dCal=None
+ 22.2s t=219 dVal=0 dFmt=0 dCal=None
+ 22.7s t=222 dVal=60 dFmt=60 dCal=None
+ 23.2s t=222 dVal=0 dFmt=0 dCal=None
+ 23.7s t=222 dVal=0 dFmt=0 dCal=None
+ 24.2s t=222 dVal=0 dFmt=0 dCal=None
+ 24.7s t=222 dVal=0 dFmt=0 dCal=None
+ 25.2s t=222 dVal=0 dFmt=0 dCal=None
+ 25.7s t=225 dVal=60 dFmt=60 dCal=None
+ 26.2s t=225 dVal=0 dFmt=0 dCal=None
```

**读法**：24 s 内 8 次 `dVal=60`（`+2.0/+5.0/+10.6/+13.6/+16.7/+19.7/+22.7/+25.7`）⇒ **20.0 fps 锁死**。`+7.6s` 出现一次 `dVal=59 dFmt=0`（val 计一帧、fmt 没记），下一桶补齐 59 —— 单帧错位，不影响结论。**页面是否真的动了没有证据**（swipe 打死 EDB2 通道，事后截不了图）。

---

## 3. 黑屏截图（我独立解码，非 fidelity 工具）

| 文件 | 大小 | 解码结果 |
|---|---|---|
| `R03/r03-10-bangdream.png` | 825 B | 400×640 RGB，**非黑像素 0 / 256000**（全黑） |
| `R03/r03-14-bangdream-2nd.png` | 314.5 KB | 400×640，非黑 238634（93.2%）—— 桌面正常，内含一块黑区 |
| `R03/r03-13-after-kill.png` | 20.7 KB | 400×640，非黑 142434（55.6%）—— `kill 252` 后桌面恢复渲染 |

复算方式（可复现）：zlib 解 IDAT + 手写 PNG 反滤波，统计 `R|G|B==0` 的像素数。

---

## 4. 触摸：同一镜像三种状态

### 4.1 boot5：**有**真实报告（`R03/console.log:5249` 起，30 条 `rc=0`）

```
[touch-rx] rd=469 t=263249ms rc=0 n=1 b0..5=0a220df70601 b64=03 rst=(-999,0xff) seq=0
[c2] touch refresh rc=0 seq=2  cnt=1 pt0=(id=1,hx=10648,hy=1706) st=(0x1->0x0) in=0
[touch-rx] rd=470 t=263259ms rc=0 n=1 b0..5=0a220df70701 b64=02 rst=(-999,0xff) seq=2
[touch-rx] rd=471 t=263266ms rc=0 n=1 b0..5=0a220df70701 b64=02 rst=(-999,0xff) seq=4
...
[touch-rx] rd=497 t=263482ms rc=0 n=1 b0..5=0a4d13ba0601 b64=0f rst=(-999,0xff) seq=56
[touch-rx] rd=498 t=263492ms rc=0 n=1 b0..5=0a54145e0601 b64=63 rst=(-999,0xff) seq=58
```
- 30 条报告，采样间隔恒 **50 ms**（263249 / 263259 / 263266 / … / 263492）；
- `pt0` 坐标单调：`(10648,1706)` → `(10763,1738)` → … → `(25698,2651)`，约屏宽 49%；
- 计数：`rc=0`×31、`rc=-74`×5（开机头）、`rc=-104`×0；
- **`in=` 全部为 0，字段语义查不到**（内核源码不在本仓）⇒ 无法判定是手指还是注入。

### 4.2 boot1：总线浮空（`R03/boot1-console.log`）

```
[touch-rx] rd=646 t=362465ms rc=-104 n=0 b0..5=fdfdfdfdfdfd b64=0c rst=(0,0xa3) seq=0
[c2] touch refresh rc=-104 seq=0 cnt=0 ... pt0=(id=-1,hx=-1,hy=-1) st=(0x1->0x0) in=0
```
`b0..5` 全 `0xFD` = MISO 浮空；`rc=-104`(EIO)×10。**同一镜像两次开机，触摸硬件层表现不同。**

---

## 5. WiFi：`R03/console.log`

```
[c3-wifi] MSI line not attached (-1), polling
[c3-wifi] MSI vectors: 32
[c3-wifi] stage 6: 0 MSIs, vectors 00000000; DMA used 50621760 peak 50621760 of 67108864, failures 0
[c3-wifi] rings er0 rp a0080a50 wp a0080a40 er1 rp a00a0310 wp a00a02f0
[c3-wifi] rings ch20 rp 100000001 wp a0087180 ch21 rp 100000002 wp a0087970
```
- `stage 6: 0 MSIs` 在 boot5 重复 **6 次**（行 352 / 558 / 1202 / 1483 / 1681 / 1952）；
- `MSI vectors: 32` 是设备能力**声明**，`0 MSIs / vectors 00000000` 是已编程/已挂载状态 —— 不矛盾；
- `er0 rp a0080a50 > wp a0080a40`（读指针反超写指针）；`ch20 rp 100000001` 是哨兵值，从未初始化；
- 底部是通的：`[c3-wifi] firmware amss20.bin: 4352144 bytes`、`MHI power up`、`qca6390 hw2.0`、`Wi-Fi scan complete APs=51/52`；
- `ifconfig` 返回（`R03/ifconfig.json`）：`{"ok": true, "ms": 10, "len": 14, "text": "lo0 127.0.0.1\n"}` —— **无 `en0`**。

---

## 6. 灭屏即死（`R03/boot3-blank-console.log`）

```
[c3-backlight] brightness=1114 verified
...
[c3-backlight] brightness=2 verified
...
[c3-gui] t=258 ... validation=69 accepted=69 rejected=0 transfer=4 copied=0 retired=69
[c3-display] prepare calls=781 failures=0 ... vsync hz=120 sent=0 arms=0 ... fmt 65/0/0 ... direct 65 gpu 0/0 cpu 0/0
[c3-gpu-publish] publish_calls=0 publish_kib=0 publish_us=0
[c3-gpu] t=258 iogpu=-1 IOAcceleratorES=1
```
`validation` 从 69 不再增长（此前 t=255 也是 69）、`prepare calls` 冻在 781、日志停在 `t=258`，随后 CDC 掉、回 fastboot。`screenshot` 请求**永久挂住**。

---

## 7. 桌面也会"提交但不退休"（`R02/console.log`，`[gpu-perf]` 差分）

```
us=189984483 dt=3.2s dret=79  dsub=19
us=193168078 dt=3.2s dret=107 dsub=77
us=196387606 dt=3.2s dret=40  dsub=130
us=199551617 dt=3.2s dret=0   dsub=24
us=202725540 dt=3.2s dret=0   dsub=0     ← 此后 20 个采样点（≈64 s）恒为 0
...
us=253373951 dt=3.2s dret=1   dsub=0
us=262850884 dt=3.2s dret=0   dsub=0
us=266019062 dt=3.2s dret=0   dsub=0     （末行 sub=1064 done=1064 retired=929）
```
⇒ "提交但不退休"**不是游戏独有**：桌面在 `t≈199 s` 之后同样停摆，`busy` 只慢爬（GPU 空转）。

---

## 8. pass 计数（`R02/pass-log.txt`，6 个 snap + per-CB 行）

```
boot pid=316
us=186681693 cb=1 passes=1 clear=1 load=0 dc=0 store=1 resolve=0 discard=0 ml=1 setup_us=54 draws=2 mpx=3 tid=7340
snap us=186681693 commits=1   passes=7   fsps=1   fmt=80 mpx=3 ins=2  inl=0  bar=0 tile=0 ml=0 pend=0
snap us=188717035 commits=51  passes=57  fsps=51  fmt=80 mpx=3 ins=2  inl=0  bar=0 tile=0 ml=0 pend=0
snap us=190717120 commits=99  passes=105 fsps=99  fmt=80 mpx=3 ins=2  inl=0  bar=0 tile=0 ml=0 pend=0
snap us=192717232 commits=147 passes=153 fsps=147 fmt=80 mpx=3 ins=2  inl=0  bar=0 tile=0 ml=0 pend=0
snap us=195178235 commits=229 passes=332 fsps=250 fmt=80 mpx=3 ins=22 inl=10 bar=0 tile=0 ml=9 pend=1
snap us=253269472 commits=230 passes=335 fsps=252 fmt=80 mpx=3 ins=22 inl=10 bar=0 tile=0 ml=9 pend=1
```
**末个移动窗口**（`commits 147→229`，Δ=82）：
`Δpasses=179` → **2.18 passes/commit**；`Δfsps=103` → **1.26 全屏 pass/commit**；`Δml=9`（0.11）；`Δpend=1`；`bar=tile=0` 全程。

> 口径：这是"计数差比"，不是红队 D 说的 `N × U = BW × 52 ms` 里的 N；两轮同量级（R00 记 2.10）但**未合并**。

---

## 9. GPU 侧冻结（`R03/console.log:12230-12268`，boot5 尾段）

```
[c3-gpu-metal] op=51/44 bad=0 gr=49 cal=31776 ...
[c3-gpu-metal] op=51/44 bad=0 gr=49 cal=32204 ...
[c3-gpu-metal] op=51/44 bad=0 gr=49 cal=32640 ...
[c3-gpu-metal] op=51/44 bad=0 gr=49 cal=33064 ...
[c3-gpu-fault] t=318 f=7234 st=39 rbbm=ef9dd7/1f070f07 int=0 cp=0/8085430e rp=119a wp=119a fsr=400 far=b51f59347e93 fsyn=30960
```
`op`/`gr` 冻结、`cal` 单调涨（+488 / 4 次采样）；日志最后一行是 GPU fault。

---

## 10. 镜像闸门凭据（`overnight/GATE-PASS-*.txt`）

```
verdict: PASS
image: …/images/overnight-final-usb-edb25-diag-amfi.img
sha256: dd9d07bb8bbda9e2f4d66bc9d69fcfe56d976c73c50f76def47d9fc6d7dfdf56
checked_at: 2026-12-12T01:02:39.248855
```
`[PASS]` 行 **44 条 / `[FAIL]` 0 条**（JSON 侧 14 个检查组，`verify-final.json`）。关键判据：
`kernel.macho.magic: cffaedfe size=127324160`、`binary:type106/RSSI_BOUNDS(const{1,-100,-20,-75}): found @0x99724`、`[elish-boot] outside pages: found`。

> ⚠️ 这一版**没有上机**：唯一的 `dd9d07bb` 现场只到 `t=39`、`fmt 0/0/0`。它带 `diag=1` + `amfi_get_out_of_my_way=1`，**只能当诊断/热替换专用镜像，不能当验收基线**。

---

## 11. 我复算 / 复核过的内容（不是抄别人的）

| 项 | 做法 | 结果 |
|---|---|---|
| 黑屏是否真全黑 | zlib 手解 PNG（不用 fidelity.py） | `r03-10` 0/256000 非黑 ✅ |
| 杀游戏是否恢复 | 同上解 `r03-13` | 142434/256000 非黑 ✅ |
| 五个 boot 的 fps | 抓 `[gpu-perf]` 首末差 + 末 10 样本窗 | 7.40/7.34/0.00/0.00/2.86；窗内 16.58/16.60/0.00/0.00/0.03 |
| N / passes 比率 | 从 `pass-log.txt` snap 行做差 | 2.18 passes/commit、1.26 全屏/commit |
| 桌面是否也停摆 | `[gpu-perf]` 逐点差分 | 是（`t≈199 s` 后 20 点为零） |
| 触摸是否零上报 | 逐行统计 `rc=` | **否**：31 条 `rc=0`（boot5） |
| git 分支/commit 规模 | `git show --shortstat` | 断言 +2314 行 / 25 文件；工具 +4695 行 / 13 文件；计划 5311 行 / 15 任务 |
| 闸门计数 | 数 `[PASS]` 行 + JSON checks | 44 / 14 / 0 FAIL |
| 17.9 fps | 全仓 + `.local` 搜 `17.9` | **找不到原始行** → 标未验证 |
