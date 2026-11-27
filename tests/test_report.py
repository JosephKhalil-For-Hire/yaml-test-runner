"""--yaml-report writes one self-contained HTML file."""

SUITE = """
suite: Checkout
tests:
  - name: pays by card
    steps:
      - name: open cart
        run: ${python} -c "pass"
      - name: pay
        run: ${python} -c "print('paid')"
        expect: {stdout_contains: paid}
  - name: rejects <script>alert(1)</script> coupon
    steps:
      - name: apply coupon
        run: ${python} -c "print('accepted')"
        expect: {stdout_contains: rejected}
      - name: check total
        run: ${python} -c "pass"
"""


def run_with_report(pytester, *extra):
    pytester.makefile(".test.yaml", checkout=SUITE)
    result = pytester.runpytest("--yaml-report", "report.html", *extra)
    return result, (pytester.path / "report.html")


def test_report_file_is_written(pytester):
    result, report = run_with_report(pytester)
    result.assert_outcomes(passed=1, failed=1)
    assert report.exists()
    result.stdout.fnmatch_lines(["*report written to*report.html*"])


def test_report_has_summary_counts_and_suite(pytester):
    _, report = run_with_report(pytester)
    html = report.read_text(encoding="utf-8")
    assert "<!doctype html>" in html.lower()
    assert "Checkout" in html
    assert 'data-count="passed">1<' in html
    assert 'data-count="failed">1<' in html


def test_report_lists_every_step_with_its_result(pytester):
    _, report = run_with_report(pytester)
    html = report.read_text(encoding="utf-8")
    for label in ("open cart", "pay", "apply coupon", "check total"):
        assert label in html
    assert "expected to contain &#x27;rejected&#x27;" in html or "expected to contain 'rejected'" in html
    assert "not run" in html  # the step after the failure


def test_report_escapes_html(pytester):
    _, report = run_with_report(pytester)
    html = report.read_text(encoding="utf-8")
    assert "<script>alert(1)</script>" not in html
    assert "&lt;script&gt;" in html


def test_no_report_without_the_option(pytester):
    pytester.makefile(".test.yaml", checkout=SUITE)
    pytester.runpytest()
    assert not (pytester.path / "report.html").exists()
