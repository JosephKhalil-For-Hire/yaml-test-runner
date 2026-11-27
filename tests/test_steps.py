import json
import sys
import threading
from http.server import BaseHTTPRequestHandler, HTTPServer

import pytest

from yamlrunner.loader import Step
from yamlrunner.steps import execute

PY = f'"{sys.executable}"'


def run_step(cmd, **expect):
    return Step(kind="run", target=cmd, expect=expect)


# --- run steps ---------------------------------------------------------
def test_run_passes_when_exit_code_and_output_match(tmp_path):
    r = execute(run_step(f'{PY} -c "print(\'hello world\')"', exit_code=0, stdout_contains="hello"), tmp_path)
    assert r.ok, r.message


def test_run_default_expectation_is_exit_code_zero(tmp_path):
    assert not execute(run_step(f'{PY} -c "import sys; sys.exit(3)"'), tmp_path).ok


def test_run_failure_message_shows_expected_and_actual(tmp_path):
    r = execute(run_step(f'{PY} -c "print(\'bye\')"', stdout_contains="hello"), tmp_path)
    assert not r.ok
    assert "hello" in r.message and "bye" in r.message


def test_run_checks_stdout_regex_and_stderr(tmp_path):
    cmd = f'{PY} -c "import sys; print(\'order 42 ok\'); sys.stderr.write(\'warn: low\')"'
    assert execute(run_step(cmd, stdout_matches=r"order \d+ ok", stderr_contains="warn"), tmp_path).ok
    assert not execute(run_step(cmd, stdout_matches=r"^order [a-z]+$"), tmp_path).ok


def test_run_nonzero_exit_code_can_be_expected(tmp_path):
    assert execute(run_step(f'{PY} -c "import sys; sys.exit(2)"', exit_code=2), tmp_path).ok


def test_run_times_out(tmp_path):
    r = execute(run_step(f'{PY} -c "import time; time.sleep(5)"', timeout=0.5), tmp_path)
    assert not r.ok and "timed out" in r.message


def test_run_uses_suite_folder_as_working_directory(tmp_path):
    (tmp_path / "marker.txt").write_text("x")
    assert execute(run_step(f'{PY} -c "import os; assert os.path.exists(\'marker.txt\')"'), tmp_path).ok


# --- file steps --------------------------------------------------------
def test_file_exists_and_contains(tmp_path):
    (tmp_path / "out.log").write_text("build ok\n", encoding="utf-8")
    assert execute(Step(kind="file", target="out.log", expect={"exists": True, "contains": "ok"}), tmp_path).ok
    assert not execute(Step(kind="file", target="out.log", expect={"contains": "error"}), tmp_path).ok


def test_file_missing(tmp_path):
    assert execute(Step(kind="file", target="nope.txt", expect={"exists": False}), tmp_path).ok
    r = execute(Step(kind="file", target="nope.txt"), tmp_path)
    assert not r.ok and "nope.txt" in r.message


# --- http steps --------------------------------------------------------
class Handler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/health":
            body = json.dumps({"status": "up", "version": 3, "extra": [1, 2]}).encode()
            self.send_response(200)
        else:
            body = b"not here"
            self.send_response(404)
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_POST(self):
        n = int(self.headers.get("Content-Length", 0))
        echoed = self.rfile.read(n)
        self.send_response(201)
        self.send_header("Content-Length", str(len(echoed)))
        self.end_headers()
        self.wfile.write(echoed)

    def log_message(self, *args):
        pass


@pytest.fixture(scope="module")
def server():
    srv = HTTPServer(("127.0.0.1", 0), Handler)
    threading.Thread(target=srv.serve_forever, daemon=True).start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()


def test_http_status_and_json_subset(server, tmp_path):
    step = Step(kind="http", target=f"{server}/health", expect={"status": 200, "json": {"status": "up"}})
    assert execute(step, tmp_path).ok


def test_http_json_mismatch_names_the_key(server, tmp_path):
    r = execute(Step(kind="http", target=f"{server}/health", expect={"json": {"version": 4}}), tmp_path)
    assert not r.ok and "version" in r.message


def test_http_error_status_is_checked_not_raised(server, tmp_path):
    step = Step(kind="http", target=f"{server}/missing", expect={"status": 404, "body_contains": "not here"})
    assert execute(step, tmp_path).ok


def test_http_post_with_json_body(server, tmp_path):
    step = Step(kind="http", target=f"{server}/items", options={"method": "POST", "body": {"name": "mug"}},
                expect={"status": 201, "json": {"name": "mug"}})
    assert execute(step, tmp_path).ok


def test_http_unreachable_is_a_failure_not_a_crash(tmp_path):
    r = execute(Step(kind="http", target="http://127.0.0.1:9/", options={"timeout": 1}), tmp_path)
    assert not r.ok and "request failed" in r.message
