---
name: harmony-ui-development
description: Build and troubleshoot native HarmonyOS ArkUI interfaces. Covers responsive layout and safe areas, lists and nested scrolling, Navigation and HDS, menus and sheets, state and loading, transitions, and UI performance regressions.
license: MIT
---

# 鸿蒙界面开发

先走 `harmony-mandatory-preflight`，核对项目的 ArkUI 状态管理版本、目标 SDK、公共容器和用户已确认的行为。用项目同类页面与官方 API 说明选择实现。参考页是可操作的行为依据，记录怎么进入、状态如何变化、如何返回，以及外观和交互要保留的部分。

## 从实现到验收

1. **先定位问题所在的层。** 盒子位置和尺寸查父布局，画面溢出和遮挡查绘制及裁剪，点不到查命中和手势，状态不对查读写者。同一处偏移可能在四层中的任意一层产生。
2. **定下归属后再写组件。** 说明谁决定容器宽高、谁滚动、谁保住可见项、谁写选择和持久数据、谁消费返回。沿用已有的可用归属。需要切换容器或接入额外状态时，先指出哪条现有路径无法满足需求。
3. **限制公共改动的传播。** 查实际调用方，按受影响的条件传参、写状态或清理缓存。沿用已验证的默认。显式覆盖可选参数时，记录接口要求或省略后可复现的差异。
4. **选能证明结果的观察。** 布局检查拿边界和首个可见项，导航检查栈、可见页和焦点，动效观察完整过程，性能证据对齐用户动作、布局和帧时序。沿受影响的普通入口，对照改前、改后与返回。设备取证交给 `harmony-run-device-diagnostics` 和项目受检入口。

## 按问题查实现细节

| 问题 | 对应参考 |
| --- | --- |
| 内容超出容器、宽窄栏切换、旋转、标题吸顶、长列表跳动、嵌套滚动或手势冲突 | [布局、滚动与手势](references/layout-and-scrolling.md) |
| 路由及返回、系统栏、按钮锚定、菜单、对话框、半模态、焦点或点击穿透 | [导航与浮层](references/navigation-and-surfaces.md) |
| 公共参数、状态和草稿、缓存首屏、图片闪烁、转场快照或帧性能 | [状态、转场与渲染回归](references/arkui-regressions.md) |

修复涉及多类问题时，先读能定位根因的一项，再看受影响的另一项。例如半模态标题下方的内容无法滚过，先核对浮层的标题与滚动契约，再用布局参考追查实际裁剪层。验收按项目原有的目标设备和路由范围进行。
