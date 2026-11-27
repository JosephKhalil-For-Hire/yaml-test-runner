import json

import pytest

from yamlrunner.loader import SuiteError, load_suite


def write(tmp_path, name, text):
    p = tmp_path / name
    p.write_text(text, encoding="utf-8")
    return p


def test_loads_yaml_suite_with_tests_and_steps(tmp_path):
    p = write(tmp_path, "demo.test.yaml", """
suite: Demo
tests:
  - name: says hello
    steps:
      - run: echo hello
        expect: {exit_code: 0, stdout_contains: hello}
""")
    suite = load_suite(p)
    assert suite.name == "Demo"
    assert [t.name for t in suite.tests] == ["says hello"]
    step = suite.tests[0].steps[0]
    assert step.kind == "run"
    assert step.target == "echo hello"
    assert step.expect == {"exit_code": 0, "stdout_contains": "hello"}


def test_loads_json_suite(tmp_path):
    data = {"suite": "J", "tests": [{"name": "t", "steps": [{"file": "a.txt", "expect": {"exists": True}}]}]}
    p = write(tmp_path, "j.test.json", json.dumps(data))
    suite = load_suite(p)
    assert suite.tests[0].steps[0].kind == "file"


def test_suite_name_defaults_to_file_stem(tmp_path):
    p = write(tmp_path, "login.test.yaml", "tests:\n  - name: t\n    steps:\n      - run: echo hi\n")
    assert load_suite(p).name == "login"


def test_vars_are_substituted_into_steps(tmp_path):
    p = write(tmp_path, "v.test.yaml", """
vars: {greeting: hi there}
tests:
  - name: t
    steps:
      - run: echo ${greeting}
        expect: {stdout_contains: "${greeting}"}
""")
    step = load_suite(p).tests[0].steps[0]
    assert step.target == "echo hi there"
    assert step.expect == {"stdout_contains": "hi there"}


def test_vars_can_use_earlier_vars_and_builtins(tmp_path):
    p = write(tmp_path, "v.test.yaml", """
vars:
  app: inventory.py
  cli: ${python} ${app}
tests:
  - name: t
    steps:
      - run: ${cli} show
""")
    step = load_suite(p).tests[0].steps[0]
    assert step.target.endswith("inventory.py show")
    assert "${" not in step.target


def test_unknown_var_is_an_error(tmp_path):
    p = write(tmp_path, "v.test.yaml", "tests:\n  - name: t\n    steps:\n      - run: echo ${nope}\n")
    with pytest.raises(SuiteError, match="nope"):
        load_suite(p)


@pytest.mark.parametrize("text, message", [
    ("tests: []\n", "no tests"),
    ("tests:\n  - steps: [{run: echo}]\n", "name"),
    ("tests:\n  - name: t\n    steps: []\n", "no steps"),
    ("tests:\n  - name: t\n    steps: [{expect: {}}]\n", "one of"),
    ("tests:\n  - name: t\n    steps: [{run: a, file: b}]\n", "one of"),
    ("tests:\n  - name: t\n    steps: [{run: a, expect: {colour: red}}]\n", "colour"),
    ("- not a mapping\n", "mapping"),
    ("tests: [unclosed\n", "YAML"),
])
def test_invalid_suites_raise_clear_errors(tmp_path, text, message):
    p = write(tmp_path, "bad.test.yaml", text)
    with pytest.raises(SuiteError, match=message):
        load_suite(p)


def test_duplicate_test_names_are_an_error(tmp_path):
    p = write(tmp_path, "d.test.yaml", """
tests:
  - {name: same, steps: [{run: echo}]}
  - {name: same, steps: [{run: echo}]}
""")
    with pytest.raises(SuiteError, match="duplicate"):
        load_suite(p)
