# Elish 显示与视频解码实测

2026 年 12 月 12 日，设备 `551038f4`，iPadOS 17.7.11（21H461）。六次临时启动的主机记录在 `.local/p2-work/<标签>.hil.log`，原始串口在 `.local/p2-work/<标签>/console.log`，镜像在 `.local/images/<标签>/`。各目录的 `results.json` 记录原始串口的 SHA-256、行数、采集截止点和实际恢复 fastboot 的时刻。`telemetry.log` 保留采集范围内的显示、音频和解码遥测。

## 120 Hz 显示

连续动画和滑动分别取 `[c3-window]` 的起止时间，核对提交完成时间落在左闭右开区间内的记录数。准时率为 `on_time / intervals`，错过刷新占比为 `missed / (intervals + missed)`。表中使用系统显示完成事件，游戏内容帧率需要独立采集。

| 样本 | 场景 | 间隔数 | 准时数 | 错过刷新次数 | 平均间隔（微秒） | 节奏达标 |
| --- | --- | ---: | ---: | ---: | ---: | --- |
| [p2-v7](p2-v7/results.json) | 第二次滑动 | 162 | 25 | 202 | 18,726 | 否 |
| [p2-v8](p2-v8/results.json) | 竖屏连续动画 | 1,801 | 1,801 | 0 | 8,333 | 是 |
| p2-v8 | 横屏连续动画 | 279 | 0 | 1,516 | 53,613 | 否 |
| p2-v8 | 滑动 | 110 | 19 | 359 | 35,526 | 否 |
| [p2-v10](p2-v10/results.json) | 竖屏连续动画 | 1,801 | 1,801 | 0 | 8,333 | 是 |
| p2-v10 | 横屏连续动画 | 225 | 0 | 1,209 | 53,111 | 否 |
| p2-v10 | 第一次滑动 | 34 | 1 | 308 | 83,834 | 否 |
| p2-v10 | 第二次滑动 | 80 | 5 | 283 | 37,813 | 否 |

[p2-v10 逐帧记录](p2-v10/telemetry.log)中，竖屏和横屏等待 GPU 完成的平均时间分别为 243.6 和 48,331.5 微秒。这个时段包括重新调度的开销。WSL 实际构建目录 `wifi-ajfix/wt/board.toml` 使用 `vsync=120` 和 `vsync-fixed=1`。`wt-b2-periph`、`wt-b2-persist`、`wt-usb-dwc3`、`wt-usb-install`、`wt-wifi` 的历史配置均为 60 Hz。全仓配置、滑动和横屏节奏尚未通过验收。

## 直接扫描与旋转

| 样本 | 竖屏窗口内的 direct | 横屏窗口内的 direct | copied | GPU 和 SMMU 故障 |
| --- | --- | --- | ---: | ---: |
| [p2-v8](p2-v8/metrics.json) | 5859、6219、6579、6939、7299 | 7890、7947、8004、8060、8117 | 0 | 0 |
| [p2-v10](p2-v10/metrics.json) | 1004、1364、1724、2084、2444 | 2835、2892、2948、3004 | 0 | 0 |

[转为横屏](p2-v8/turn-vfr.mp4)共 17 帧，[转回竖屏](p2-v8/back-vfr.mp4)共 16 帧。时间来自[横屏采集记录](p2-v8/turn.jsonl)和[竖屏采集记录](p2-v8/back.jsonl)，与原始采集时间的逐帧偏差不超过 1 毫秒。原图位于 `.local/p2-work/p2-v8/turn/` 和 `.local/p2-work/p2-v8/back/`。录像为 400 × 640 的低频截图，无法排除两次截图之间发生的花屏或撕裂。

## VideoToolbox 与 Venus

[p2-v4](p2-v4/results.json) 没有完整的解码样本。[p2-v5](p2-v5/results.json) 的 AVC 自检有 24 帧匹配。[p2-v6 串口](p2-v6/telemetry.log)的 6 个会话交替解码 AVC 和 HEVC，各 24 帧，序号从 0 连续到 23，144 次输出均与参考摘要相符，全部收到 EOS。该轮 ADSP 启动失败，TCP 未连接，13:51:28 恢复 fastboot。

[p2-v10 的应用输出](p2-v10/result.png)与[解码记录](p2-v10/telemetry.log)尚未证明 VideoToolbox 成功激活硬件解码。1080p、4K、变分辨率以及相对软解至少降低 50% CPU 占用的验收仍待完成。

## Mac 端测量程序验证

[Mac 的八次解码记录](mac-playback.json)来自与 iPadOS 共用的 `Playback.h`。四段视频分别要求硬解和禁用硬解，每次实际输出 36 帧。逐帧核对宽度、高度和从零开始的 24 FPS 时间戳，检查解码器和显示层状态。四次硬解属性均为真。禁用硬解时 Mac 返回属性不受支持（-12900），保留原始状态码。

整机 CPU 占用按采样窗口内非空闲时钟数除以总时钟数计算。降低比例为 1 减去硬解占用与软解占用之比，包含系统后台负载。任何片段帧数或解码状态不合格、时钟计数缺失时均不计算降低比例。Mac 上四组数据均低于 50%。平板需要单独采集。

## 复核命令

```sh
export TMPDIR="$PWD/.local/elish-media-probe/work"
clang -fobjc-arc -O2 -Wno-deprecated-declarations -framework Foundation -framework AVFoundation \
    -framework VideoToolbox -framework CoreMedia -framework CoreVideo -framework QuartzCore \
    -framework CoreGraphics scripts/elish-media-probe/host.m -o "$TMPDIR/decode"
"$TMPDIR/decode" .local/elish-media-probe/ElishMediaProbe.app
for tag in p2-v4 p2-v5 p2-v6 p2-v7 p2-v8 p2-v10; do
    python3 -B scripts/elish-media-probe/report.py "$tag" sprints/20261212/p2-elish
done
for name in turn back; do
    python3 -B scripts/elish-media-probe/recording.py ".local/p2-work/p2-v8/$name" "sprints/20261212/p2-elish/p2-v8/$name-vfr.mp4"
done
```
