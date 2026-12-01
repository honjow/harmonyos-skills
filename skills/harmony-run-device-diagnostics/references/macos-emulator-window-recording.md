# macOS recording of a HarmonyOS Emulator window

Use this fallback when the authorized target is a macOS-hosted HarmonyOS Emulator and the guest system
recorder cannot produce usable video. It records the visible host window; it does not replace the project's
device authorization, lease, checked manifest, foreground identity, or viewport gates. Keep app-specific
routes, addresses, coordinates, timings, and artifact bindings in the project.

## Select a live window

Resolve the current main Emulator window with `CGWindowListCopyWindowInfo`, retaining its owner, window ID,
layer, onscreen state, and bounds. IDs are volatile: do not reuse one after the Emulator restarts or its
window changes. Require one intended visible main window, rather than selecting the first matching row.
For multiple emulators, reconcile the selected host window with the authorized guest before proceeding.

A read-only Swift probe can use this shape (adapt the owner name to the actual installed emulator):

```swift
import Foundation
import CoreGraphics
let windows = CGWindowListCopyWindowInfo(.optionOnScreenOnly, kCGNullWindowID)
  as? [[String: Any]] ?? []
let selected = windows.filter {
  ($0[kCGWindowOwnerName as String] as? String) == "Emulator" &&
  ($0[kCGWindowLayer as String] as? Int) == 0
}.map { window in
  var result: [String: Any] = [:]
  for key in [kCGWindowNumber, kCGWindowOwnerName, kCGWindowBounds,
              kCGWindowLayer, kCGWindowIsOnscreen] {
    result[key as String] = window[key as String]
  }
  return result
}
let data = try JSONSerialization.data(withJSONObject: selected, options: .prettyPrinted)
print(String(data: data, encoding: .utf8)!)
```

Host bounds are desktop points, not guest pixels or necessarily encoded video dimensions. Bind the
guest's actual foreground bundle/root and effective viewport separately through the checked protocol.
Do not derive guest tap coordinates by scaling a host recording or by guessing the phone-frame margins.

## Capture one continuous declared route

On the verified macOS installation, this command creates a bounded MOV:

```bash
/usr/sbin/screencapture -v -V "$record_seconds" -l "$window_id" -x "$movie"
```

- `-v` records video; `-V` sets the finite duration; `-l` selects the live window.
- `-x` suppresses capture sounds. Omitting `-g`, `-G`, and `-A` avoids microphone/system audio capture.
- Do not silently fall back to whole-desktop capture. The window recording may include the emulator
  frame and toolbar; retain the full original and document any crop used for review.
- Confirm local flag support and macOS capture permission. A denied capture is a host-capture failure,
  not guest disconnection or app failure; use the normal permission path without bypassing it.

Resolve the route and validate its manifest before starting. Reuse the project's checked protocol
entrypoint, including its mandatory dry-run and active lease. Start the recorder before the first input
and keep it active through all declared actions and destination settling. Choose a duration that covers
the entire route, including protocol setup and a source-state lead-in; do not join separate endpoint
captures into purported continuous evidence.

For a project whose checked entrypoint accepts the following arguments, the orchestration is:

```bash
/usr/sbin/screencapture -v -V "$record_seconds" -l "$window_id" -x "$movie" \
  > "$recorder_stdout" 2> "$recorder_stderr" &
recorder_pid=$!
# After the declared recorder lead-in, run the known route without per-click inspection.
if "$protocol_entrypoint" --device "$target" --lease "$lease_id" "$manifest" \
  > "$protocol_log" 2>&1; then
  protocol_status=0
else
  protocol_status=$?
fi
if wait "$recorder_pid"; then
  recorder_status=0
else
  recorder_status=$?
fi
```

The example assumes scenario-owned variables and the matching repository CLI. Save recorder/process and
protocol start/end timestamps, both exit statuses, exact argv, window metadata, manifest hash, source/kit
revision, installed artifact hash, and guest-state checkpoints in the project's capture ledger. Recorder
launch time is not proof that video frames had started; verify source-state coverage from the file.

## Validate, extract, and review

Check that the original MOV is nonempty and decodable, that its dimensions and duration are plausible, and
that actual source, motion, and settled destination states are present. Exit status 0 or a decodable file
alone is insufficient. Use the existing extractor for MOV as well as MP4:

```bash
bash <skill-dir>/scripts/extract_recording_frames.sh \
  <original.mov> <new-frame-output-dir> [sheet-columns] [sheet-rows]
```

Retain the original movie, hash, original PTS timeline, every decoded frame, and ordered contact sheets.
Review the full affected transition, then enlarge suspicious frames. State the reviewed range accurately;
viewing a few endpoints is not reviewing every frame. Never resample to constant FPS or interpolate
missing frames to make the motion appear smooth.

Check capture integrity as well as product pixels. Unexpected changes to fixed text, icons, window borders,
or toolbar content are a reason to investigate the recording/decoding channel before attributing a flash,
missing image, or deformation to app code. Compare a raw guest screenshot or an independent playback/decode
at the matching state, and compare the original image pixels when previews disagree. A preview impression
alone cannot establish decoder corruption. If transient integrity remains unresolved, keep that observation
unaccepted. Do not
silently discard an anomalous frame, or explain it away merely because the final state looks correct.

For before/after or Legacy/shared comparisons, match guest identity, viewport, orientation, fold/window
state, content/page, source geometry, and route. A host window ID or the same HDC connection is insufficient.
If source coordinates differ, narrow the claim to a supported endpoint/ownership comparison rather than
claiming pixel-matched trajectory or launch-latency parity.

## Evidence limits

The host capture has variable sampling cadence and its own processing overhead. It supports only the
visible continuity actually retained in a channel whose integrity has been checked. Average movie FPS is
not app rendering FPS; every encoded frame is not every compositor refresh. Do not claim 60/120 FPS,
physical-device performance, or absence of unobserved flashes from this method. Use the project's platform
trace or frame instrumentation for scheduling and performance claims. A successful emulator recording does
not accept other apps, layouts, loading states, or physical targets.
