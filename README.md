# HarmonyOS Skills

面向 HarmonyOS 开发、验证与交付的通用 Agent Skills。技能格式遵循 [Agent Skills 规范](https://agentskills.io/specification)。

## 从开发工作流开始

[鸿蒙开发工作流](skills/harmony-mandatory-preflight/references/development-workflow.md)串起四个阶段。**建立基线 → 实施改动 → 验证结果 → 交付**。从同一真实入口贯穿改前和改后，记录具体版本、适用条件和验证范围。

| 技能 | 在流程中负责什么 |
| --- | --- |
| [harmony-mandatory-preflight](skills/harmony-mandatory-preflight/SKILL.md) | 维护统一开发流程。核对项目、平台、构建环境，处理跨宿主接入和本地数据迁移。 |
| [harmony-ui-development](skills/harmony-ui-development/SKILL.md) | 确定 ArkUI 的布局和状态归属，实施导航、浮层和动效，选出需要保留和复测的交互。 |
| [harmony-run-device-diagnostics](skills/harmony-run-device-diagnostics/SKILL.md) | 沿项目协议回放和取证。选择日志、HiTrace 与连续视频，并处理设备会话及宿主工具异常。 |

## 安装与更新

将本库克隆到稳定位置，然后运行安装脚本。

```bash
git clone https://github.com/honjow/harmonyos-skills.git
cd harmonyos-skills
python3 scripts/link_skills.py
```

脚本把三个技能链接到 `$CODEX_HOME/skills`，未设置 `CODEX_HOME` 时用 `~/.codex/skills`。该入口兼容已有从此目录解析设备 runner 的项目。再次执行会保留正确的链接。有同名目录或不同来源的链接时，脚本会在写入前报告冲突。确认现有副本的改动都已合入后，可先把同名目录移到扫描路径外作备份，再重跑命令。

若客户端或项目使用其他技能目录，用 `--dest <技能目录>` 指向该目录。维持同一作用域内每个名字只有一个来源。更新本库工作目录后，链接会读取更新后的文件。已经打开的会话按客户端要求重新加载技能。

诊断协议和离线布局脚本使用 Python 3.11+，录屏脚本使用 Node.js 22+。录屏抽帧另外需要 Bash、FFmpeg、FFprobe 和 Pillow。可选语义会话使用钉住版本的 hmdriver2，安装与适用条件见[语义会话](skills/harmony-run-device-diagnostics/references/semantic-session.md)。实时操作还需要与目标环境匹配的 HDC、项目授权和受检入口。非默认 DevEco 位置按[清单格式](skills/harmony-run-device-diagnostics/references/manifest.md#rules)配置 `HDC`。

## 上游资料与项目接入

- [harmony-next](https://github.com/linhay/harmony-next.skills) 提供 API、离线参考和 DevEco 工具。既有项目要求它时，按项目规范单独安装。
- [hmos-connect-api-cli-skill](https://developer.huawei.com/consumer/cn/market/prod-detail/aa8b94546eb1459db3325902d88811cb) 由上游提供 AGC 签名、分发与提审流程。
- 应用通过自己的 `AGENTS.md` 选择技能，维护设备授权、租约、清单、业务断言和失败恢复。应用专属技能与业务验收记录随应用仓库维护。

贡献和验证流程见 [CONTRIBUTING.md](CONTRIBUTING.md)。

## 许可证

本库采用 [MIT 许可证](LICENSE)。
