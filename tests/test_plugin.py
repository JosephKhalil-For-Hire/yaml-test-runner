"""The pytest plugin: YAML/JSON suites become ordinary pytest tests."""
import json

PASSING = """
suite: Greeter
tests:
  - name: prints a greeting
    steps:
      - run: ${python} -c "print('hello')"
        expect: {stdout_contains: hello}
  - name: second test
    steps:
      - run: ${python} -c "pass"
"""

FAILING = """
tests:
  - name: breaks on step two
    steps:
      - name: warm up
        run: ${python} -c "pass"
      - name: check output
        run: ${python} -c "print('bye')"
        expect: {stdout_contains: hello}
      - name: never runs
        run: ${python} -c "open('ran.txt', 'w')"
"""


def test_collects_yaml_suites_as_tests(pytester):
    pytester.makefile(".test.yaml", greet=PASSING)
    result = pytester.runpytest("-v")
    result.assert_outcomes(passed=2)
    result.stdout.fnmatch_lines(["*greet.test.yaml::prints a greeting PASSED*"])


def test_collects_json_suites(pytester):
    data = {"tests": [{"name": "json ok", "steps": [{"run": "${python} -c \"pass\""}]}]}
    pytester.makefile(".test.json", j=json.dumps(data))
    pytester.runpytest().assert_outcomes(passed=1)


def test_ignores_plain_yaml_files(pytester):
    pytester.makefile(".yaml", config="key: value\n")
    pytester.makefile(".yml", other="a: 1\n")
    result = pytester.runpytest()
    assert result.ret == 5  # pytest's "no tests collected"


def test_failure_names_the_step_and_stops_there(pytester):
    pytester.makefile(".test.yaml", broken=FAILING)
    result = pytester.runpytest()
    result.assert_outcomes(failed=1)
    result.stdout.fnmatch_lines(["*step 2 of 3*check output*", "*expected to contain 'hello'*"])
    assert not (pytester.path / "ran.txt").exists()


def test_malformed_suite_is_a_collection_error(pytester):
    pytester.makefile(".test.yaml", bad="tests:\n  - name: t\n    steps: []\n")
    result = pytester.runpytest()
    result.assert_outcomes(errors=1)
    result.stdout.fnmatch_lines(["*no steps*"])


def test_select_tests_by_name(pytester):
    pytester.makefile(".test.yaml", greet=PASSING)
    pytester.runpytest("-k", "second").assert_outcomes(passed=1)
