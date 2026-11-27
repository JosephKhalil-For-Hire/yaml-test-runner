"""Self-contained HTML report for a test run (--yaml-report PATH)."""
from __future__ import annotations

import datetime as dt
import html
from collections import Counter
from pathlib import Path

CSS = """
:root { --paper:#f7f6f2; --ink:#1d1c1a; --muted:#5f5d58; --rule:#dcd9d1; --pass:#1f7a4d; --fail:#b3261e; --skip:#8a6d1a; }
* { box-sizing: border-box; }
html, body { overflow-x: clip; }
body { margin: 0; background: var(--paper); color: var(--ink); font: 16px/1.5 system-ui, -apple-system, "Segoe UI", sans-serif; }
main { max-width: 1100px; margin: 0 auto; padding: 40px 24px 64px; }
h1 { margin: 0 0 4px; font-size: 28px; }
.meta { color: var(--muted); margin: 0 0 24px; }
.summary { display: flex; gap: 32px; padding: 16px 0; border-block: 1px solid var(--rule); margin-bottom: 32px; }
.summary div { display: grid; }
.summary b { font-size: 28px; font-variant-numeric: tabular-nums; }
.summary span { color: var(--muted); font-size: 14px; }
.passed b { color: var(--pass); } .failed b { color: var(--fail); } .error b { color: var(--fail); } .skipped b { color: var(--skip); }
section { margin-bottom: 32px; }
h2 { font-size: 20px; margin: 0 0 8px; }
details { border: 1px solid var(--rule); border-radius: 6px; background: #fff; margin-bottom: 8px; }
summary { cursor: pointer; padding: 12px 16px; display: flex; gap: 12px; align-items: baseline; }
summary:focus-visible { outline: 2px solid var(--ink); outline-offset: 2px; }
.badge { font-size: 13px; font-weight: 700; padding: 2px 8px; border-radius: 4px; color: #fff; }
.badge.passed { background: var(--pass); } .badge.failed, .badge.error { background: var(--fail); } .badge.skipped { background: var(--skip); }
.time { margin-left: auto; color: var(--muted); font-size: 14px; font-variant-numeric: tabular-nums; }
table { width: 100%; border-collapse: collapse; font-size: 14px; }
td, th { text-align: left; padding: 8px 16px; border-top: 1px solid var(--rule); vertical-align: top; }
th { color: var(--muted); font-weight: 400; }
td.num { font-variant-numeric: tabular-nums; white-space: nowrap; color: var(--muted); }
.ok { color: var(--pass); font-weight: 700; } .bad { color: var(--fail); font-weight: 700; } .notrun { color: var(--muted); }
pre { margin: 0; padding: 12px 16px; border-top: 1px solid var(--rule); white-space: pre-wrap; font-size: 13px; color: var(--fail); }
"""


class HtmlReport:
    def __init__(self, path):
        self.path = Path(path)
        self.rows = []
        self.started = dt.datetime.now()

    def pytest_runtest_logreport(self, report):
        if report.when == "call" or (report.when == "setup" and report.outcome != "passed"):
            outcome = report.outcome if report.when == "call" else ("skipped" if report.skipped else "error")
            self.rows.append({
                "suite": getattr(report, "yaml_suite", None) or report.nodeid.split("::")[0],
                "name": report.nodeid.split("::")[-1],
                "outcome": outcome,
                "duration": report.duration,
                "steps": getattr(report, "yaml_steps", []),
                "not_run": getattr(report, "yaml_skipped_steps", []),
                "longrepr": str(report.longrepr) if report.failed and not getattr(report, "yaml_steps", None) else "",
            })

    def pytest_collectreport(self, report):
        if report.failed:
            self.rows.append({"suite": report.nodeid or "collection", "name": "could not load suite", "outcome": "error",
                              "duration": 0.0, "steps": [], "not_run": [], "longrepr": str(report.longrepr)})

    def pytest_sessionfinish(self, session):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.path.write_text(self.render(), encoding="utf-8")

    def pytest_terminal_summary(self, terminalreporter):
        terminalreporter.write_sep("-", f"yaml-test-runner: report written to {self.path.resolve()}")

    def render(self) -> str:
        e = html.escape
        counts = Counter(r["outcome"] for r in self.rows)
        total_time = sum(r["duration"] for r in self.rows)
        suites = {}
        for r in self.rows:
            suites.setdefault(r["suite"], []).append(r)

        parts = [
            "<!doctype html>", '<html lang="en"><head><meta charset="utf-8">',
            '<meta name="viewport" content="width=device-width, initial-scale=1">',
            f"<title>Test report: {counts['passed']} passed, {counts['failed'] + counts['error']} failed</title>",
            f"<style>{CSS}</style></head><body><main>",
            "<h1>Test report</h1>",
            f'<p class="meta">Run {e(self.started.strftime("%Y-%m-%d %H:%M"))}, {len(self.rows)} tests in {total_time:.2f}s</p>',
            '<div class="summary">',
        ]
        for key in ("passed", "failed", "error", "skipped"):
            parts.append(f'<div class="{key}"><b data-count="{key}">{counts[key]}</b><span>{key}</span></div>')
        parts.append("</div>")

        for suite, rows in suites.items():
            parts.append(f"<section><h2>{e(suite)}</h2>")
            for r in rows:
                is_open = " open" if r["outcome"] in ("failed", "error") else ""
                parts.append(f"<details{is_open}><summary><span class=\"badge {r['outcome']}\">{r['outcome']}</span>"
                             f"<span>{e(r['name'])}</span><span class=\"time\">{r['duration']:.2f}s</span></summary>")
                if r["steps"] or r["not_run"]:
                    parts.append("<table><tr><th>#</th><th>Step</th><th>Result</th><th>Time</th></tr>")
                    n = 0
                    for n, s in enumerate(r["steps"], start=1):
                        result = '<span class="ok">pass</span>' if s["ok"] else f'<span class="bad">fail</span> {e(s["message"])}'
                        parts.append(f'<tr><td class="num">{n}</td><td>{e(s["label"])}</td><td>{result}</td>'
                                     f'<td class="num">{s["duration"]:.2f}s</td></tr>')
                    for m, label in enumerate(r["not_run"], start=n + 1):
                        parts.append(f'<tr><td class="num">{m}</td><td>{e(label)}</td><td class="notrun">not run</td><td></td></tr>')
                    parts.append("</table>")
                if r["longrepr"]:
                    parts.append(f"<pre>{e(r['longrepr'])}</pre>")
                parts.append("</details>")
            parts.append("</section>")
        parts.append("</main></body></html>")
        return "\n".join(parts)
