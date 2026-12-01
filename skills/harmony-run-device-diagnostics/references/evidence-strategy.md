# Choose evidence for the question

Read this when diagnosing a device issue, repeating a functional path, or deciding whether another
screenshot/layout/log capture will resolve uncertainty. Device authorization and execution continue to
use the existing skill workflow and project lease; this guide adds no second device entrypoint.

## Route by the fact to establish

| Question | First evidence | Escalation when still unresolved |
| --- | --- | --- |
| Did navigation, selection, or a page change occur? | UiTest component IDs, relevant properties, route anchor and explicit postcondition | Focused layout, then screenshot if the visual state is uncertain |
| Which container owns a gap, inset, or overlap? | Bounds and parent hierarchy, current scaffold/source, ArkUI Inspector properties | Matching whole-page screenshot for actual appearance; Inspector for clipping/transforms absent in dumpLayout |
| Why did progress or another state fail to refresh? | State owner and event sequence, targeted logs or debugger, followed by the affected UI property | Small diagnostic probe only if the existing observations cannot distinguish hypotheses |
| Why did loading, authentication, or a request stall? | Request/session phases and errors; decoding/display completion where relevant; DOM/CDP for ArkWeb | Bounded correlated logs and a failure screenshot; preserve the failed session before reset |
| Why is an interaction slow, frozen, or memory hungry? | Profiler/HiTrace, targeted metrics and fault logs | Correlate the affected interval with input/render events |
| Does an animation flash, jump, clip, or hand off incorrectly? | Continuous normal-speed video with original frame timestamps | Targeted frame geometry and trace; use the existing recording guide |

A node's presence is not proof of successful image decoding, visible pixels, or correct content. A
business-state observation is not proof that the UI reflects it. Choose an independent UI postcondition
where the behavior is user-visible. Layout bounds do not fully describe paint transforms or occlusion.

## Functional paths: observe, act, wait, assert

Prefer existing project UiTest tests for stable paths; use exploratory tools for an unfamiliar page.
For an installed app without a suitable native test, use the optional
[semantic session adapter](semantic-session.md) with a project-owned Python scenario.
Do not build a second test framework around the trace runner: its typed actions and exit status do not
implement semantic selectors or business assertions.

- Establish the current app/page and the relevant content anchor once. Use stable component IDs and
  container relationships. Require an unambiguous match; do not resolve duplicate controls by arbitrary
  index. Text is useful when it is stable within the selected locale and container.
- Reacquire a component after navigation/rebuild. Use current bounds for gestures and coordinate input.
- Run known actions contiguously. Observe lightweight properties at behavior boundaries; do not insert
  a complete screenshot/layout/log bundle after each ordinary tap.
- Replace readiness sleeps with bounded condition waits where the condition is observable. Record the
  expected condition, timeout, elapsed time and last observed value. Keep short input pacing or animation
  timing only when it belongs to the actual scenario. Avoid concurrent UiTest API calls.
- A condition that is initially false may be polled until its deadline; an API/transport error is not the
  same as a false condition. Report it separately instead of swallowing every exception and retrying.
- For unchanged-state assertions, observe the relevant action completion or a scenario-specific interval;
  a single immediate equality check can miss a delayed update. State why that interval is sufficient.
- On failure, stop the dependent actions, retain the last valid checkpoint, and collect only the channels
  needed to distinguish the next hypotheses. Failure capture must not replace the original assertion
  error. Preserve original failure evidence even if the declared recovery later succeeds.

For example, a preview retry may need three separate assertions: failure indicator disappears, the
preview reaches its existing decoded/displayed signal, and the source page stays unchanged. A subsequent
thumbnail selection must then change the page. Keep product IDs and conditions in the project test.

## Capture policy and reading policy

Choose the capture schedule per scenario rather than imposing one global screenshot setting:

- Functional replay: retain the precondition and decisive result needed by the task; intermediate success
  steps normally return compact assertions. Capture the failed state when an assertion or wait fails.
- Static visual work: capture the relevant whole-page states with matched viewport/content; inspect them.
- Motion work: record the entire affected transition. Two endpoint screenshots cannot establish motion.
- Performance: keep screenshots, layout dumps, Inspector refresh and heavy probes outside the measurement
  window. If instrumentation changes between runs, disclose it and do not claim a clean A/B comparison.

A test framework may automatically save images for its report. That does not require the agent to open
every success image. Read the compact result first, then the specific artifacts needed for the claim.
Conversely, a visual acceptance claim requires actually inspecting its images/video.

Measure the capture costs before optimizing one channel. A full `dumpLayout` can cost more than a
screenshot; replacing each screenshot with a full tree can increase device latency. Prefer direct
component/property reads in an existing UiTest session for known functional conditions. Offline layout
summaries reduce reading/context volume, not the cost of collecting the original tree.

When a layout is still needed, choose its property/window scope. Official UiTest `-a` adds styling and
extra attributes; `-b <bundle>` and `-w <windowId>` restrict the captured window scope. For ID/bounds-only
questions, use a basic dump; retain expanded attributes when investigating styling. On the verified
VDE-AL00 Detail page, three captures per profile measured medians 5.61 s (`-a`), 1.10 s (basic), and 1.03 s
(basic + bundle). All 154 application nodes retained the same core fields and hierarchy in that sample.
The old 3–5.8 s samples used `-a`; do not generalize them to basic dumps or other pages/devices.
The external [harmony-next](https://github.com/linhay/harmony-next.skills) skill includes
`scripts/device_ui_action.py`. Check the installed version’s help before using optional flags such
as `--layout-profile styled` for font/style extraAttrs or `--layout-bundle <bundle>` for scope. Screenshots remain
whole-display. The protocol runner can express the same flags in a project manifest. Bundle-scoped trees
omit other windows, so use whole-display/window evidence for system overlays or foreground ambiguity.
See [official dumpLayout options](https://github.com/openharmony/docs/blob/master/zh-cn/application-dev/application-test/uitest-guidelines.md#获取控件树).

Use the upstream helper’s before/after bundles for bounded discovery only where the project permits
that entrypoint. Reuse native UiTest or the project protocol for known paths. Python Hypium also records step screenshots; adopting it alone does
not demonstrate an efficiency gain. Retain existing project UiTest infrastructure where it suffices.

## Read a saved layout without opening a screenshot

Use `scripts/inspect_layout.py` in this skill. It is offline, uses Python's standard library, writes JSON
to stdout, and never runs HDC. With no selectors it returns counts and node types, without page text.

```bash
python3 <skill-dir>/scripts/inspect_layout.py <saved-layout.json> --bundle <bundle>
python3 <skill-dir>/scripts/inspect_layout.py <before.json> --compare <after.json> \
  --bundle <bundle> --within-id <container-id> --id <component-id>
```

`--id` and `--type` are repeatable exact matches. `--within-id` selects descendants, not the container
itself. `--include-text` exposes only the selected nodes' `text`; enable it only when that text is needed
and appropriate to read. This is output minimization, not a credential redaction guarantee.

The helper reads UiTest `attributes`/`children` nodes and flat nodes with `children`. Other schemas fail
explicitly. It reports missing and duplicate matches instead of inventing matches; duplicate nodes are
not paired by index during comparison. At most 20 nodes per query are printed, with the full match count
and an explicit truncation flag. Missing/empty properties remain unknown, not false.

Exit 0 means the files were inspected, not that a product assertion passed. The result contains saved
observations; same capture bounds do not prove matching device identity, fold state or scenario. Match
the existing manifests/context before interpreting geometry differences. An absent node only means it
was absent from that capture, not from the source code or an offscreen/virtualized component tree.

## Evaluate an improvement

Use a small set of existing representative scenarios before making the new workflow default. Keep the
build, data, device state, start/end checkpoints and required evidence equivalent. Separate functional,
layout and motion outcomes. Do not turn one successful functional replay into visual acceptance.

Record the quantities that explain the proposed improvement: elapsed time, device command/tool round
trips, waits/timeouts, failed attempts, captured artifacts and actually inspected images. Do not create
instrumentation merely to fill every metric. Label static estimates and historical replay separately
from fresh device measurements. Fewer screenshots is a cost result, not an acceptance result.

Keep resulting project scenarios in the project. Promote only the reusable, demonstrated decisions into
this skill. A skill/document change and an offline helper test do not close a pending live-device pilot.

## Platform references

- [UiTest](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/uitest-guidelines)
- [Python Hypium](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/hypium-python-guidelines)
- [ArkUI Inspector](https://developer.huawei.com/consumer/cn/doc/harmonyos-guides/ide-arkui-inspector)

Inspector has richer properties, state and window-event views than a plain dump. Check the installed
IDE/system and signing prerequisites before using a feature; the documented GUI is not a promise of a
stable headless API. Use `harmony-next` for version-specific API lookup and its existing CDP/trace tools.
