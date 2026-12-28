# 贡献指南

感谢你参与 **UniXNU Elish** 的开发与文档完善！

## 提交前请确认

1. **绝不提交专有文件或大二进制**：禁止提交 Apple IPSW、解密 `kernelcache`、签名私钥、个人设备备份或 `.img` 镜像。
2. **严守隐私保护红线**：提交内容、报告、日志与截图不得包含密钥/Token/证书、`.env`、设备序列号、ECID/UDID、MAC 地址、内网 IP、私有主机名、个人用户名或私有绝对路径。提交前请用占位符（如 `<SERIAL>`、`<USER>`、`<HOST>`）完成脱敏。
3. **保持构建可移植**：不要在公开脚本或配置中硬编码个人主机名、用户名、设备序列号或私有绝对路径。
4. **单一源码真值**：驱动源码与补丁修改必须提交进本仓库，并同步更新 [scripts/elish-build-lock.json](scripts/elish-build-lock.json)。
5. **文档同步**：变更构建步骤、补丁顺序或支持状态时，请同步更新 [README.md](README.md)、[docs/user/guide/building.md](docs/user/guide/building.md) 与 [CHANGELOG.md](CHANGELOG.md)。

## 本地自检

```bash
git status && git diff --staged --stat
python3 -B scripts/build-elish.py verify-patches
python3 -B scripts/validate-dag.py
python3 -B -m py_compile scripts/build-elish.py
git diff --cached --check
./scripts/check-docs.sh   # Linux / macOS
```

## 提交与推送规范

1. 从 `main` 切出特性分支；禁止对 `main` 使用 `git push --force` 或改写已公开的历史。
2. 保持提交原子化，提交信息使用简体中文简洁说明目的与影响范围。
3. 确认未误暂存本地配置（如 `elish-build.toml`）、缓存、日志或与本次改动无关的本地修改。
4. 涉及真机验收或 DAG 状态变更时，请在 `sprints/` 附上已脱敏、可核查的日志/截图路径与摘要。
5. 若发现敏感信息已意外推送至远端，请立即轮换/吊销凭证并联系维护者处理历史记录。
6. 发起 Pull Request 并确保 CI 检查全部通过。

## 报告问题

- 硬件/运行异常：使用 [Bug 报告模板](.github/ISSUE_TEMPLATE/bug_report.md)。
- 构建/环境问题：使用 [构建问题模板](.github/ISSUE_TEMPLATE/build_issue.md)。
