"""pytest plugin: every test in a *.test.yaml / *.test.yml / *.test.json file becomes a pytest test."""
from __future__ import annotations

import pytest

from .loader import SuiteError, load_suite
from .steps import execute

SUFFIXES = (".test.yaml", ".test.yml", ".test.json")


def pytest_addoption(parser):
    group = parser.getgroup("yaml-test-runner")
    group.addoption("--yaml-report", metavar="PATH", default=None,
                    help="write a self-contained HTML report of the run to PATH")


def pytest_configure(config):
    path = config.getoption("--yaml-report")
    if path and not hasattr(config, "workerinput"):
        from .report import HtmlReport
        config.pluginmanager.register(HtmlReport(path), "yamlrunner-html-report")


def pytest_collect_file(parent, file_path):
    if file_path.name.endswith(SUFFIXES):
        return SuiteFile.from_parent(parent, path=file_path)
    return None


class SuiteFile(pytest.File):
    def collect(self):
        try:
            suite = load_suite(self.path)
        except SuiteError as exc:
            raise self.CollectError(str(exc)) from None
        for case in suite.tests:
            yield CaseItem.from_parent(self, name=case.name, case=case, suite=suite)


class StepFailed(Exception):
    def __init__(self, index, total, step, result):
        super().__init__(f"step {index} of {total} failed: {step.label}")
        self.index, self.total, self.step, self.result = index, total, step, result


class CaseItem(pytest.Item):
    def __init__(self, *, case, suite, **kwargs):
        super().__init__(**kwargs)
        self.case = case
        self.suite = suite
        self.step_results = []

    def runtest(self):
        total = len(self.case.steps)
        for index, step in enumerate(self.case.steps, start=1):
            result = execute(step, self.suite.path.parent)
            self.step_results.append((step, result))
            if not result.ok:
                raise StepFailed(index, total, step, result)

    def repr_failure(self, excinfo, style=None):
        if isinstance(excinfo.value, StepFailed):
            f = excinfo.value
            lines = [f"step {f.index} of {f.total} failed: {f.step.label}", f"  {f.result.message}"]
            if f.result.output:
                lines.append("  output:")
                lines += [f"    {line}" for line in f.result.output.splitlines()[:20]]
            return "\n".join(lines)
        return super().repr_failure(excinfo, style=style)

    def reportinfo(self):
        return self.path, 0, f"{self.suite.name}: {self.name}"


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_makereport(item, call):
    outcome = yield
    if isinstance(item, CaseItem) and call.when == "call":
        report = outcome.get_result()
        report.yaml_suite = item.suite.name
        report.yaml_steps = [
            {"label": s.label, "ok": r.ok, "message": r.message, "duration": r.duration}
            for s, r in item.step_results
        ]
        report.yaml_skipped_steps = [s.label for s in item.case.steps[len(item.step_results):]]
