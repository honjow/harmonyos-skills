---
name: harmony-ui-development
description: Design, implement or review native HarmonyOS ArkUI interactions, including page ownership, navigation, anchored menus, dialogs, sheets and transitions. Use for layout and interaction regressions.
license: MIT
---

# 鸿蒙界面交互开发

先走 `harmony-mandatory-preflight`。阅读项目公共容器、相关调用方和已确认的产品行为。用官方 ArkUI 或 HDS 文档核对实际 API 和版本。

在开发工作流的实施与验证阶段，公共参数、滚动容器、转场快照和入场加载改动使用[公共组件与转场回归](references/arkui-regressions.md)对照原路径。

## 布局、路由和状态

- 先从参考页面和项目代码确认谁负责布局、滚动、选择和返回。写清固定区域、滚动内容和浮层的边界。布局、顺序、选中、进度和可见性各自用一个权威状态表示，派生界面随它更新。
- 独立功能或流程阶段沿用项目路由和返回规则。加载、空态、出错、筛选和同一职责内的分页由当前页面更新。复用既有模式前查它的行为和实际调用方，有不兼容时说明差异与影响。
- 新建、重命名等短时表单复用项目 Dialog。多选或需滚动的临时操作可复用公共半模态。保留下层内容、滚动位置和选择，取消时丢弃草稿，保存成功后更新相应数据。
- 原生菜单锚定实际操作控件。整行无导航行为时使用单独的操作按钮。调整定位、容器或复用方式时保留已确认的样式、入口、动画及交互，产品变化按项目要求取得授权。

## 半模态关闭

- 对于双向绑定的 `bindSheet`，拖拽、返回与系统关闭交给原生半模态。标题栏关闭或程序主动关闭只写可见状态。
- 确需拦截或二次确认时才加 `onWillDismiss`。同意关闭时调用一次 `action.dismiss()`，同一回调避免再次写绑定状态请求关闭。消失回调只做关闭后的清理，避免重发关闭或重建弹层。
- 用连续画面检查刚展开就下拉、关闭后立即重开。核对正常入口、途中画面、终态和返回，涉及视觉差异时匹配内容、方向和 viewport。具体取证方法见 `harmony-run-device-diagnostics`。

[ArkUI 半模态接口](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/ts-universal-attributes-sheet-transition)
