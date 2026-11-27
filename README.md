# yaml-test-runner

Write test cases as YAML or JSON steps. Run them with pytest. Get a readable HTML report.

![HTML report: 4 passed, 1 failed, with the failing step's expected and actual output](docs/report-screenshot.png)
*The report from the example suite, with one expectation deliberately broken to show a failure.*

## The problem
Manual test procedures often live in documents or spreadsheets: "run this, check that the output says X". Turning each one into Python code is slow, and people who know the product but don't write Python can't review or change the tests.

yaml-test-runner keeps the test steps in a plain config file that anyone can read, and runs them with pytest. That way they get pytest's selection (`-k`), CI integration and exit codes for free, plus an HTML report a reviewer can open in a browser.

## A test, as config
```yaml
suite: Inventory CLI
vars:
  cli: ${python} inventory_cli.py

tests:
  - name: cannot remove more than is in stock
    steps:
      - name: try to remove 99
        run: ${cli} remove MUG-01 99
        expect: {exit_code: 1, stderr_contains: "only 5 of MUG-01 in stock"}
      - name: count is unchanged
        run: ${cli} show MUG-01
        expect: {stdout_contains: "MUG-01: 5"}
```
The full example, testing a small inventory app, is in [`examples/`](examples).

## Run it
```bash
python -m venv .venv
# Windows: .venv\Scripts\activate    macOS/Linux: source .venv/bin/activate
pip install -e .
pytest examples -v --yaml-report report.html
```
Any file named `*.test.yaml`, `*.test.yml` or `*.test.json` becomes a pytest test file. Every entry in its `tests` list is one test, and its steps run in order. The first failing step fails the test, and the remaining steps are marked "not run".

## Step types
| Step | What it does | `expect` keys |
|---|---|---|
| `run: <command>` | Runs a shell command in the suite's folder (`cwd:` to change it) | `exit_code` (default 0), `stdout_contains`, `stdout_matches` (regex), `stderr_contains`, `timeout` (seconds, default 30) |
| `http: <url>` | Sends a request (`method:`, `headers:`, `body:`, `timeout:`); a dict body is sent as JSON | `status` (default 200), `body_contains`, `json` (a subset: these keys must match, extra keys are fine) |
| `file: <path>` | Checks a file, relative to the suite's folder | `exists` (default true), `contains` |

**Variables:** define them under `vars:` and use them as `${name}`. A variable can use the ones defined above it. `${python}` is built in: it's the Python running the tests, so suites work the same on every machine. An unknown variable stops the suite with a clear error.

**Validation:** typos fail fast. An unknown step key or `expect` key, a test without a name, an empty `steps` list or a duplicate test name each stops loading, and the error names the file, the test and the step.

## How it's built
- `loader.py`: parses and validates a suite into dataclasses, and expands variables.
- `steps.py`: runs one step and compares the result with its expectations. Failure messages show expected against actual.
- `plugin.py`: the pytest plugin (`pytest_collect_file`, custom `Item` and `repr_failure`), registered through the `pytest11` entry point.
- `report.py`: the `--yaml-report` HTML report, built from pytest's report hooks. HTML is escaped and the report has no external assets.

It was developed test-first: 40 tests, including end-to-end runs of the plugin using pytest's `pytester` fixture. CI runs the unit tests and the example suite on Ubuntu and Windows with Python 3.11 to 3.13, and uploads the example report as an artifact.

## License
MIT
