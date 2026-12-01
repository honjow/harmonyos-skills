# Verified command semantics

These facts were read from `uitest uiInput help` on a HarmonyOS device on 2026-07-17. Recheck only
when the device OS/tool version changes or a command rejects the stored form. Raw command examples
document argument shapes. Execute device operations through the active project’s authorized entrypoint.

```text
dircFling <direction> [velocity] [stepLength]
  direction: 0 left, 1 right, 2 up, 3 down

swipe/drag <from_x> <from_y> <to_x> <to_y> [velocity]
  velocity: 200..40000, default 600

fling <from_x> <from_y> <to_x> <to_y> [velocity] [stepLength]
  velocity: 200..40000, default 600
```

Consequences:

- Velocity is not gesture duration.
- Values below 200 are invalid for a speed-controlled comparison.
- `stepLength` changes injection behavior. Do not add it while trying to make a gesture faster; omit it
  unless an existing accepted protocol already contains it.
- Coordinates are raw device pixels. Derive them from the current layout bounds and keep start/end out
  of system gesture regions.

## 真机横竖屏与恢复

在持有目标设备租约的已检查 manifest 中，把方向切换放进 `preflight` 或语义动作前，
把原方向和临时改动的旋转锁恢复放进独立清理协议。先通过系统显示状态、前台应用窗口和
控制中心读回原方向、分辨率和旋转锁。已确认旋转锁开启时，如果当前验证允许临时修改，
用控制中心切换并读回，验证结束恢复开关原值。

| 用途 | manifest 的 `hdcArgs` |
| --- | --- |
| 横屏 90° | `["shell","hidumper","-s","DisplayManagerService","-a","-motion,1"]` |
| 横屏 270° | `["shell","hidumper","-s","DisplayManagerService","-a","-motion,3"]` |
| 竖屏 0° | `["shell","hidumper","-s","DisplayManagerService","-a","-motion,0"]` |
| 读回方向、显示宽高及挖孔 | `["shell","hidumper","-s","DisplayManagerService","-a","-a"]` |
| 读回应用窗口及焦点 | `["shell","hidumper","-s","WindowManagerService","-a","-a"]` |

2026-11-24 在 ALN-AL80 上实测，`1` 的挖孔在右侧，`3` 在左侧，窗口均为
2720 × 1260，`0` 恢复为 1260 × 2720。VDE-AL00 开着旋转锁时，`-motion,1`
返回 0 但窗口保持 1320 × 2120。临时解除旋转锁后，两个横屏方向均读回
2120 × 1320，挖孔分别在右侧和左侧。切换后以实际方向、前台窗口和截图为准，
再按该方向重取 UI 坐标。单份协议跨方向时，在 `context.stateSequence` 记录前后方向和实际宽高。
清理时也读回原方向和原旋转锁。两机的
`settings put system user_rotation` 返回过命令不可用，不能作为鸿蒙旋转步骤。

折叠内屏先从显示读回确认 `DisplayFoldStatus`、实际分辨率和 `DefaultDeviceRotationOffset`。
2026-11-24 在展开的 HOP-AL10 内屏上读回偏移 270°、横屏 2584 × 1828。
`-motion,0` 实测为窗口旋转 270°（挖孔右上），`-motion,2` 为 90°（挖孔左下）。
以窗口实际方向为准记录测试和恢复，勿把其他设备的 `1` / `3` 当作横屏通值。

## Target and trace lifecycle

Resolve targets with the exact read-only command:

```bash
hdc list targets -v
```

Start a bounded long trace:

```bash
hdc -t <full-target> shell hitrace --trace_begin -b <buffer-kb> <categories...>
```

Finish a valid sample and then receive it:

```bash
hdc -t <full-target> shell hitrace --trace_finish -o /data/local/tmp/<name>.htrace
hdc -t <full-target> file recv /data/local/tmp/<name>.htrace <artifact-dir>/trace.htrace
```

Discard an invalid or user-rejected sample without dumping it:

```bash
hdc -t <full-target> shell hitrace --trace_finish_nodump
```

Do not leave a trace active after a failed action or interrupted run. Use the bundled runner so this
cleanup is executed from a finally path.

## Offline parsing with DevEco on macOS

A standard macOS DevEco layout puts the trace streamer at:

```text
/Applications/DevEco-Studio.app/Contents/tools/profiler/dic_server/trace_streamer
```

Example argv form (paths vary by artifact):

```bash
/usr/bin/arch -x86_64 <trace_streamer> <trace.htrace> -e <trace.db> -l I
```

Treat parser warnings separately from its exit status and resulting database integrity. Save the exact
parser argv and version beside derived metrics.
