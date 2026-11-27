"""Load and validate a test suite file (YAML or JSON)."""
from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from pathlib import Path

import yaml

STEP_KINDS = ("run", "http", "file")
ALLOWED_EXPECT = {
    "run": {"exit_code", "stdout_contains", "stdout_matches", "stderr_contains", "timeout"},
    "http": {"status", "body_contains", "json"},
    "file": {"exists", "contains"},
}
STEP_OPTIONS = {
    "run": {"cwd"},
    "http": {"method", "headers", "body", "timeout"},
    "file": set(),
}
VAR = re.compile(r"\$\{([A-Za-z_][A-Za-z0-9_]*)\}")


class SuiteError(Exception):
    """A suite file is malformed. The message says which file and where."""


@dataclass
class Step:
    kind: str
    target: str
    expect: dict = field(default_factory=dict)
    options: dict = field(default_factory=dict)
    name: str = ""

    @property
    def label(self) -> str:
        return self.name or f"{self.kind} {self.target}"


@dataclass
class TestCase:
    name: str
    steps: list[Step]


@dataclass
class Suite:
    name: str
    path: Path
    tests: list[TestCase]


def load_suite(path) -> Suite:
    path = Path(path)
    text = path.read_text(encoding="utf-8")
    try:
        data = json.loads(text) if path.suffix == ".json" else yaml.safe_load(text)
    except (yaml.YAMLError, json.JSONDecodeError) as exc:
        kind = "JSON" if path.suffix == ".json" else "YAML"
        raise SuiteError(f"{path.name}: invalid {kind}: {exc}") from None

    if not isinstance(data, dict):
        raise SuiteError(f"{path.name}: the top level must be a mapping with a 'tests' list")

    # built-in: ${python} is the interpreter running the tests, quoted for the shell
    variables = {"python": f'"{sys.executable}"'}
    raw_vars = data.get("vars") or {}
    if not isinstance(raw_vars, dict):
        raise SuiteError(f"{path.name}: 'vars' must be a mapping")
    for k, v in raw_vars.items():  # in order: a var may use built-ins and vars defined above it
        variables[str(k)] = _sub(str(v), variables, f"{path.name}: var '{k}'")
    tests_data = data.get("tests") or []
    if not isinstance(tests_data, list) or not tests_data:
        raise SuiteError(f"{path.name}: no tests found (add a 'tests' list)")

    tests, seen = [], set()
    for i, t in enumerate(tests_data, start=1):
        where = f"{path.name}: test #{i}"
        if not isinstance(t, dict) or not t.get("name"):
            raise SuiteError(f"{where}: every test needs a 'name'")
        name = str(t["name"])
        if name in seen:
            raise SuiteError(f"{where}: duplicate test name '{name}'")
        seen.add(name)
        steps_data = t.get("steps") or []
        if not steps_data:
            raise SuiteError(f"{where} ('{name}'): no steps")
        steps = [_parse_step(s, f"{where} ('{name}') step {j}", variables) for j, s in enumerate(steps_data, start=1)]
        tests.append(TestCase(name=name, steps=steps))

    return Suite(name=str(data.get("suite") or path.name.split(".")[0]), path=path, tests=tests)


def _parse_step(raw, where: str, variables: dict) -> Step:
    if not isinstance(raw, dict):
        raise SuiteError(f"{where}: a step must be a mapping")
    kinds = [k for k in STEP_KINDS if k in raw]
    if len(kinds) != 1:
        raise SuiteError(f"{where}: a step needs exactly one of {', '.join(STEP_KINDS)}")
    kind = kinds[0]
    expect = raw.get("expect") or {}
    if not isinstance(expect, dict):
        raise SuiteError(f"{where}: 'expect' must be a mapping")
    unknown = set(expect) - ALLOWED_EXPECT[kind]
    if unknown:
        raise SuiteError(f"{where}: unknown expectation(s) for '{kind}': {', '.join(sorted(unknown))}. "
                         f"Allowed: {', '.join(sorted(ALLOWED_EXPECT[kind]))}")
    extra = set(raw) - {kind, "expect", "name"} - STEP_OPTIONS[kind]
    if extra:
        raise SuiteError(f"{where}: unknown key(s): {', '.join(sorted(extra))}")
    options = {k: raw[k] for k in STEP_OPTIONS[kind] if k in raw}
    return Step(
        kind=kind,
        target=_sub(str(raw[kind]), variables, where),
        expect=_sub(expect, variables, where),
        options=_sub(options, variables, where),
        name=str(raw.get("name") or ""),
    )


def _sub(value, variables: dict, where: str):
    if isinstance(value, str):
        def repl(m):
            if m.group(1) not in variables:
                raise SuiteError(f"{where}: unknown variable ${{{m.group(1)}}}")
            return variables[m.group(1)]
        return VAR.sub(repl, value)
    if isinstance(value, dict):
        return {k: _sub(v, variables, where) for k, v in value.items()}
    if isinstance(value, list):
        return [_sub(v, variables, where) for v in value]
    return value
