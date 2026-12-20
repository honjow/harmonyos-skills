---
name: harmony-run-device-diagnostics
description: Diagnose and validate HarmonyOS devices with checked manifests, UiTest assertions, bounded logs, HiTrace and continuous transition recordings. Use for device replay, UI and rendering evidence, performance sampling, offline inspection of saved layouts and recordings, or DevEco and HDC host resource diagnostics.
license: MIT
---

# 鸿蒙设备诊断与验证

实时设备操作先读 `harmony-mandatory-preflight` 的 HDC 执行边界和项目设备规则。复用项目的受检入口、租约和现有场景。一次用户路径用一份源 manifest 承载，项目拥有目标、页面条件、坐标、授权和恢复步骤。

| 需要证明的结果 | 入口和依据 |
| --- | --- |
| 准备目标、唤醒、解锁、读回或处理断线 | [设备会话](references/device-session.md) |
| 回放动作或采集布局、日志、HiTrace | [清单格式](references/manifest.md)，用 `scripts/run_device_protocol.py` |
| 某个已知页面操作是否完成 | [证据选择](references/evidence-strategy.md)，优先现有项目 UiTest 及明确断言。需要 hmdriver2 时读[语义会话](references/semantic-session.md) |
| 保存的布局中有哪些节点、前后属性如何变化 | `scripts/inspect_layout.py`，用法见[离线布局检查](references/evidence-strategy.md#read-a-saved-layout-without-opening-a-screenshot) |
| 动画是否跳动、闪白、遮挡或接续异常，以及如何向用户展示 | [连续录屏、抽帧与整屏慢放](references/screen-recording-frame-evidence.md)。仅在选定 macOS 模拟器的系统录屏不可用时看[宿主录屏](references/macos-emulator-window-recording.md) |
| 核对滑动、横竖屏或 HiTrace 命令 | [已验证命令语义](references/verified-command-semantics.md) |
| DevEco 或 HDC 的宿主内存持续增长 | [设备会话中的宿主资源排查](references/device-session.md#宿主资源异常) |

先按 [DevEco CLI 命令表](../harmony-mandatory-preflight/references/development-workflow.md#deveco-cli) 核对对应子命令和输出。项目允许该调用且输出满足证据要求时，优先用 DevEco CLI。实时设备命令统一走项目受检入口。

单张截图和按应用采集的有界日志用清单的 [`captureEvidence`](references/manifest.md#single-captures)。runner 优先调用与当前 HDC 同一 SDK 的 DevEco CLI，遇到命令不可用或采集失败时回退 HDC，并记录实际后端。设备状态核验、动作、连续采样和断言继续沿用项目协议。

## 执行与读回

1. 先明确要观察的前置状态、动作、终态和失败恢复，选能证明它们的证据。同一交互只保留所需检查点，已知路径连续执行。陌生页面先看当前 UI，按设备会话中的探索边界行动。
2. 检查目标、应用、包版本、实际 viewport、方向和折叠状态。涉及装包时，核对安装器业务结果，读回已安装 bundle 和版本，有权限时再核比包哈希。
3. 通过项目受检入口执行同一 manifest。通用 runner 的 `--dry-run` 也会调用 HDC 发现目标。录屏工具的 `--validate-only` 仅做本地参数验证。若项目对调用方式另有要求，使用项目入口。
4. `uiInput` 的 `No Error` 和退出码只证明命令接受。读回预期的页面、窗口、位置或内容状态。动作失败先保留现状，执行场景的恢复分支。结束或中断时独立完成清理、释租和状态读回。
5. 匹配场景、构建、内容锚点、加载深度、设备与屏幕状态，再比较手势速度、次数、间隔和 trace 类别相同的样本。转场观察连续原片，性能测量区间内避开重型取证。验收仅覆盖已实际验证的条件。

命令构造、追踪结束与清理、录像接收与设备侧资产删除由已有 runner 负责。离线排查尽量使用现成证据。界面改动的实现依据和交互边界由 `harmony-ui-development` 负责。
