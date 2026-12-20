# Protocol manifest

Reuse one source manifest per independently reusable acceptance scenario. Update it in place for
navigation, retries, corrections, and resumed work. The runner owns command construction and trace
cleanup; the manifest owns project- and device-specific state. New run receipts do not constitute new
scenario inputs, and a new artifact directory does not require a new source manifest.

```json
{
  "schemaVersion": 1,
  "name": "project-scenario-orientation",
  "target": "FULL_CONNECTED_TARGET",
  "authorizedTarget": "FULL_CONNECTED_TARGET",
  "hdc": "/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc",
  "artifactDir": "/absolute/path/to/artifacts/stable-lab-alias__device-model/unfolded/landscape-2560x1600/project-scenario",
  "runId": "run-001",
  "display": {
    "widthPx": 2560,
    "heightPx": 1600
  },
  "context": {
    "project": "project-name",
    "codeIdentity": "git-sha-or-build-id",
    "page": "scenario-name",
    "deviceAlias": "stable-lab-alias",
    "deviceModel": "device-model",
    "foldState": "unfolded",
    "orientation": "landscape",
    "resolution": "2560x1600",
    "notes": "fixed data and UI state"
  },
  "preflight": [
    {
      "name": "wake",
      "hdcArgs": ["shell", "power-shell", "wakeup"]
    }
  ],
  "measurement": {
    "trace": {
      "bufferKb": 262144,
      "categories": ["ace", "animation", "app", "ark", "freq", "graphic", "load", "sched", "window"],
      "remotePath": "/data/local/tmp/example-run-001.htrace",
      "localFile": "trace.htrace"
    },
    "hilog": {
      "hdcArgs": ["shell", "hilog"],
      "localFile": "hilog.txt"
    },
    "actions": [
      {
        "name": "content-fling-down",
        "uiInput": ["fling", "2100", "1300", "2100", "450", "10000"],
        "pauseAfterMs": 500,
        "timeoutSeconds": 30
      },
      {
        "name": "content-fling-up",
        "uiInput": ["fling", "2100", "450", "2100", "1300", "10000"],
        "pauseAfterMs": 500,
        "timeoutSeconds": 30
      }
    ]
  },
  "postflight": []
}
```

## Rules

- `target` and `authorizedTarget` must be the same full target. Resolve shorthand before writing the
  manifest. They are volatile connection fields, not a durable device identity. Never use an IP address,
  port, or IP suffix as the only device name or artifact partition.
- `display` is required. All explicit coordinates must remain inside its pixel bounds.
- `hdc` must match the trusted absolute `HDC` environment value or the runner’s macOS fallback path.
  On another host or DevEco install, set `HDC` in the calling environment and use the same exact
  absolute value in the manifest, or omit the manifest field. The manifest cannot select a binary.
- `artifactDir` is the stable **scenario** directory: an absolute path under the device-identity
  partition, reused across runs. It must not be a symlinked path component.
- `runId` is an optional single-segment run label (letters, digits, `.`, `-`, `_`). When present the
  runner writes evidence into `artifactDir/runId`, so repeated runs of one scenario nest under a single
  scenario directory instead of each run creating a new top-level directory. The run directory must not
  already exist. Omit `runId` only for a one-off protocol; the default (no `runId`) writes directly into
  `artifactDir`, which must then be new.
- Keep the scenario `artifactDir` stable and put run labels in `runId`. Re-read the same source file;
  do not create dated source copies for ordinary navigation or retries. Automatic run snapshots remain
  historical evidence and must not be used to seed another chain of source manifests.
- `runId` scopes runner-owned outputs such as metadata, trace and hilog. Explicit local destinations
  inside `hdcArgs` (for example `file recv`) remain literal argv; set them to absolute paths inside the
  effective `artifactDir/runId` directory when updating a run. A bare `layout.json` goes to the process
  working directory, not automatically into the artifact directory.
- Do not delete historical screenshots, recordings, traces or other evidence merely to reduce the
  manifest count. Evidence retention is a separate project decision with its own authorized scope.
- `context` must contain non-empty `project`, `codeIdentity`, `page`, and `orientation` fields. Device
  evidence must also record `deviceAlias`, `deviceModel`, `foldState`, and the effective pixel resolution.
  Use `folded`, `unfolded`, `half-folded`, or `not-applicable`; use `unknown` only when the state cannot be
  established, and do not use such a sample for fold-state geometry conclusions.
- Partition new artifacts by stable device identity and visible state, for example
  `<device-alias>__<model>/<fold-state>/<orientation>-<width>x<height>/<scenario>/<run-id>`. Do not put an
  HDC target/IP in place of the device identity. A changed IP with the same confirmed identity and state
  does not create a new visual device; a changed identity, fold state, orientation, or effective size does.
- When one protocol changes orientation, fold state, or effective window/display size, add an ordered
  `context.stateSequence`. Each checkpoint records a scenario name, fold state, orientation, width, and
  height. Name the state partition `<source-state>_to_<target-state>`. Geometry comparisons must use the
  matching checkpoint; do not scale coordinates from a different device state merely because the HDC
  target or IP suffix matches.

  ```json
  "stateSequence": [
    {
      "name": "source",
      "foldState": "unfolded",
      "orientation": "portrait",
      "widthPx": 1600,
      "heightPx": 2560
    },
    {
      "name": "return-target",
      "foldState": "unfolded",
      "orientation": "landscape",
      "widthPx": 2560,
      "heightPx": 1600
    }
  ]
  ```
- `uiInput` is an argv array, never a shell string.
- `repeat` defaults to 1; `intervalMs` defaults to 0; `timeoutSeconds` defaults to 30.
- `intervalMs` pauses only between repeats of the same action. `pauseAfterMs` defaults to 0 and pauses
  after that action before the next action. Represent alternating protocols as an ordered action list;
  duplicate the validated down/up pair to the required cycle count instead of converting it to one
  repeated direction.
- A measurement action must be typed `uiInput`; raw `hdcArgs` is allowed only in preflight/postflight.
- `measurement.actions: []` is valid for an observation-only or wake/timeout gate protocol. Do not inject
  a dummy tap/swipe just to satisfy the schema. Empty actions still run preflight/postflight and preserve
  target validation, lease requirements and metadata; command success is not a state assertion.
- Optional `stepLength` is the final `fling` or `dircFling` item. It is rejected unless the same action
  also contains `"stepLengthValidated": true`.
- `trace.localFile` and `hilog.localFile` are relative to `artifactDir`.
- `capture_transition_recording.mjs` accepts an optional top-level `hilog` object for an
  observation-only recording: `{"hdcArgs":["shell","hilog"],"localFile":"hilog.txt"}`.
  The runner starts it after read-only preflight, before ability launch, stops it through the
  recording cleanup path, and saves its hash and byte count in `summary.json`. Other hilog
  arguments and path-like output names are rejected.
- `run-metadata.json` stores the copied manifest SHA-256, runner SHA-256, and a measurement-protocol
  hash. That hash includes target, display, typed measurement actions, timing, trace categories, and
  buffer size, but deliberately excludes scenario context and local/remote output filenames. Match the
  saved context separately before comparing runs.
- Historical artifacts lacking stable device identity, fold state, or effective dimensions may remain as
  qualitative clues. They cannot prove cross-run coordinates, scale, shape, or transition endpoints.
- Keep app navigation, screenshots, layout dumps, and data preparation in `preflight` or `postflight`,
  not inside `measurement.actions`. Postflight runs from the cleanup path on success or failure.
- A successful HDC exit code is not a UI assertion. Save a current preflight anchor and verify the
  postflight visible state plus the expected trace marker count. Reject A/B samples whose pagination or
  loaded-page state differs even when the command sequence is identical.
- Pass repository-specific authorization or lease evidence around the runner. Do not encode or bypass
  another project's lease mechanism in this generic skill.

## Single captures

In preflight or postflight, use these actions for a single full-screen PNG or the tail of a
running application's HiLog:

```json
{ "name": "current-screen", "captureEvidence": { "kind": "screenshot", "localFile": "screen.png" } }
```

```json
{ "name": "recent-app-logs", "captureEvidence": { "kind": "log", "localFile": "recent.txt",
  "bundleName": "com.example.app", "tail": 100 } }
```

Each action runs once and writes a new file inside the run directory. Log tails accept 1–1000
lines and default to 100. An empty snapshot can occur when the running process has no retained
entries. Use the existing measurement logging for continuous capture or command-specific filters.

The default `backend: "auto"` tries `devecocli ui screenshot` or `devecocli log` first when
`devecocli` is on PATH and the verified HDC is in a standard Studio/CLT SDK. The CLI receives
that SDK root and the exact verified target. On unavailable commands, failures or invalid
output, the runner records the attempt and uses HDC for that capture. Use `backend: "hdc"`
or `backend: "deveco"` when comparing results or isolating a backend. Both choices use the
same host, target and project lease rules as every other device action. DevEco CLI 1.3.1-stable
was checked on macOS with a physical API 26 target. See [DevEco CLI commands](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-deveco-cli-options/).

Raw HDC actions retain their recorded command and output semantics. Use them for raw layouts,
explicit displays, system state and measurement where those semantics are part of the evidence.

## Invocation

Follow the HDC execution boundary in `harmony-mandatory-preflight`. Both commands below discover
the live target, including `--dry-run`. If the project provides a checked protocol entrypoint,
use it for validation and execution as documented by the project.

Validate first. This checks the live target read-only but performs no device writes:

```bash
python3 <skill-dir>/scripts/run_device_protocol.py protocol.json --dry-run
```

Then run through the active repository's required wrapper. Example shape only:

```bash
<project-device-lease-wrapper> -- python3 <skill-dir>/scripts/run_device_protocol.py protocol.json
```

Use `--recover` only to close a recorded active trace owned by the exact target and artifact
directory declared in the manifest. It is mutually exclusive with `--dry-run`. The runner uses
`--trace_finish_nodump` if a run fails before a successful finish. A later receive or postflight
failure still fails the run and leaves the completed trace classified as finished.

Set `HARMONY_DEVICE_ARTIFACT_HASHES=0` only for workflows that must omit artifact hashing.
Target, manifest and action validation remain active. Artifact hashes are null and
`artifactHashesEnabled` is false in the run metadata.

## System PIN actions

Run from the active project root. The runner reads that project's Git-ignored
`.device-local/lockscreen.json` only when a system PIN prompt has been identified. Use
`--lockscreen-file <path>` if the project stores it elsewhere. Keep the file private (`0600`) and enter
the device PIN as a JSON string to preserve leading zeroes. An empty string means unconfigured.

```json
{
  "lab-device": { "model": "DEVICE-MODEL", "password": "" }
}
```

Match `context.deviceAlias` against the file and `context.deviceModel` against the live device model.
The lease and live-target rules still apply. Keep the PIN in the local file. The action receipt records a
single redacted input event and omits the PIN, digit count, keypad coordinates and keycodes.

- Add `"screenUnlock": {"swipe": ["X1", "Y1", "X2", "Y2", "VELOCITY"]}` to a named preflight
  action. Supply the confirmed neutral-region swipe for the current device and orientation. The runner
  wakes the device, dismisses the lock screen if needed, enters the PIN if prompted, and confirms
  both unlock and the requested awake timeout. Set numeric `timeoutMs` for a project-specific override
  and `"requirePin": true` when the acceptance criterion requires actual PIN entry.
- Pair `screenUnlock` with a named postflight action using `"restoreScreenTimeout": true`. It
  restores the original override, or the default if no override existed, and verifies the readback.
- For system reauthentication after navigation (such as a password manager prompt), use a named
  preflight action with `"systemPin": {"window": "FOCUSED_WINDOW_NAME", "bundle": "com.ohos.SYSTEM_BUNDLE"}`.
  Confirm both from the actual system prompt first. Assert the expected destination in the next action
  or from the scenario's evidence. The local device PIN is for system verification.

The runner uses current keypad bounds when the focused system window exposes ten unambiguous digit
keys. If the keypad is hidden, the SceneBoard lock screen can still expose
`BouncerView_Screen_Lock_Home` and `screenLock_Text_enterPsd`. Both markers together in the
focused `com.ohos.sceneboard` lock window identify a PIN prompt for UiTest numeric key events.
Use the resulting window transition and PowerManager readback as proof. The platform privacy behavior
is described in [Huawei's screenshot and privacy guide](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/screenshot-and-privacy-mode).
