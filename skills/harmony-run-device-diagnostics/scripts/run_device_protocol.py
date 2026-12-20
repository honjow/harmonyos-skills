#!/usr/bin/env python3
"""Run a reproducible, manifest-driven HarmonyOS device diagnostic protocol."""

from __future__ import annotations

import argparse
import datetime as dt
import hashlib
import json
import os
from pathlib import Path, PurePosixPath
import re
import shutil
import signal
import stat
import subprocess
import sys
import tempfile
import time
from typing import Any
from uuid import uuid4

from check_artifact_space import GIB, require_space

ARTIFACT_HASHES_ENABLED = os.environ.get("HARMONY_DEVICE_ARTIFACT_HASHES", "1") != "0"


DEFAULT_HDC = "/Applications/DevEco-Studio.app/Contents/sdk/default/openharmony/toolchains/hdc"
UI_INPUT_OPS = {
    "click", "doubleClick", "longClick", "swipe", "drag", "fling", "dircFling",
    "keyEvent", "inputText", "text",
}
ROOT_KEYS = {
    "schemaVersion", "name", "target", "authorizedTarget", "hdc", "artifactDir", "runId",
    "display", "context", "preflight", "measurement", "postflight",
}
DISPLAY_KEYS = {"widthPx", "heightPx"}
ACTION_KEYS = {
    "name", "repeat", "intervalMs", "pauseAfterMs", "timeoutSeconds", "uiInput", "hdcArgs",
    "stepLengthValidated", "screenUnlock", "systemPin", "restoreScreenTimeout", "captureEvidence",
}
SYSTEM_ACTIONS = {"screenUnlock", "systemPin", "restoreScreenTimeout"}
MEASUREMENT_KEYS = {"trace", "hilog", "actions"}
TRACE_KEYS = {"bufferKb", "categories", "remotePath", "localFile"}
HILOG_KEYS = {"hdcArgs", "localFile"}
RESERVED_ARTIFACT_NAMES = {
    "protocol-manifest.json", "run-metadata.json", "state.json", "hilog.stderr.txt",
}
HITRACE_LIFECYCLE_ARGS = {"--trace_begin", "--trace_finish", "--trace_finish_nodump"}
TRACE_CATEGORY_PATTERN = re.compile(r"^[A-Za-z0-9_]+$")


MODEL = ['shell', 'param', 'get', 'const.product.model']
POWER = ['shell', 'hidumper', '-s', 'PowerManagerService', '-a', '-s']
WINDOW = ['shell', 'hidumper', '-s', 'WindowManagerService', '-a', '-a']
TIMEOUT = ['shell', 'power-shell', 'timeout']
INPUT = ['shell', 'uitest', 'uiInput']
PROMPT = re.compile(r'锁屏密码|设备密码|解锁密码|(?:screen lock|device) (?:password|pin)|passcode', re.I)

class ProtocolError(RuntimeError):
    pass


def now_iso() -> str:
    return dt.datetime.now(dt.timezone.utc).astimezone().isoformat()


def json_write(path: Path, value: Any) -> None:
    temporary = path.with_suffix(path.suffix + ".tmp")
    temporary.write_text(json.dumps(value, ensure_ascii=False, indent=2) + "\n",
                         encoding="utf-8")
    temporary.replace(path)


def sha256(path: Path) -> str | None:
    if not ARTIFACT_HASHES_ENABLED:
        return None
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def require_string(value: Any, label: str) -> str:
    if (not isinstance(value, str) or not value or "\n" in value or "\r" in value
            or "\0" in value):
        raise ProtocolError(f"{label} must be a non-empty single-line string")
    return value


def reject_unknown_keys(value: dict[str, Any], allowed: set[str], label: str) -> None:
    unknown = sorted(set(value) - allowed)
    if unknown:
        raise ProtocolError(f"{label} contains unknown key(s): {', '.join(unknown)}")


def require_int(value: Any, label: str, minimum: int | None = None,
                maximum: int | None = None) -> int:
    if isinstance(value, bool) or not isinstance(value, int):
        raise ProtocolError(f"{label} must be an integer")
    if minimum is not None and value < minimum:
        raise ProtocolError(f"{label} must be >= {minimum}")
    if maximum is not None and value > maximum:
        raise ProtocolError(f"{label} must be <= {maximum}")
    return value


def string_list(value: Any, label: str) -> list[str]:
    if not isinstance(value, list) or not value:
        raise ProtocolError(f"{label} must be a non-empty array")
    return [require_string(item, f"{label}[{index}]") for index, item in enumerate(value)]


def as_int(text: str, label: str) -> int:
    try:
        return int(text)
    except ValueError as exc:
        raise ProtocolError(f"{label} must be an integer string") from exc


def validate_velocity(text: str, label: str) -> None:
    value = as_int(text, label)
    if value < 200 or value > 40000:
        raise ProtocolError(f"{label} must be in the device-reported range 200..40000")


def validate_point(x: str, y: str, display: dict[str, int], label: str) -> None:
    x_value = as_int(x, f"{label}.x")
    y_value = as_int(y, f"{label}.y")
    if x_value < 0 or x_value >= display["widthPx"]:
        raise ProtocolError(f"{label}.x must be inside 0..{display['widthPx'] - 1}")
    if y_value < 0 or y_value >= display["heightPx"]:
        raise ProtocolError(f"{label}.y must be inside 0..{display['heightPx'] - 1}")


def validate_ui_input(args: list[str], action: dict[str, Any], label: str,
                      display: dict[str, int]) -> None:
    op = args[0]
    if op not in UI_INPUT_OPS:
        raise ProtocolError(f"{label}: unsupported uiInput operation {op!r}")

    if op in {"click", "doubleClick", "longClick"}:
        if len(args) != 3:
            raise ProtocolError(f"{label}: {op} requires x y")
        validate_point(args[1], args[2], display, label)
        return

    if op in {"swipe", "drag", "fling"}:
        allowed = {5, 6} if op != "fling" else {5, 6, 7}
        if len(args) not in allowed:
            raise ProtocolError(f"{label}: {op} requires x1 y1 x2 y2 [velocity]"
                                + (" [stepLength]" if op == "fling" else ""))
        validate_point(args[1], args[2], display, f"{label}.from")
        validate_point(args[3], args[4], display, f"{label}.to")
        if len(args) >= 6:
            validate_velocity(args[5], f"{label}.velocity")
        if len(args) == 7:
            as_int(args[6], f"{label}.stepLength")
            if action.get("stepLengthValidated") is not True:
                raise ProtocolError(f"{label}: stepLength requires stepLengthValidated=true")
        return

    if op == "dircFling":
        if len(args) not in {2, 3, 4}:
            raise ProtocolError(f"{label}: dircFling requires direction [velocity] [stepLength]")
        direction = as_int(args[1], f"{label}.direction")
        if direction not in {0, 1, 2, 3}:
            raise ProtocolError(f"{label}.direction must be 0, 1, 2, or 3")
        if len(args) >= 3:
            validate_velocity(args[2], f"{label}.velocity")
        if len(args) == 4:
            as_int(args[3], f"{label}.stepLength")
            if action.get("stepLengthValidated") is not True:
                raise ProtocolError(f"{label}: stepLength requires stepLengthValidated=true")
        return

    if op == "keyEvent" and len(args) not in {2, 3, 4}:
        raise ProtocolError(f"{label}: keyEvent requires one to three keys")
    if op in {"inputText", "text"} and len(args) < 2:
        raise ProtocolError(f"{label}: {op} requires text arguments")


def validate_action(raw: Any, label: str, display: dict[str, int],
                    allow_hdc_args: bool) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ProtocolError(f"{label} must be an object")
    reject_unknown_keys(raw, ACTION_KEYS, label)
    action = dict(raw)
    action["name"] = require_string(action.get("name", label), f"{label}.name")
    action["repeat"] = require_int(action.get("repeat", 1), f"{label}.repeat", 1, 1000)
    action["intervalMs"] = require_int(action.get("intervalMs", 0),
                                       f"{label}.intervalMs", 0, 600000)
    action["pauseAfterMs"] = require_int(action.get("pauseAfterMs", 0),
                                         f"{label}.pauseAfterMs", 0, 600000)
    action["timeoutSeconds"] = require_int(action.get("timeoutSeconds", 30),
                                            f"{label}.timeoutSeconds", 1, 3600)
    has_ui = "uiInput" in action
    has_hdc = "hdcArgs" in action
    system_actions = SYSTEM_ACTIONS.intersection(action)
    if "captureEvidence" in action:
        if has_ui or has_hdc or system_actions or not allow_hdc_args or action["repeat"] != 1:
            raise ProtocolError(f"{label}: captureEvidence runs once outside measurement as its own action")
        action["captureEvidence"] = validate_evidence(action["captureEvidence"], label)
        return action
    if system_actions:
        if len(system_actions) != 1 or has_ui or has_hdc:
            raise ProtocolError(f"{label}: select exactly one action")
        if not allow_hdc_args or action["repeat"] != 1:
            raise ProtocolError(f"{label}: system actions run once outside measurement")
        operation = system_actions.pop()
        options = action[operation]
        if operation == "restoreScreenTimeout":
            if options is not True:
                raise ProtocolError(f"{label}: restoreScreenTimeout must be true")
            return action
        if not isinstance(options, dict):
            raise ProtocolError(f"{label}.{operation} must be an object")
        if operation == "screenUnlock":
            reject_unknown_keys(options, {"swipe", "timeoutMs", "requirePin"}, label)
            swipe = string_list(options.get("swipe"), f"{label}.swipe")
            validate_ui_input(["swipe", *swipe], action, f"{label}.swipe", display)
            timeout = require_int(options.get("timeoutMs", 86400000), f"{label}.timeoutMs",
                                  1, 2147483647)
            require_pin = options.get("requirePin", False)
            if not isinstance(require_pin, bool):
                raise ProtocolError(f"{label}.requirePin must be a boolean")
            action[operation] = {"swipe": swipe, "timeoutMs": timeout, "requirePin": require_pin}
        else:
            reject_unknown_keys(options, {"window", "bundle"}, label)
            require_string(options.get("window"), f"{label}.window")
            bundle = require_string(options.get("bundle"), f"{label}.bundle")
            if not bundle.startswith("com.ohos."):
                raise ProtocolError(f"{label}.bundle must identify a system component")
        return action
    if has_ui == has_hdc:
        raise ProtocolError(f"{label} must contain exactly one of uiInput or hdcArgs")
    if has_hdc and not allow_hdc_args:
        raise ProtocolError(f"{label}: measurement actions must use typed uiInput, not raw hdcArgs")
    if has_ui:
        action["uiInput"] = string_list(action["uiInput"], f"{label}.uiInput")
        validate_ui_input(action["uiInput"], action, label, display)
    else:
        action["hdcArgs"] = string_list(action["hdcArgs"], f"{label}.hdcArgs")
        validate_hdc_args(action["hdcArgs"], label)
    return action


def validate_hdc_args(args: list[str], label: str) -> None:
    if any(item in {"-t", "--target"} for item in args):
        raise ProtocolError(f"{label}.hdcArgs may not override the resolved target")
    if "hitrace" in args and any(item in HITRACE_LIFECYCLE_ARGS for item in args):
        raise ProtocolError(f"{label}.hdcArgs may not control the HTrace lifecycle")


def safe_relative(value: Any, label: str) -> str:
    text = require_string(value, label)
    path = Path(text)
    if path.is_absolute() or len(path.parts) != 1 or text in RESERVED_ARTIFACT_NAMES:
        raise ProtocolError(f"{label} must be a non-reserved filename inside artifactDir")
    return text


def validate_evidence(raw: Any, label: str) -> dict[str, Any]:
    label += ".captureEvidence"
    if not isinstance(raw, dict):
        raise ProtocolError(f"{label} must be an object")
    kind = raw.get("kind")
    if kind not in ("screenshot", "log"):
        raise ProtocolError(f"{label}.kind must be screenshot or log")
    keys = {"kind", "localFile", "backend"}
    if kind == "log":
        keys.update(("bundleName", "tail"))
    reject_unknown_keys(raw, keys, label)
    local_file = safe_relative(raw.get("localFile"), f"{label}.localFile")
    suffix = ".png" if kind == "screenshot" else ".txt"
    if Path(local_file).suffix != suffix:
        raise ProtocolError(f"{label}.localFile must end in {suffix}")
    backend = raw.get("backend", "auto")
    if backend not in ("auto", "deveco", "hdc"):
        raise ProtocolError(f"{label}.backend must be auto, deveco, or hdc")
    options = {"kind": kind, "localFile": local_file, "backend": backend}
    if kind == "log":
        bundle = require_string(raw.get("bundleName"), f"{label}.bundleName")
        if re.fullmatch(r"[A-Za-z0-9_]+(?:\.[A-Za-z0-9_]+)+", bundle) is None:
            raise ProtocolError(f"{label}.bundleName must be an application bundle name")
        options.update(bundleName=bundle, tail=require_int(raw.get("tail", 100), f"{label}.tail", 1, 1000))
    return options


def validate_manifest(raw: Any, manifest_path: Path) -> dict[str, Any]:
    if not isinstance(raw, dict):
        raise ProtocolError("manifest root must be an object")
    reject_unknown_keys(raw, ROOT_KEYS, "manifest")
    manifest = dict(raw)
    if manifest.get("schemaVersion") != 1:
        raise ProtocolError("schemaVersion must be 1")
    manifest["name"] = require_string(manifest.get("name"), "name")
    manifest["target"] = require_string(manifest.get("target"), "target")
    manifest["authorizedTarget"] = require_string(
        manifest.get("authorizedTarget"), "authorizedTarget")
    if manifest["authorizedTarget"] != manifest["target"]:
        raise ProtocolError("authorizedTarget must exactly equal target")
    trusted_hdc = os.environ.get("HDC", DEFAULT_HDC)
    manifest["hdc"] = require_string(manifest.get("hdc", trusted_hdc), "hdc")
    if manifest["hdc"] != trusted_hdc:
        raise ProtocolError("hdc must match the trusted HDC environment/default path")
    if not Path(manifest["hdc"]).is_absolute():
        raise ProtocolError("hdc must be an absolute path")
    manifest["artifactDir"] = require_string(manifest.get("artifactDir"), "artifactDir")
    if not Path(manifest["artifactDir"]).expanduser().is_absolute():
        raise ProtocolError("artifactDir must be an absolute path")
    run_id = manifest.get("runId")
    if run_id is not None:
        run_id = require_string(run_id, "runId")
        if re.fullmatch(r"[A-Za-z0-9._-]+", run_id) is None or run_id in {".", ".."}:
            raise ProtocolError("runId must be a simple single-segment directory name")
        manifest["runId"] = run_id

    display = manifest.get("display")
    if not isinstance(display, dict):
        raise ProtocolError("display must be an object")
    reject_unknown_keys(display, DISPLAY_KEYS, "display")
    display = {
        "widthPx": require_int(display.get("widthPx"), "display.widthPx", 1, 100000),
        "heightPx": require_int(display.get("heightPx"), "display.heightPx", 1, 100000),
    }
    manifest["display"] = display

    for phase in ("preflight", "postflight"):
        values = manifest.get(phase, [])
        if not isinstance(values, list):
            raise ProtocolError(f"{phase} must be an array")
        manifest[phase] = [validate_action(item, f"{phase}[{i}]", display, True)
                           for i, item in enumerate(values)]

    measurement = manifest.get("measurement")
    if not isinstance(measurement, dict):
        raise ProtocolError("measurement must be an object")
    reject_unknown_keys(measurement, MEASUREMENT_KEYS, "measurement")
    actions = measurement.get("actions")
    if not isinstance(actions, list):
        raise ProtocolError("measurement.actions must be an array")
    measurement = dict(measurement)
    measurement["actions"] = [validate_action(item, f"measurement.actions[{i}]", display, False)
                              for i, item in enumerate(actions)]

    trace = measurement.get("trace")
    if trace is not None:
        if not isinstance(trace, dict):
            raise ProtocolError("measurement.trace must be an object")
        reject_unknown_keys(trace, TRACE_KEYS, "measurement.trace")
        trace = dict(trace)
        trace["bufferKb"] = require_int(trace.get("bufferKb", 65536),
                                         "measurement.trace.bufferKb", 1024, 1048576)
        trace["categories"] = string_list(trace.get("categories"),
                                           "measurement.trace.categories")
        for index, category in enumerate(trace["categories"]):
            if TRACE_CATEGORY_PATTERN.fullmatch(category) is None:
                raise ProtocolError(
                    f"measurement.trace.categories[{index}] must contain only letters, digits, or _")
        trace["remotePath"] = require_string(trace.get("remotePath"),
                                              "measurement.trace.remotePath")
        remote_path = PurePosixPath(trace["remotePath"])
        if (remote_path.parent != PurePosixPath("/data/local/tmp")
                or ".." in remote_path.parts):
            raise ProtocolError(
                "measurement.trace.remotePath must be a direct file under /data/local/tmp")
        trace["localFile"] = safe_relative(trace.get("localFile", "trace.htrace"),
                                            "measurement.trace.localFile")
        measurement["trace"] = trace

    hilog = measurement.get("hilog")
    if hilog is not None:
        if not isinstance(hilog, dict):
            raise ProtocolError("measurement.hilog must be an object")
        reject_unknown_keys(hilog, HILOG_KEYS, "measurement.hilog")
        hilog = dict(hilog)
        hilog["hdcArgs"] = string_list(hilog.get("hdcArgs", ["shell", "hilog"]),
                                        "measurement.hilog.hdcArgs")
        validate_hdc_args(hilog["hdcArgs"], "measurement.hilog")
        if hilog["hdcArgs"][:2] != ["shell", "hilog"]:
            raise ProtocolError("measurement.hilog.hdcArgs must start with shell hilog")
        hilog["localFile"] = safe_relative(hilog.get("localFile", "hilog.txt"),
                                            "measurement.hilog.localFile")
        measurement["hilog"] = hilog

    if trace is not None and hilog is not None and trace["localFile"] == hilog["localFile"]:
        raise ProtocolError("trace.localFile and hilog.localFile must be different")
    outputs = [item["localFile"] for item in (trace, hilog) if item is not None]
    for action in (*manifest["preflight"], *manifest["postflight"]):
        if "captureEvidence" in action:
            local_file = action["captureEvidence"]["localFile"]
            if local_file in outputs:
                raise ProtocolError(f"Multiple actions would write {local_file}")
            outputs.append(local_file)

    context = manifest.get("context", {})
    if not isinstance(context, dict):
        raise ProtocolError("context must be an object")
    for field in ("project", "codeIdentity", "page", "orientation"):
        require_string(context.get(field), f"context.{field}")
    unlock_count = sum("screenUnlock" in action for action in manifest["preflight"])
    pin_count = sum("systemPin" in action for action in manifest["preflight"])
    restore_count = sum("restoreScreenTimeout" in action for action in manifest["postflight"])
    if (any("restoreScreenTimeout" in action for action in manifest["preflight"])
            or any({"screenUnlock", "systemPin"}.intersection(action)
                   for action in manifest["postflight"])):
        raise ProtocolError("Use screenUnlock and systemPin in preflight and restoreScreenTimeout in postflight")
    if unlock_count > 1 or pin_count > 1 or restore_count != unlock_count:
        raise ProtocolError("Use at most one screenUnlock and one systemPin, with paired screen timeout restoration")
    if unlock_count or pin_count:
        for field in ("deviceAlias", "deviceModel"):
            require_string(context.get(field), f"context.{field}")
    manifest["context"] = context
    manifest["measurement"] = measurement
    manifest["_source"] = str(manifest_path.resolve())
    return manifest


def read_password(path: Path, alias: str, model: str) -> str:
    try:
        with os.fdopen(os.open(path, os.O_RDONLY | os.O_NOFOLLOW | os.O_NONBLOCK),
                       encoding='utf-8') as stream:
            info = os.fstat(stream.fileno())
            if not stat.S_ISREG(info.st_mode) or info.st_uid != os.getuid() or info.st_mode & 0o077:
                raise ProtocolError('lockscreen.json must be a private file owned by the current user')
            entries = json.load(stream)
    except (OSError, ValueError):
        raise ProtocolError('Cannot read the local lock-screen password file') from None
    entry = entries.get(alias) if isinstance(entries, dict) else None
    if not isinstance(entry, dict) or entry.get('model') != model:
        raise ProtocolError('The live device alias and model have no matching local password entry')
    password = entry.get('password')
    if not isinstance(password, str) or not password:
        raise ProtocolError(f'Fill {alias}.password in the local lock-screen password file as a string')
    return password


def nodes(node):
    attributes = node.get('attributes', {})
    yield attributes
    for child in node.get('children', []):
        yield from nodes(child)


def pin_keys(layout, display):
    keys = {}
    for node in layout:
        digit = node.get('text', '')
        if re.fullmatch(r'[0-9]', digit) is None or node.get('enabled') == 'false':
            continue
        bounds = re.fullmatch(r'\[(\d+),(\d+)\]\[(\d+),(\d+)\]', node.get('bounds', ''))
        if bounds is None:
            continue
        x1, y1, x2, y2 = map(int, bounds.groups())
        if not (x1 < x2 <= display['widthPx'] and y1 < y2 <= display['heightPx']):
            continue
        keys.setdefault(digit, set()).add(((x1 + x2) // 2, (y1 + y2) // 2))
    if len(keys) == 10 and all(len(points) == 1 for points in keys.values()):
        centers = {digit: next(iter(points)) for digit, points in keys.items()}
        if len(set(centers.values())) == 10:
            return centers
    return None


def focused_window(output):
    focus = re.search(r'^Focus window:\s*(\d+)', output, re.M)
    if focus:
        for line in output.splitlines():
            row = line.split()
            if len(row) > 9 and row[1] == '0' and row[3] == focus[1] and row[7].isdigit():
                return row[0], row[3], row[4]
    raise ProtocolError('Cannot identify the focused device window')


def power_state(output):
    timeout = re.search(r'^ScreenOffTime: Timeout=(\d+)ms(?:\s+OverrideTimeout=(\d+)ms)?', output, re.M)
    if not timeout:
        raise ProtocolError('Cannot read the device screen timeout')
    return bool(re.search(r'^Current State: AWAKE\b', output, re.M)), timeout[1], timeout[2]


def trim_output(value: str, limit: int = 8000) -> str:
    return value if len(value) <= limit else value[-limit:]


def comparable_protocol(manifest: dict[str, Any]) -> dict[str, Any]:
    measurement = manifest["measurement"]
    identity: dict[str, Any] = {
        "schemaVersion": manifest["schemaVersion"],
        "target": manifest["target"],
        "display": manifest["display"],
        "actions": [],
    }
    for action in measurement["actions"]:
        normalized: dict[str, Any] = {
            "name": action["name"],
            "uiInput": action["uiInput"],
            "repeat": action["repeat"],
            "intervalMs": action["intervalMs"],
            "pauseAfterMs": action["pauseAfterMs"],
            "timeoutSeconds": action["timeoutSeconds"],
        }
        if "stepLengthValidated" in action:
            normalized["stepLengthValidated"] = action["stepLengthValidated"]
        identity["actions"].append(normalized)

    trace = measurement.get("trace")
    if trace is not None:
        identity["trace"] = {
            "bufferKb": trace["bufferKb"],
            "categories": trace["categories"],
        }
    hilog = measurement.get("hilog")
    if hilog is not None:
        identity["hilog"] = {"hdcArgs": hilog["hdcArgs"]}
    return identity


def first_symlink_component(path: Path) -> Path | None:
    current = Path(path.anchor)
    for part in path.parts[1:]:
        current /= part
        if current.is_symlink():
            return current
    return None


class Runner:
    def __init__(self, manifest: dict[str, Any], manifest_path: Path,
                 lockscreen_file: Path | None = None) -> None:
        self.manifest = manifest
        self.manifest_path = manifest_path
        self.lockscreen_file = lockscreen_file or Path.cwd() / ".device-local/lockscreen.json"
        self.original_timeout: tuple[str, str | None] | None = None
        self.hdc = manifest["hdc"]
        self.target = manifest["target"]
        base_dir = Path(manifest["artifactDir"]).expanduser()
        run_id = manifest.get("runId")
        self.artifact_dir = base_dir / run_id if run_id else base_dir
        self.records: list[dict[str, Any]] = []

    def create_artifact_dir(self) -> None:
        symlink = first_symlink_component(self.artifact_dir)
        if symlink is not None:
            raise ProtocolError(f"artifactDir may not contain symlink component {symlink}")
        if self.artifact_dir.exists():
            raise ProtocolError(f"artifactDir must be new: {self.artifact_dir}")
        self.artifact_dir.mkdir(parents=True)

    @staticmethod
    def artifact_metadata(path: Path | None) -> dict[str, Any] | None:
        if path is None or path.is_symlink() or not path.is_file():
            return None
        return {"path": str(path), "sha256": sha256(path), "bytes": path.stat().st_size}

    def argv(self, args: list[str]) -> list[str]:
        return [self.hdc, "-t", self.target, *args]

    def run_hdc(self, phase: str, name: str, args: list[str], timeout: int = 30,
                check: bool = True) -> subprocess.CompletedProcess[str]:
        result = self.run_command(phase, name, self.argv(args), timeout, check)
        is_install = args[0] == "install" or args[:3] == ["shell", "bm", "install"]
        if check and is_install:
            output = (result.stdout + "\n" + result.stderr).lower()
            if "error:" in output or "[fail]" in output or "install bundle successfully" not in output:
                self.records[-1]["operationError"] = "installation did not report success"
                raise ProtocolError(f"{phase}/{name}: installation did not report success: {output.strip()}")
        return result

    def run_command(self, phase: str, name: str, argv: list[str], timeout: int,
                    check: bool = True, env: dict[str, str] | None = None) -> subprocess.CompletedProcess[str]:
        started = now_iso()
        result = subprocess.run(argv, text=True, capture_output=True, timeout=timeout, check=False, env=env)
        record = {
            "phase": phase,
            "name": name,
            "argv": argv,
            "startedAt": started,
            "endedAt": now_iso(),
            "exitCode": result.returncode,
            "stdout": trim_output(result.stdout),
            "stderr": trim_output(result.stderr),
        }
        self.records.append(record)
        print(f"[{phase}] {name}: exit={result.returncode}", flush=True)
        if check and result.returncode != 0:
            raise ProtocolError(f"{phase}/{name} failed with exit {result.returncode}")
        return result

    def deveco_evidence(self, phase: str, name: str, options: dict[str, Any],
                        path: Path, timeout: int) -> None:
        cli = shutil.which("devecocli")
        hdc = Path(self.hdc).resolve()
        sdk_hdc = Path("sdk/default/openharmony/toolchains/hdc")
        root = hdc.parents[4] if len(hdc.parents) > 4 else None
        # Force the CLI to use the same SDK and HDC as target verification.
        if not cli or root is None or root / sdk_hdc != hdc:
            raise ProtocolError("DevEco CLI or its matching SDK layout is unavailable")
        env = os.environ.copy()
        env.pop("DEVECO_CLI_STUDIO_PATH", None)
        env.pop("DEVECO_CLI_CLT_PATH", None)
        env.pop("DEVECO_CLI_DEBUG", None)
        if root.name == "Contents" and root.parent.suffix == ".app":
            env["DEVECO_CLI_STUDIO_PATH"] = str(root.parent)
        else:
            env["DEVECO_CLI_CLT_PATH"] = str(root)
        env.update(DEVECO_CLI_DISABLE_UPDATE="all", DEVECO_CLI_DISABLE_TELEMETRY="1")
        target = ["--device", self.target]
        if options["kind"] == "screenshot":
            self.run_command(phase, name, [cli, "ui", "screenshot", *target, "--path", str(path)],
                             timeout, env=env)
        else:
            result = self.run_command(
                phase, name, [cli, "log", *target, "--bundle-name", options["bundleName"],
                              "--tail", str(options["tail"])], timeout, env=env)
            self.write_log(path, result.stdout, options["tail"])

    @staticmethod
    def write_log(path: Path, output: str, tail: int) -> None:
        output = output.rstrip("\r\n")
        lines = output.splitlines()
        if len(lines) > tail or (output.strip() and not re.search(r"(?m)^\d\d-\d\d\s", output)):
            raise ProtocolError("Log snapshot did not return bounded HiLog output")
        path.write_text(output + "\n" if output else "", encoding="utf-8")

    def hdc_evidence(self, phase: str, name: str, options: dict[str, Any],
                     path: Path, timeout: int) -> None:
        if options["kind"] == "log":
            pid = self.run_hdc(phase, name + "-pid", ["shell", "pidof", options["bundleName"]], timeout)
            pids = pid.stdout.split()
            if not pids or not pids[0].isascii() or not pids[0].isdigit():
                raise ProtocolError("No running PID for the requested log bundle")
            # HiLog treats -z as a non-streaming query and rejects combining it with -x.
            result = self.run_hdc(phase, name,
                                  ["shell", "hilog", "-P", pids[0], "-z", str(options["tail"])], timeout)
            self.write_log(path, result.stdout, options["tail"])
            return
        remote = f"/data/local/tmp/harmony-screenshot-{uuid4().hex}.png"
        try:
            self.run_hdc(phase, name, ["shell", "uitest", "screenCap", "-p", remote], timeout)
            self.run_hdc(phase, name + "-recv", ["file", "recv", remote, str(path)], timeout)
        finally:
            self.run_hdc(phase, name + "-cleanup", ["shell", "rm", "-f", remote], timeout)

    @staticmethod
    def verify_screenshot(path: Path) -> None:
        with path.open("rb") as stream:
            header = stream.read(24)
            stream.seek(-12, os.SEEK_END)
            end = stream.read(12)
        if (len(header) != 24 or header[:16] != b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
                or not all(int.from_bytes(header[i:i + 4], "big") for i in (16, 20))
                or end != b"\x00\x00\x00\x00IEND\xaeB`\x82"):
            raise ProtocolError("Screenshot did not produce a complete PNG")

    def capture_evidence(self, phase: str, action: dict[str, Any]) -> None:
        name, options = action["name"], action["captureEvidence"]
        requested = options["backend"]
        final = self.artifact_dir / options["localFile"]
        if final.exists() or final.is_symlink():
            raise ProtocolError(f"Evidence destination already exists: {final}")
        with tempfile.TemporaryDirectory(dir=self.artifact_dir) as work:
            path = Path(work) / final.name
            backends = ("deveco", "hdc") if requested == "auto" else (requested,)
            for backend in backends:
                method = self.deveco_evidence if backend == "deveco" else self.hdc_evidence
                try:
                    method(phase, name + "-" + backend, options, path, action["timeoutSeconds"])
                    if options["kind"] == "screenshot":
                        self.verify_screenshot(path)
                except (OSError, ProtocolError, subprocess.TimeoutExpired) as exc:
                    self.records.append({"phase": phase, "name": name, "backend": backend,
                                         "operationError": str(exc)})
                    if backend == backends[-1]:
                        raise
                    path.unlink(missing_ok=True)
                else:
                    os.link(path, final)
                    self.records.append({"phase": phase, "name": name, "backend": backend,
                                         "artifact": self.artifact_metadata(final)})
                    return

    def verify_target(self) -> dict[str, Any]:
        result = subprocess.run([self.hdc, "list", "targets", "-v"], text=True,
                                capture_output=True, timeout=15, check=False)
        if result.returncode != 0:
            raise ProtocolError(f"hdc list targets -v failed: {result.stderr.strip()}")
        matching = []
        for line in result.stdout.splitlines():
            fields = line.split()
            if fields and fields[0] == self.target and "Connected" in fields:
                matching.append(line)
        if len(matching) != 1:
            raise ProtocolError(
                f"target {self.target!r} must match exactly one live Connected row; got {len(matching)}")
        return {"command": [self.hdc, "list", "targets", "-v"],
                "matchedRow": matching[0]}

    def recover(self) -> None:
        target = self.verify_target()
        state_path = self.artifact_dir / "state.json"
        if not state_path.is_file() or state_path.is_symlink():
            raise ProtocolError(f"recovery requires an owned state file at {state_path}")
        state = json.loads(state_path.read_text(encoding="utf-8"))
        if state.get("traceActive") is not True or state.get("target") != self.target:
            raise ProtocolError("recovery state is not active for this exact target")
        trace = self.manifest["measurement"].get("trace")
        if trace is None or state.get("remotePath") != trace["remotePath"]:
            raise ProtocolError("recovery state does not match this manifest trace path")
        result = self.run_hdc("recovery", "trace_finish_nodump",
                              ["shell", "hitrace", "--trace_finish_nodump"],
                              timeout=30, check=False)
        if result.returncode == 0:
            json_write(state_path, {"traceActive": False, "target": self.target,
                                    "finishMode": "recovery-nodump", "endedAt": now_iso()})
        print(json.dumps({"status": "recovered" if result.returncode == 0 else "failed",
                          "target": target, "exitCode": result.returncode},
                         ensure_ascii=False, indent=2))
        if result.returncode != 0:
            raise ProtocolError("trace recovery failed")

    def finish_trace_nodump(self, state_path: Path) -> tuple[bool, str]:
        trace = self.manifest["measurement"].get("trace")
        remote_path = trace["remotePath"] if trace is not None else ""
        try:
            result = self.run_hdc("cleanup", "trace_finish_nodump",
                                  ["shell", "hitrace", "--trace_finish_nodump"],
                                  timeout=30, check=False)
        except Exception as exc:
            message = f"{type(exc).__name__}: {exc}"
            self.records.append({"phase": "cleanup", "name": "trace_finish_nodump_error",
                                 "endedAt": now_iso(), "error": message})
            json_write(state_path, {"traceActive": True, "target": self.target,
                                    "remotePath": remote_path,
                                    "cleanupStatus": "unknown", "error": message,
                                    "endedAt": now_iso()})
            return False, message
        if result.returncode != 0:
            message = f"trace_finish_nodump exited {result.returncode}"
            json_write(state_path, {"traceActive": True, "target": self.target,
                                    "remotePath": remote_path,
                                    "cleanupStatus": "failed", "error": message,
                                    "endedAt": now_iso()})
            return False, message
        json_write(state_path, {"traceActive": False, "target": self.target,
                                "finishMode": "nodump", "endedAt": now_iso()})
        return True, ""

    def private_hdc(self, phase, name, args, *, record=True):
        # Keep the actual input and raw UI owned by this call out of the normal runner ledger.
        started = now_iso()
        result = None
        try:
            result = subprocess.run(self.argv(args), capture_output=True, text=True, timeout=20)
            if result.returncode or (args[:3] == INPUT and result.stdout.strip() != 'No Error'):
                raise ProtocolError(f'{name} failed (details omitted)')
            return result.stdout
        except (OSError, subprocess.TimeoutExpired, UnicodeError):
            raise ProtocolError(f'{name} could not complete (details omitted)') from None
        finally:
            if record:
                self.records.append({'phase': phase, 'name': name, 'startedAt': started,
                                     'endedAt': now_iso(), 'redacted': True,
                                     'exitCode': result.returncode if result else None})

    def layout(self, phase, window_id):
        filename = f'/data/local/tmp/harmony-system-ui-{uuid4().hex}.json'
        try:
            self.private_hdc(phase, 'inspect-system-ui', ['shell', 'uitest', 'dumpLayout', '-w', window_id,
                                                          '-p', filename])
            output = self.private_hdc(phase, 'read-system-ui', ['shell', 'cat', filename])
            return list(nodes(json.loads(output)))
        except (ValueError, AttributeError, TypeError):
            raise ProtocolError('Cannot read the current system verification UI') from None
        finally:
            self.private_hdc(phase, 'remove-system-ui', ['shell', 'rm', '-f', filename])

    def enter_password(self, phase, layout, allow_key_events):
        context = self.manifest['context']
        model = self.run_hdc(phase, 'live-device-model', MODEL).stdout.strip()
        if model != context.get('deviceModel'):
            raise ProtocolError('Live device model does not match the manifest')
        password = read_password(self.lockscreen_file, context['deviceAlias'], model)
        keypad = pin_keys(layout, self.manifest['display'])
        if re.fullmatch(r'[0-9]+', password) is None:
            raise ProtocolError('This system prompt needs a numeric PIN')
        if not keypad and not allow_key_events:
            raise ProtocolError('This system prompt did not expose a numeric keypad')
        started = now_iso()
        submitted = False
        try:
            self.send_pin(phase, password, keypad)
            submitted = True
        finally:
            self.records.append({"phase": phase, "name": "system-password-input",
                                 "startedAt": started, "endedAt": now_iso(),
                                 "redacted": True, "submitted": submitted})

    def send_pin(self, phase, password, keypad):
        for digit in password:
            if keypad:
                x, y = keypad[digit]
                action = ['click', str(x), str(y)]
            else:
                # UiTest text can fall back to clipboard. Send numeric key events instead.
                action = ['keyEvent', str(2000 + int(digit))]
            self.private_hdc(phase, 'system-password-key', [*INPUT, *action], record=False)

    def unlock(self, phase, options):
        swipe = ["swipe", *options["swipe"]]
        awake_ms = str(options["timeoutMs"])
        _, default, override = power_state(self.run_hdc(phase, 'original-timeout', POWER).stdout)
        self.original_timeout = (default, override)
        self.run_hdc(phase, 'wake', ['shell', 'power-shell', 'wakeup'])
        name, window_id, window_type = self.window(phase)
        used_password = False
        if 'screenlock' in name.lower() or window_type == '2110':
            layout = self.layout(phase, window_id)
            if not self.has_prompt(layout):
                self.private_hdc(phase, 'dismiss-lock-screen', [*INPUT, *swipe])
                time.sleep(0.6)
                name, window_id, window_type = self.window(phase)
            if 'screenlock' in name.lower() or window_type == '2110':
                self.authenticate(phase, window_id, 'com.ohos.sceneboard')
                used_password = True
                name, _, window_type = self.window(phase)
                if 'screenlock' in name.lower() or window_type == '2110':
                    raise ProtocolError('Lock screen still has focus after the password attempt')
        if options["requirePin"] and not used_password:
            raise ProtocolError('This run requires a lock-screen password prompt')
        self.run_hdc(phase, 'keep-awake', [*TIMEOUT, '-o', awake_ms])
        awake, _, actual = power_state(self.run_hdc(phase, 'awake-readback', POWER).stdout)
        if not awake or actual != awake_ms:
            raise ProtocolError('Unlocked device did not confirm the active awake timeout')

    def window(self, phase):
        return focused_window(self.run_hdc(phase, 'focused-window', WINDOW).stdout)

    @staticmethod
    def has_prompt(layout):
        return (Runner.is_lock_bouncer(layout)
                or any(PROMPT.search(node.get('text', '')) for node in layout))

    @staticmethod
    def is_lock_bouncer(layout):
        ids = {node.get('id') for node in layout}
        return {'BouncerView_Screen_Lock_Home', 'screenLock_Text_enterPsd'} <= ids

    def authenticate(self, phase, window_id, bundle):
        layout = self.layout(phase, window_id)
        matched_bundle = any(node.get('bundleName') == bundle for node in layout)
        has_prompt = self.has_prompt(layout)
        if not matched_bundle or not has_prompt:
            self.records.append({'phase': phase, 'name': 'system-prompt-check',
                                 'matchedBundle': matched_bundle, 'recognizedPrompt': has_prompt,
                                 'keypadFound': pin_keys(layout, self.manifest['display']) is not None})
            raise ProtocolError('Current UI did not confirm the expected system password prompt')
        if self.window(phase)[1] != window_id:
            raise ProtocolError('System verification window lost focus before PIN input')
        self.enter_password(phase, layout, bundle == 'com.ohos.sceneboard' and self.is_lock_bouncer(layout))
        # Readback is bounded. A rejected password never triggers another submission.
        for _ in range(4):
            time.sleep(0.5)
            if self.window(phase)[1] != window_id:
                return
            if not self.has_prompt(self.layout(phase, window_id)):
                return
        raise ProtocolError('The system password prompt is still visible after one attempt')

    def restore_screen_timeout(self, phase):
        if self.original_timeout is None:
            return
        default, override = self.original_timeout
        restore = ['-o', override] if override is not None else ['-r']
        self.run_hdc(phase, 'restore-timeout', [*TIMEOUT, *restore])
        _, actual_default, actual_override = power_state(
            self.run_hdc(phase, 'restored-timeout-readback', POWER).stdout)
        if (actual_default, actual_override) != (default, override):
            raise ProtocolError('Screen timeout restoration did not read back')

    def execute_action(self, phase: str, action: dict[str, Any]) -> None:
        if "captureEvidence" in action:
            self.capture_evidence(phase, action)
            time.sleep(action["pauseAfterMs"] / 1000.0)
            return
        if "screenUnlock" in action:
            self.unlock(phase, action["screenUnlock"])
            time.sleep(action["pauseAfterMs"] / 1000.0)
            return
        if "systemPin" in action:
            options = action["systemPin"]
            name, window_id, _ = self.window(phase)
            if name != options["window"]:
                raise ProtocolError("Expected system verification window is not in focus")
            self.authenticate(phase, window_id, options["bundle"])
            time.sleep(action["pauseAfterMs"] / 1000.0)
            return
        if "restoreScreenTimeout" in action:
            self.restore_screen_timeout(phase)
            time.sleep(action["pauseAfterMs"] / 1000.0)
            return
        args = (["shell", "uitest", "uiInput", *action["uiInput"]]
                if "uiInput" in action else action["hdcArgs"])
        for index in range(action["repeat"]):
            self.run_hdc(phase, f"{action['name']}#{index + 1}", args,
                         timeout=action["timeoutSeconds"])
            if index + 1 < action["repeat"] and action["intervalMs"]:
                time.sleep(action["intervalMs"] / 1000.0)
        if action["pauseAfterMs"]:
            time.sleep(action["pauseAfterMs"] / 1000.0)

    def dry_run(self) -> None:
        target = self.verify_target()
        commands: list[dict[str, Any]] = []
        for phase in ("preflight",):
            for action in self.manifest[phase]:
                commands.append(self.action_plan(phase, action))
        trace = self.manifest["measurement"].get("trace")
        if trace:
            commands.append({"phase": "measurement", "name": "trace_begin",
                             "argv": self.argv(["shell", "hitrace", "--trace_begin", "-b",
                                                str(trace["bufferKb"]), *trace["categories"]])})
        for action in self.manifest["measurement"]["actions"]:
            commands.append(self.action_plan("measurement", action))
        if trace:
            commands.append({"phase": "measurement", "name": "trace_finish",
                             "argv": self.argv(["shell", "hitrace", "--trace_finish", "-o",
                                                trace["remotePath"]])})
            commands.append({"phase": "measurement", "name": "trace_recv",
                             "argv": self.argv(["file", "recv", trace["remotePath"],
                                                str(self.artifact_dir / trace["localFile"])])})
        for action in self.manifest["postflight"]:
            commands.append(self.action_plan("postflight", action))
        print(json.dumps({"status": "valid", "target": target, "commands": commands},
                         ensure_ascii=False, indent=2))

    def action_plan(self, phase: str, action: dict[str, Any]) -> dict[str, Any]:
        if "captureEvidence" in action:
            return {"phase": phase, "name": action["name"], "operation": "captureEvidence",
                    "options": action["captureEvidence"], "pauseAfterMs": action["pauseAfterMs"]}
        for operation in SYSTEM_ACTIONS.intersection(action):
            return {"phase": phase, "name": action["name"], "operation": operation,
                    "options": action[operation], "pauseAfterMs": action["pauseAfterMs"]}
        args = (["shell", "uitest", "uiInput", *action["uiInput"]]
                if "uiInput" in action else action["hdcArgs"])
        return {"phase": phase, "name": action["name"], "argv": self.argv(args),
                "repeat": action["repeat"], "intervalMs": action["intervalMs"],
                "pauseAfterMs": action["pauseAfterMs"]}

    def run(self) -> None:
        trace = self.manifest["measurement"].get("trace")
        # Leave room for the trace export and failure/restore records before device input.
        try:
            require_space(self.artifact_dir, max(GIB, 2048 * trace["bufferKb"]) if trace else GIB)
        except RuntimeError as error:
            raise ProtocolError(str(error)) from error
        target_evidence = self.verify_target()
        self.create_artifact_dir()
        metadata_path = self.artifact_dir / "run-metadata.json"
        manifest_snapshot = self.artifact_dir / "protocol-manifest.json"
        shutil.copy2(self.manifest_path, manifest_snapshot)
        started = now_iso()
        hilog = self.manifest["measurement"].get("hilog")
        trace_started = False
        hilog_process: subprocess.Popen[str] | None = None
        hilog_stream = None
        hilog_error = None
        status = "failed"
        error = ""
        trace_path: Path | None = None
        state_path = self.artifact_dir / "state.json"

        try:
            for action in self.manifest["preflight"]:
                self.execute_action("preflight", action)

            if hilog:
                hilog_stream = (self.artifact_dir / hilog["localFile"]).open(
                    "w", encoding="utf-8")
                hilog_error = (self.artifact_dir / "hilog.stderr.txt").open(
                    "w", encoding="utf-8")
                argv = self.argv(hilog["hdcArgs"])
                hilog_process = subprocess.Popen(argv, text=True, stdout=hilog_stream,
                                                 stderr=hilog_error)
                self.records.append({"phase": "measurement", "name": "hilog_start",
                                     "argv": argv, "startedAt": now_iso()})

            if trace:
                self.run_hdc("measurement", "trace_begin",
                             ["shell", "hitrace", "--trace_begin", "-b",
                              str(trace["bufferKb"]), *trace["categories"]], timeout=30)
                trace_started = True
                json_write(state_path, {"traceActive": True, "target": self.target,
                                        "remotePath": trace["remotePath"],
                                        "startedAt": now_iso()})

            for action in self.manifest["measurement"]["actions"]:
                self.execute_action("measurement", action)

            if trace:
                self.run_hdc("measurement", "trace_finish",
                             ["shell", "hitrace", "--trace_finish", "-o",
                              trace["remotePath"]], timeout=120)
                trace_started = False
                json_write(state_path, {"traceActive": False, "target": self.target,
                                        "finishMode": "dump", "endedAt": now_iso()})
                received_trace = self.artifact_dir / trace["localFile"]
                self.run_hdc("measurement", "trace_recv",
                             ["file", "recv", trace["remotePath"], str(received_trace)], timeout=120)
                if (received_trace.is_symlink() or not received_trace.is_file()
                        or received_trace.stat().st_size == 0):
                    raise ProtocolError("received trace must be a non-empty regular file")
                trace_path = received_trace

            status = "completed"
        except Exception as exc:  # preserve diagnostics and close any active trace
            error = f"{type(exc).__name__}: {exc}"
        finally:
            if trace_started:
                cleanup_ok, cleanup_error = self.finish_trace_nodump(state_path)
                if cleanup_ok:
                    trace_started = False
                else:
                    status = "failed"
                    error = f"{error}; cleanup: {cleanup_error}" if error else cleanup_error
            if hilog_process is not None:
                hilog_process.terminate()
                try:
                    hilog_process.wait(timeout=3)
                except subprocess.TimeoutExpired:
                    hilog_process.kill()
                    hilog_process.wait(timeout=3)
                self.records.append({"phase": "measurement", "name": "hilog_stop",
                                     "endedAt": now_iso(), "exitCode": hilog_process.returncode})
            if hilog_stream is not None:
                hilog_stream.close()
            if hilog_error is not None:
                hilog_error.close()

            for action in self.manifest["postflight"]:
                try:
                    self.execute_action("postflight", action)
                except Exception as exc:
                    postflight_error = f"{type(exc).__name__}: {exc}"
                    status = "failed"
                    error = (f"{error}; postflight: {postflight_error}"
                             if error else f"postflight: {postflight_error}")

            protocol_identity = comparable_protocol(self.manifest)
            metadata = {
                "schemaVersion": 1,
                "name": self.manifest["name"],
                "status": status,
                "error": error,
                "startedAt": started,
                "endedAt": now_iso(),
                "target": self.target,
                "display": self.manifest["display"],
                "targetEvidence": target_evidence,
                "context": self.manifest["context"],
                "sourceManifest": str(self.manifest_path.resolve()),
                "manifestSnapshot": str(manifest_snapshot),
                "artifactHashesEnabled": ARTIFACT_HASHES_ENABLED,
                "manifestSnapshotSha256": sha256(manifest_snapshot),
                "runnerSha256": sha256(Path(__file__).resolve()),
                "measurementProtocolIdentity": protocol_identity,
                "measurementProtocolHash": hashlib.sha256(json.dumps(
                    protocol_identity,
                    ensure_ascii=False,
                    sort_keys=True,
                    separators=(",", ":"),
                ).encode("utf-8")).hexdigest() if ARTIFACT_HASHES_ENABLED else None,
                "trace": ({"path": str(trace_path), "sha256": sha256(trace_path),
                           "bytes": trace_path.stat().st_size}
                          if trace_path is not None and trace_path.exists() else None),
                "hilog": self.artifact_metadata(
                    self.artifact_dir / hilog["localFile"] if hilog is not None else None),
                "hilogStderr": self.artifact_metadata(
                    self.artifact_dir / "hilog.stderr.txt" if hilog is not None else None),
                "commands": self.records,
            }
            json_write(metadata_path, metadata)

        if status != "completed":
            raise ProtocolError(error or "protocol failed")


def main() -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("--lockscreen-file", type=Path,
                        help="local PIN file (default: .device-local/lockscreen.json in the working directory)")
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true",
                      help="validate, verify the live target, and print exact commands without writes")
    mode.add_argument("--recover", action="store_true",
                      help="stop only the active trace owned by this manifest artifact state")
    args = parser.parse_args()

    try:
        raw = json.loads(args.manifest.read_text(encoding="utf-8"))
        manifest = validate_manifest(raw, args.manifest)
        runner = Runner(manifest, args.manifest, args.lockscreen_file)
        if args.recover:
            runner.recover()
        elif args.dry_run:
            runner.dry_run()
        else:
            runner.run()
        return 0
    except (OSError, json.JSONDecodeError, ProtocolError, subprocess.TimeoutExpired) as exc:
        print(f"ERROR: {exc}", file=sys.stderr)
        return 2


if __name__ == "__main__":
    def _stop_on_signal(signum: int, _frame: Any) -> None:
        raise ProtocolError(f"interrupted by signal {signum}")

    for _signal in (signal.SIGINT, signal.SIGTERM, signal.SIGHUP):
        signal.signal(_signal, _stop_on_signal)
    raise SystemExit(main())
