# Screen-recording frame evidence

Use this workflow to inspect a short HarmonyOS animation at its real configured duration. It is designed
for transitions where repeated `screenCap` calls miss most intermediate states.

## Choose the evidence channel

- Use a normal screenshot and layout dump for stable source and destination states.
- Use one continuous screen recording plus decoded frames for motion, overlap, clipping, opacity,
  placeholder, background, and z-order defects.
- Use HTrace or Profiler evidence for scheduling and frame-time diagnosis. Video alone does not identify
  the thread or phase that caused a stall.
- Use targeted application instrumentation for exact per-frame node geometry. Repeated layout dumps are
  slow and may omit render transforms; a video contains pixels, not an ArkUI tree.

Do not change the system animation-duration scale merely to make screenshots easier. A slowed run can be a
separate diagnostic sample, but acceptance of the normal interaction requires a normal-speed recording.

## Capture contract

For a selected macOS HarmonyOS Emulator whose guest recorder is unavailable, use
[macos-emulator-window-recording.md](macos-emulator-window-recording.md). This host-window fallback uses
the same continuous-route and original-PTS review principles, with separate host/guest identity and capture
integrity checks. The system-recorder instructions below apply when that guest recorder is usable.

The official HarmonyOS command-line recorder starts and stops the system screen recorder with
`com.huawei.hmos.screenrecorder.ServiceExtAbility`. The resulting MP4 is a MediaLibrary asset. Query it by
its unique display name, export a returned `file://media/Photo/...` URI to `/data/local/tmp` with
`mediatool recv`, then download it with `hdc file recv`.

Official references:

- [HarmonyOS command-line screen recording](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-screen-recording)
- [MediaLibrary resource access tool](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/mediatool)
- [native AVScreenCapture API](https://developer.huawei.com/consumer/cn/doc/harmonyos-references/capi-native-avscreen-capture-h)

The project owns the device selector, lease, unlock precondition, scenario, page, coordinates, timings, and
artifact path. The generic runner must not invent them. Use a unique MP4 filename because `mediatool query`
can return multiple assets with the same display name.

The HDC target/IP identifies only the live connection. Before capture, record a stable device alias/model,
fold state, orientation, and effective window/display pixel dimensions. Partition artifacts by those fields,
not by IP or IP suffix. If folding, unfolding, rotating, or resizing occurs inside the recording, record the
ordered source and target state checkpoints in `context.stateSequence`; do not compare a frame with layout
or coordinates captured under another checkpoint.

Example manifest shape:

```json
{
  "schemaVersion": 1,
  "name": "project-transition-roundtrip",
  "target": "FULL_CONNECTED_TARGET",
  "authorizedTarget": "FULL_CONNECTED_TARGET",
  "artifactDir": "/absolute/artifacts/stable-lab-alias__device-model/unfolded/portrait-1260x2720/project-transition-roundtrip/run-001",
  "recordingFileName": "unique_transition_recording.mp4",
  "timeoutMs": 86400000,
  "warmupMs": 500,
  "idleRecordMs": 0,
  "display": {
    "widthPx": 1260,
    "heightPx": 2720
  },
  "actions": [
    {
      "name": "open-from-layout-confirmed-source",
      "uiInput": ["click", "1000", "1900"],
      "pauseAfterMs": 1000
    },
    {
      "name": "return-to-source",
      "uiInput": ["keyEvent", "Back"],
      "pauseAfterMs": 1500
    }
  ],
  "context": {
    "project": "project-name",
    "codeIdentity": "git-sha-or-build-id",
    "page": "scenario-and-data-anchor",
    "deviceAlias": "stable-lab-alias",
    "deviceModel": "device-model",
    "foldState": "unfolded",
    "orientation": "portrait",
    "resolution": "1260x2720",
    "notes": "source and destination acceptance conditions"
  }
}
```

`warmupMs` is deliberately before the first input. The recorder then stays active through every action and
the final `pauseAfterMs`; this preserves source, forward transition, destination, return transition, and
settled source in one ordered stream. Do not implement the sequence as “capture before” and “capture after.”

Run validation before device access:

```bash
node <skill-dir>/scripts/capture_transition_recording.mjs manifest.json --validate-only
```

Run the same manifest through the active repository's required device lease wrapper. The script assumes
the repository gate has already established an unlocked, awake device and a verified timeout override. It
still revalidates the exact Connected target and power state before recording.

## MediaLibrary race

Stopping the recorder can make a matching MediaLibrary URI visible before the source file is readable.
`mediatool recv` can also emit a textual `[FAIL]` while returning process exit code 0. Therefore the runner:

1. retries the exact-name query for a bounded interval;
2. normalizes a full `file://media/Photo/.../...mp4` URI to the asset URI accepted by `mediatool recv`;
3. retries export to a fresh `/data/local/tmp/<recording-name>` path;
4. treats `[FAIL]` as failure regardless of exit code;
5. downloads and validates a non-empty MP4;
6. deletes only the original MediaLibrary asset and verifies the unique name is absent, then
   removes its temporary export.

## Decode and review

Install `ffmpeg`, `ffprobe`, Python, and Pillow with WebP support when absent, then run:

```bash
bash <skill-dir>/scripts/extract_recording_frames.sh \
  <recording.mp4> <new-output-dir> [sheet-columns] [sheet-rows]
```

The output contains:

- `video-metadata.json`: codec, dimensions, duration, nominal/average rates, and decoded frame count;
- `frame-metadata.json`: original key-frame, PTS, PTS time, and picture type metadata;
- `frame-timeline.tsv`: zero-based decoded frame index mapped to original PTS/time;
- `frames/frame_000000.webp` and following: every decoded video frame, without temporal resampling;
- `contact-sheets/contact-sheet_001.jpg` and following: ordered, numbered full-frame previews;
- `contact-sheets/index.tsv`: each sheet's inclusive frame-index range;
- `summary.txt`: counts and important paths.

Frames are encoded directly as lossless WebP from the RGB stream. Older PNG frames remain readable by the contact sheet tool.
Extraction uses passthrough frame timing and the demuxer time base, as described in the
[FFmpeg options reference](https://ffmpeg.org/ffmpeg.html#Advanced-options). It does not rewrite timestamps
with `setpts=N`, which generated non-monotonic output timestamp warnings for the observed VFR sample.

Review contact sheets in filename order, then inspect suspicious frames at full resolution. Require the first
and last settled states and the full affected transition to be present. Do not infer capture order from file
modification time.

Before making geometry claims, match the recording, original frames, screenshots, and layout dumps by stable
device identity and the same `stateSequence` checkpoint. A shared HDC target/IP is not a match. Missing or
different fold state, orientation, or effective dimensions downgrades the material to a qualitative clue;
do not infer offsets by rescaling it.

## Show motion to the user

- 向用户展示转场、滚动或其他动态效果时，优先把已有的连续录屏剪成一段可直接播放的整屏慢放，使用短动图或内嵌视频。可从原速的五分之一试起，按动作的可读性调整。
- 保留原画面的比例、动作前后的短暂停留，以及需要同时观察的元素。比如展示卡片展开和键盘收起时，两者全程同框。配一句话指出应该看哪里。
- 慢放从原片生成，沿用帧序并等比拉长原始帧间隔，注明慢放倍率。原始录屏、连续帧截图和局部截图供取证与精确复核，用户点名要这些材料时再直接提供。计时以原片为准。

## Limits

HarmonyOS `OH_AVScreenCapture_SetMaxVideoFrameRate` currently documents a maximum of 60 FPS and says the
actual rate remains device-limited. System-recorder MP4 output can be variable-frame-rate: static spans may
contain fewer frames while active motion has much shorter PTS intervals. Therefore:

- “every frame” means every frame encoded in the recording, not every 90/120 Hz display refresh;
- average FPS over the entire file is not the transition's instantaneous cadence;
- do not manufacture missing frames with a constant-FPS filter;
- retain original PTS metadata beside extracted images;
- use application-side frame callbacks or a platform trace when the question requires compositor-level or
  node-geometry proof.
