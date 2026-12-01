# Batch a known functional path in one semantic session

Use this optional backend when an installed app has stable unique IDs and rebuilding a project UiTest
HAP would be unnecessary. Prefer existing native project UiTest tests when they already cover the task.
This is a small hmdriver2 adapter, not a second test language. The project owns its Python scenario,
selectors, assertions and output directory. The existing protocol runner owns wake gates, CLI evidence
and traces. Resolve the user's target live and run both under the project's lease, outside the sandbox.

## Runtime and execution

The adapter was verified with Python 3.14 and **hmdriver2==1.4.4** on a HarmonyOS device.
It requires Python 3.11+ and checks the exact driver version. Verify other device/API combinations
before using them for acceptance. Reuse the project's existing environment or create a local virtual
environment outside the skill library.

```bash
python3 -m venv <venv-dir>
<venv-dir>/bin/python -m pip install hmdriver2==1.4.4
```

After checking the target, lease, awake state and current page anchor, run the project-owned scenario
once. Pass the current HDC path, target, scenario context, project selectors and a new artifact
directory. Obtain selectors from the current app rather than copying another project's fixtures.

The adapter exposes `session(target, hdc_path)`, `unique(driver, {"id": id})` and
`wait_count(driver, {"id": id}, expected, timeout=4)`. The script must put the HDC executable directory in
its process PATH (hmdriver2 resolves `hdc` itself). Keep one session for the entire accepted sequence;
return compact checkpoints once, rather than asking the model to drive each action.

`unique` uses one component search, rejects zero/duplicate matches and binds that exact result.
The pinned adapter intentionally uses 1.4.4 private result retrieval to avoid its public count-then-find
double search; the package-backed tests check the selected handle and absence of a second search. `wait_count` records the condition,
last count and duration, performs no hidden retry sleeps, and propagates transport/API errors. A polling
deadline does not interrupt an in-flight RPC: this driver has a 20-second socket timeout. The measured
0.4-second negative polling budget returned at 0.515 seconds; do not claim hard real-time bounds.
Reacquire nodes after navigation. Read only the required property; `.info` issues many property RPCs.

## Compatibility facts established in the pilot

- **Do not call CLI `uitest dumpLayout` inside this semantic session.** On the tested device it broke the
  socket; the next query raised JSONDecodeError. Close the session first, then capture one failure layout
  using the protocol runner. Do not silently retry this as a missing component.
- hmdriver2 1.4.4 rebuilds `On#seed` for each selector keyword. Do not assume multiple keyword arguments
  form a conjunction; the adapter accepts one selector only. Use globally unique app IDs; a stable text
  selector is acceptable only with an independently established page and exactly one match.
- `Driver.current_app()` misreported Settings while current app layout and IDs were present. Use the
  project's current window/foreground evidence and app-specific page anchor instead.
- A partly clipped cover click returned without navigation in the pilot. The visible full card container
  succeeded. A match/click is insufficient; enforce the destination condition and stop on failure.
- Action methods retain the upstream 0.6-second pacing. Do not monkey-patch away animation/idle waits
  merely to improve a number. The measured improvement came from batching and avoiding full captures.

## Device resource ownership

The upstream driver restarts the generic `singleness` UiTest daemon and replaces `/data/local/tmp/agent.so`.
The adapter refuses an existing generic daemon. Use it only during an exclusive device lease with no
other native UiTest run. An existing inactive agent is moved to a unique same-device backup and restored
on exit, preserving its bytes and mode. The adapter removes only its own port forward and newly observed
generic daemon; this device required SIGKILL for that daemon. It attempts independent cleanup steps even
if one fails, preserving the original scenario error and reporting cleanup errors separately.

Unexpected process termination can prevent Python cleanup. Keep the lease until the recorded/observable
backup, owned service and port are reconciled; do not delete unrelated agents or forwards. A connectivity
failure is not permission to reset the host HDC server or another device.

## Results and scope

The pilot used matched starting and ending conditions and found a lower end-to-end cost from fewer
round trips and captures. This evidence covered path completion and layout properties. Image decoding,
paint, animation and scrolling quality need their own evidence.

Record startup, preconditions, per-action lookup/input, condition and geometry checks, cleanup and
total duration. Keep core-path time distinct from complete workflow time. The driver can pay an idle
wait in a later query: removing its host-side delay did not improve the tested total. Keep upstream
pacing until a supported alternative improves an equivalent path.

Read the exact installed driver sources when upgrading. Upstream OpenHarmony's FindWidgets waits for
UI stability. Its defaults help form a hypothesis, while closed device builds need local confirmation.

- [hmdriver2 upstream](https://github.com/codematrixer/hmdriver2)
- [OpenHarmony FindWidgets](https://github.com/openharmony/testfwk_arkxtest/blob/master/uitest/core/ui_driver.cpp)
- [OpenHarmony UiOpArgs](https://github.com/openharmony/testfwk_arkxtest/blob/master/uitest/core/ui_action.h)
