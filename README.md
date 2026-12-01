# HarmonyOS Skills

面向鸿蒙开发和验证的通用 Agent Skills。这里维护项目实践中反复用到的开发前置检查、设备取证和 ArkUI 交互约定。技能格式遵循 [Agent Skills 规范](https://agentskills.io/specification)。

| 技能 | 什么时候用 |
| --- | --- |
| [harmony-mandatory-preflight](skills/harmony-mandatory-preflight/SKILL.md) | 开发、构建或设备操作前核对项目规则、平台文档和授权入口 |
| [harmony-run-device-diagnostics](skills/harmony-run-device-diagnostics/SKILL.md) | 通过项目清单回放 UI、采集日志与 HiTrace、录制转场，或分析已有布局及录像 |
| [harmony-ui-development](skills/harmony-ui-development/SKILL.md) | 处理 ArkUI 布局、导航、菜单、对话框、半模态和转场 |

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
