"""Execute one step and check its expectations."""
from __future__ import annotations

import json
import re
import subprocess
import time
import urllib.error
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .loader import Step

DEFAULT_TIMEOUT = 30


@dataclass
class StepResult:
    ok: bool
    message: str = ""
    duration: float = 0.0
    output: str = ""


def execute(step: Step, base_dir) -> StepResult:
    start = time.perf_counter()
    handler = {"run": _run, "http": _http, "file": _file}[step.kind]
    ok, message, output = handler(step, Path(base_dir))
    return StepResult(ok=ok, message=message, duration=time.perf_counter() - start, output=output)


def _fail(problems):
    return (False, "; ".join(problems)) if problems else (True, "")


def _short(text: str, limit: int = 300) -> str:
    text = text.strip()
    return text if len(text) <= limit else text[:limit] + "…"


# --- run --------------------------------------------------------------
def _run(step: Step, base: Path):
    e = step.expect
    cwd = base / step.options["cwd"] if "cwd" in step.options else base
    try:
        proc = subprocess.run(step.target, shell=True, cwd=cwd, capture_output=True, text=True,
                              timeout=float(e.get("timeout", DEFAULT_TIMEOUT)))
    except subprocess.TimeoutExpired:
        return False, f"timed out after {e.get('timeout', DEFAULT_TIMEOUT)}s", ""
    out, err = proc.stdout, proc.stderr
    problems = []
    want = int(e.get("exit_code", 0))
    if proc.returncode != want:
        problems.append(f"exit code: expected {want}, got {proc.returncode}" + (f" (stderr: {_short(err)})" if err.strip() else ""))
    if "stdout_contains" in e and str(e["stdout_contains"]) not in out:
        problems.append(f"stdout: expected to contain {e['stdout_contains']!r}, got {_short(out)!r}")
    if "stdout_matches" in e and not re.search(str(e["stdout_matches"]), out, re.MULTILINE):
        problems.append(f"stdout: expected to match /{e['stdout_matches']}/, got {_short(out)!r}")
    if "stderr_contains" in e and str(e["stderr_contains"]) not in err:
        problems.append(f"stderr: expected to contain {e['stderr_contains']!r}, got {_short(err)!r}")
    ok, msg = _fail(problems)
    return ok, msg, _short(out + err, 2000)


# --- file -------------------------------------------------------------
def _file(step: Step, base: Path):
    e = step.expect
    path = base / step.target
    exists = path.is_file()
    want_exists = bool(e.get("exists", True))
    if exists != want_exists:
        return False, f"file {step.target}: expected {'to exist' if want_exists else 'not to exist'}", ""
    if exists and "contains" in e:
        text = path.read_text(encoding="utf-8", errors="replace")
        if str(e["contains"]) not in text:
            return False, f"file {step.target}: expected to contain {e['contains']!r}", _short(text, 2000)
    return True, "", ""


# --- http -------------------------------------------------------------
def _http(step: Step, base: Path):
    o, e = step.options, step.expect
    body = o.get("body")
    headers = dict(o.get("headers") or {})
    data = None
    if body is not None:
        if isinstance(body, (dict, list)):
            data = json.dumps(body).encode()
            headers.setdefault("Content-Type", "application/json")
        else:
            data = str(body).encode()
    req = urllib.request.Request(step.target, data=data, headers=headers, method=str(o.get("method", "GET")).upper())
    try:
        with urllib.request.urlopen(req, timeout=float(o.get("timeout", DEFAULT_TIMEOUT))) as resp:
            status, text = resp.status, resp.read().decode("utf-8", "replace")
    except urllib.error.HTTPError as err:
        status, text = err.code, err.read().decode("utf-8", "replace")
    except (urllib.error.URLError, OSError) as err:
        return False, f"request failed: {getattr(err, 'reason', err)}", ""

    problems = []
    want = int(e.get("status", 200))
    if status != want:
        problems.append(f"status: expected {want}, got {status}")
    if "body_contains" in e and str(e["body_contains"]) not in text:
        problems.append(f"body: expected to contain {e['body_contains']!r}")
    if "json" in e:
        try:
            actual = json.loads(text)
        except json.JSONDecodeError:
            problems.append("json: response is not JSON")
        else:
            problems += _json_subset(e["json"], actual, "$")
    ok, msg = _fail(problems)
    return ok, msg, _short(text, 2000)


def _json_subset(expected, actual, path):
    """Every key/value in `expected` must be present in `actual` (extra keys are fine)."""
    if isinstance(expected, dict):
        if not isinstance(actual, dict):
            return [f"json {path}: expected an object, got {type(actual).__name__}"]
        out = []
        for k, v in expected.items():
            if k not in actual:
                out.append(f"json {path}.{k}: missing")
            else:
                out += _json_subset(v, actual[k], f"{path}.{k}")
        return out
    if expected != actual:
        return [f"json {path}: expected {expected!r}, got {actual!r}"]
    return []
