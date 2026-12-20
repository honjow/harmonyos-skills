---
name: harmony-mandatory-preflight
description: Start HarmonyOS development, builds, DevEco automation, ArkUI work, and device debugging. Resolve the project rules, API sources and device execution boundary before inspecting source or invoking tooling.
license: MIT
---

# 鸿蒙任务预检

在当前任务首次查看源码、构建、运行 DevEco 或操作设备前，读取项目规则，说明选用的技能和原因。新任务或恢复任务先核对当前规则、SDK 和授权范围。同一任务内沿用已核实的约束，在目标、权限或设备状态变化时重查对应条件。

按[鸿蒙开发工作流](references/development-workflow.md)建立基线、实施、验证和交付。实际构建工具链、共享模块接入和旧数据迁移分别在对应阶段核对。

| 任务 | 读取依据 |
| --- | --- |
| ArkTS、ArkUI、NDK、SDK、构建或 DevEco | 用外部技能 [harmony-next](https://github.com/linhay/harmony-next.skills) 按需定位 API、版本和 DevEco 手册 |
| ArkUI 布局、列表滚动、导航、浮层、状态、加载或转场 | 另读 `harmony-ui-development` |
| 真机、模拟器、HDC、UI 输入、截图、日志、录像、追踪或 ArkWeb/CDP 取证 | 另读 `harmony-run-device-diagnostics`，沿对应流程执行 |
| AppGallery Connect 的签名、分发、提审 | 参考外部技能 [hmos-connect-api-cli-skill](https://developer.huawei.com/consumer/cn/market/prod-detail/aa8b94546eb1459db3325902d88811cb)。其中构建和设备步骤继续遵守项目的本地入口 |

沿用把本技能设为强制门禁的项目既有集成时，先完整读取已安装的 `harmony-next/SKILL.md`，再按任务选读其参考。其他项目未安装外部技能时，普通 API 和构建问题可查 [华为鸿蒙开发文档](https://developer.huawei.com/consumer/cn/develop/)。当前或不确定的接口优先通过可用的官方开发知识工具或在线文档核实，核对实际 SDK 版本、权限和 API 合同。使用 DevEco 私有接口前核实当前版本和适用的上游说明。

## 选择工具

遇到 DevEco 工具链或设备任务，先查本机是否有 `devecocli`，用 `--version` 和子命令的 `--help` 核对能力。项目允许且输出满足当前任务时，优先使用 [DevEco CLI 对应命令](references/development-workflow.md#deveco-cli)。已有受检入口的项目通过该入口使用 CLI，并按证据需要选择 HDC。

## HDC 执行边界

- 在受沙盒限制的执行环境中，从首次探测起，所有直接 HDC 调用以及可能启动 HDC 的 helper 都走宿主允许的沙盒外执行方式。范围包括 DevEco CLI 的设备子命令、只读发现、会查目标的 `--dry-run`、模拟器等待和租约包装。
- 沙盒里的 `Connect server failed`、空输出或退出码为零但 stderr 报错，均无法证明设备状态。先在宿主环境执行同一只读探测。
- 用成功的 `hdc list targets -v` 查询当前完整目标及连接状态。权限以用户给出的范围和项目约定为准。需要租约时，租约用于协调设备占用；安装、输入、截图和数据变更各自按原授权执行。
- 设备会话由 `harmony-run-device-diagnostics` 的唤醒、锁屏、取证和恢复规则负责。项目提供受检协议入口时，按该入口执行安装、输入和取证，保留项目例外与授权边界。
