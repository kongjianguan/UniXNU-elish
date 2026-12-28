# UniXNU Elish 协作与安全规范

目标设备为 Xiaomi Pad 5 Pro `elish`（SM8250 / Snapdragon 870），目标系统为 iPadOS 17.7.11（`21H461`）。工程计划与量化验收标准见 [NEXT_DAG_PLAN.md](NEXT_DAG_PLAN.md)，外部开发者上手与构建入口见 [README.md](README.md) 与 [docs/user/guide/building.md](docs/user/guide/building.md)。

## 核心硬件安全红线

1. **禁止未经维护者明确批准执行 `fastboot flash` 写入设备分区**（尤其是持久化刷写与 `-nodog.img`）；日常验证优先使用带看门狗的 `-debug-hil.img` 执行临时 `fastboot boot`，并确认验证结束后设备能回到 `fastboot`（`18d1:d00d`）。
2. **保护本机与外部构建可移植性**：构建脚本不得硬编码个人主机名、用户名、固定盘符或私有绝对路径。临时构建产物、暂存镜像、原始真机日志和 Apple 专有文件统一放在 Git 忽略目录（如 `.local/` 或用户自定义的 `build_root`），严禁提交到仓库。
3. **单一源码真值原则**：所有驱动修改、补丁与构建脚本（`Adreno650`、`AdrenoMetal`、`ElishFairPlay`、`GopFramebuffer`、`ElishUfs`、`NovatekNT36523`、`QcomDwc3`、`T970Audio` 等）必须收拢进受控源码树并及时合入 `main`，禁止只留在个人分支或零散临时脚本中。

## 磁盘空间与构建卫生

1. **可配置的构建目录与空间检查**：构建根目录通过配置文件或环境变量 `UNIXNU_BUILD_ROOT` 指定，不再对所有开发者强加某一特定机器的硬编码配额。维护者本机若启用磁盘门禁，仍可使用 `scripts/elish_status_gate.py`、`scripts/elish_disk.py` 与 `scripts/elish-clean.py`（`--dry-run` / `--apply`）管理空间。
2. **禁止隐式删除**：状态检查、构建预检和 `--dry-run` 均不得删除文件；清理任何缓存、历史镜像或日志前必须确认无引用、无占用且可追溯。
3. **保护不可再生或高成本依赖**：源码、锁文件、测试证据、IPSW 供体、签名材料与增量编译缓存默认受保护；增删依赖时同步更新 [scripts/elish-build-lock.json](scripts/elish-build-lock.json) 或对应清单。
4. **不在仓库中分发专有文件**：Apple IPSW、解密后的 `kernelcache`、签名私钥、个人设备备份与大型 `.img` 镜像不得提交到 Git。

## 隐私与敏感信息保护

1. **严禁提交密钥与凭证**：私钥、证书、签名描述文件、API Token、SSH 密钥、`.env` 与任何账号密码（含 `.pem`、`.key`、`.p12`、`.mobileprovision` 等）不得进入 Git 历史、PR、Issue、文档或聊天粘贴的日志。
2. **严禁泄露个人设备与主机隐私**：对外提交的代码、配置、报告与截图必须脱敏，不得包含个人设备序列号、ECID、UDID、MAC 地址、Apple ID、个人备份、内网 IP、私有主机名、操作系统用户名或带个人信息的本地绝对路径。
3. **归档前先脱敏**：向 `sprints/`、Issue 或 PR 上传串口日志、系统日志或截图前，必须检查并移除/替换为占位符（如 `<SERIAL>`、`<HOST>`、`<USER>`）。
4. **泄露应急**：若发现敏感信息已意外推送至远端，**第一步立即吊销/轮换对应密钥或令牌**，再协调维护者清理历史记录，严禁只做覆盖提交了事。

## 提交与推送规范

1. **先审后提交**：每次 `git commit` 前必须查看 `git status` 与 `git diff --staged`，确保只暂存当前任务相关文件，不夹带 `elish-build.toml`、临时脚本、无关本地改动或二进制产物。
2. **提交前必跑检查**：
   - `python3 -B scripts/build-elish.py verify-patches`
   - `python3 -B scripts/validate-dag.py`
   - `python3 -B -m py_compile scripts/build-elish.py`（若改动了其他 Python 脚本则一并检查）
   - `git diff --check`（无尾随空白与冲突标记；Linux/macOS 可运行 `./scripts/check-docs.sh`）
   - 核查本次 diff 不含上述敏感信息与私有路径
3. **原子提交与清晰信息**：一个提交聚焦一类改动，提交信息简洁说明改动目的与影响（简体中文），禁止提交“wip / temp / fix”等无意义消息。
4. **安全推送边界**：禁止对 `main` 执行 `git push --force` 或未经确认改写公共历史；未经维护者明确要求或审阅通过，不得自动推送至远端主分支。

## 开发、验证与合并规范

1. **先根因、反盲试**：同一硬件测试连续两次读数完全一致时，停止重复刷写镜像，转向源码、日志或反汇编做根因分析。
2. **可复现与机器验收**：更新 [NEXT_DAG_PLAN.json](NEXT_DAG_PLAN.json) 中的节点状态前，须满足对应 `done_means` 的量化指标，并将原始日志/截图/摘要写入 `sprints/` 报告，随后运行 `python3 -B scripts/validate-dag.py --write-markdown`。
3. **面向外部贡献者友好**：新增构建步骤、补丁或行为变更时，同步更新 [README.md](README.md)、[docs/user/guide/building.md](docs/user/guide/building.md) 与 [scripts/elish-build-lock.json](scripts/elish-build-lock.json)，确保克隆仓库的用户能查到最新、可复现的构建流程。
4. **提交前基础检查**：运行 `python3 -B scripts/build-elish.py verify-patches`、`python3 -B scripts/validate-dag.py` 与文档检查（Linux/macOS 可运行 `./scripts/check-docs.sh`）。
