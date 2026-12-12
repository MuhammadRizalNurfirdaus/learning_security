import contextlib
import io
from pathlib import Path
import re
import runpy
import socket
import subprocess
import sys
import threading
import unittest
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from unittest.mock import call, patch

import requests
from scapy.all import IP, TCP
from scapy.sendrecv import send as real_send


ROOT = Path(__file__).resolve().parents[1]


def run_cli(script, *arguments):
    stdout = io.StringIO()
    stderr = io.StringIO()
    with (
        patch.object(sys, "argv", [script, *arguments]),
        contextlib.redirect_stdout(stdout),
        contextlib.redirect_stderr(stderr),
    ):
        try:
            runpy.run_path(str(ROOT / script), run_name="__main__")
        except SystemExit as error:
            code = error.code
        else:
            code = 0
    return code, stdout.getvalue(), stderr.getvalue()


def report_value(output, label):
    match = re.search(rf"^{re.escape(label)}\s*:\s*(.*)$", output, re.MULTILINE)
    if match is None:
        raise AssertionError(f"Missing report field {label!r}:\n{output}")
    return match.group(1).strip()


class CapturingSocket:
    def __init__(self, interrupt_after=None):
        self.packets = []
        self.interrupt_after = interrupt_after

    def send(self, packet):
        if len(self.packets) == self.interrupt_after:
            raise KeyboardInterrupt
        self.packets.append(IP(bytes(packet)))

    def close(self):
        pass


class MainTests(unittest.TestCase):
    def test_import_does_not_parse_cli_arguments(self):
        result = subprocess.run(
            [sys.executable, "-c", "import main"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_help_works_without_installed_dependencies(self):
        for script in ("main.py", "monitor.py"):
            with self.subTest(script=script):
                result = subprocess.run(
                    [sys.executable, "-S", script, "--help"],
                    cwd=ROOT, capture_output=True, text=True, timeout=10,
                )
                self.assertEqual(result.returncode, 0, result.stderr)
                self.assertIn("usage:", result.stdout)

    def test_preview_does_not_send_packets(self):
        with patch("scapy.all.send", side_effect=AssertionError("unexpected send")) as send:
            code, output, error = run_cli("main.py", "-d", "127.0.0.1", "-p", "8080")
        self.assertEqual(code, 0, error)
        self.assertIn("Preview", output)
        self.assertRegex(output, r"flags\s*=\s*S")
        send.assert_not_called()

    def test_invalid_input_is_rejected_before_sending(self):
        cases = (
            ("-d", "not-an-ip", "-p", "80"),
            ("-d", "::1", "-p", "80"),
            ("-d", "127.0.0.1", "-p", "0"),
            ("-d", "127.0.0.1", "-p", "65536"),
            ("-d", "127.0.0.1", "-p", "80", "--count", "0"),
            ("-d", "127.0.0.1", "-p", "80", "--count", "101"),
            ("-d", "192.0.2.1", "-p", "80", "--send"),
        )
        for arguments in cases:
            with self.subTest(arguments=arguments):
                with patch("scapy.all.send", side_effect=AssertionError("unexpected send")) as send:
                    code, _, error = run_cli("main.py", *arguments)
                self.assertEqual(code, 2, error)
                send.assert_not_called()

    def test_send_produces_exactly_the_requested_syn_packets(self):
        capture = CapturingSocket()

        def send_to_capture(packet, **options):
            return real_send(packet, socket=capture, **options)

        with patch("scapy.all.send", side_effect=send_to_capture), patch("time.sleep"):
            code, output, error = run_cli(
                "main.py", "--target", "127.0.0.1", "-p", "8080", "--send", "--count", "2",
            )
        self.assertEqual(code, 0, error)
        self.assertEqual(len(capture.packets), 2)
        for packet in capture.packets:
            self.assertEqual(packet[IP].dst, "127.0.0.1")
            self.assertEqual(packet[TCP].dport, 8080)
            self.assertEqual(int(packet[TCP].flags), 2)
        self.assertIn("2", output)

    def test_send_errors_are_visible_and_return_failure(self):
        for failure in (PermissionError("raw socket denied"), OSError("adapter unavailable")):
            with self.subTest(failure=failure):
                with patch("scapy.all.send", side_effect=failure):
                    code, _, error = run_cli(
                        "main.py", "-d", "127.0.0.1", "-p", "8080", "--send",
                    )
                self.assertEqual(code, 1, error)
                self.assertIn(str(failure), error)

    def test_partial_scapy_send_is_reported_as_interrupted(self):
        capture = CapturingSocket(interrupt_after=1)

        def send_to_capture(packet, **options):
            return real_send(packet, socket=capture, **options)

        with patch("scapy.all.send", side_effect=send_to_capture), patch("time.sleep"):
            code, output, error = run_cli(
                "main.py", "-d", "127.0.0.1", "-p", "8080", "--send", "--count", "3",
            )
        self.assertEqual(code, 130, error)
        self.assertEqual(len(capture.packets), 1)
        self.assertIn("1/3", output)

    def test_keyboard_interrupt_returns_130(self):
        with patch("scapy.all.send", side_effect=KeyboardInterrupt):
            code, _, _ = run_cli("main.py", "-d", "127.0.0.1", "-p", "8080", "--send")
        self.assertEqual(code, 130)

    def test_missing_dependency_has_install_instructions(self):
        result = subprocess.run(
            [sys.executable, "-S", "main.py", "-d", "127.0.0.1", "-p", "8080"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("pip install -r requirements.txt", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


class LocalHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        self.server.paths.append(self.path)
        if self.path == "/slow":
            threading.Event().wait(0.15)
        status = next(self.server.statuses, 200)
        if self.path in ("/redirect", "/redirect-body"):
            status = 302
        self.send_response(status)
        if status == 302:
            self.send_header("Location", "/ok")
        length = "10000000" if self.path == "/headers-only" else "1" if self.path == "/redirect-body" else "0"
        self.send_header("Content-Length", length)
        self.end_headers()
        if self.path == "/redirect-body":
            self.wfile.flush()
            threading.Event().wait(0.2)
            try:
                self.wfile.write(b"x")
            except (BrokenPipeError, ConnectionResetError):
                pass

    def log_message(self, *args):
        pass


class MonitorTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.server = ThreadingHTTPServer(("127.0.0.1", 0), LocalHandler)
        cls.server.paths = []
        cls.server.statuses = iter(())
        cls.thread = threading.Thread(target=cls.server.serve_forever, daemon=True)
        cls.thread.start()
        cls.url = f"http://127.0.0.1:{cls.server.server_port}"

    @classmethod
    def tearDownClass(cls):
        cls.server.shutdown()
        cls.server.server_close()
        cls.thread.join(timeout=2)

    def setUp(self):
        self.server.paths.clear()
        self.server.statuses = iter(())
        self.request = requests.Session.request

    def run_monitor(self, *arguments):
        def local_request(session, method, url, **options):
            # Keep regressions in the old hardcoded target offline, too.
            if not url.startswith(self.url + "/"):
                raise KeyboardInterrupt
            return self.request(session, method, url, **options)

        with patch("requests.sessions.Session.request", autospec=True, side_effect=local_request), patch("time.sleep"):
            return run_cli("monitor.py", *arguments)

    def test_import_does_not_make_requests(self):
        source = (
            "from unittest.mock import patch\n"
            "with patch('requests.sessions.Session.request', side_effect=KeyboardInterrupt) as get:\n"
            "    import monitor\n"
            "    assert not get.called, 'import must not start requests'\n"
        )
        result = subprocess.run(
            [sys.executable, "-c", source],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 0, result.stderr)
        self.assertEqual(result.stdout, "")

    def test_successful_requests_stop_at_requested_count(self):
        code, output, error = self.run_monitor("--url", self.url + "/ok", "--count", "3")
        self.assertEqual(code, 0, error)
        self.assertEqual(self.server.paths, ["/ok", "/ok", "/ok"])
        self.assertEqual(report_value(output, "Total Requests"), "3")
        self.assertEqual(report_value(output, "Successful Requests"), "3")
        self.assertEqual(report_value(output, "Failed Requests"), "0")

    def test_default_target_uses_configured_https_domain(self):
        def local_request(session, method, url, **options):
            self.assertEqual(url, "https://subtrack-teal-theta.vercel.app:443/")
            return self.request(session, method, self.url + "/configured", **options)

        with patch("requests.sessions.Session.request", autospec=True, side_effect=local_request):
            code, output, error = run_cli("monitor.py")
        self.assertEqual(code, 0, error)
        self.assertEqual(self.server.paths, ["/configured"])
        self.assertEqual(report_value(output, "Target"), "https://subtrack-teal-theta.vercel.app:443/")
        self.assertEqual(report_value(output, "Total Requests"), "1")
        self.assertEqual(report_value(output, "Successful Requests"), "1")

    def test_request_count_can_exceed_one_hundred(self):
        code, output, error = self.run_monitor("--url", self.url + "/ok", "--count", "101")
        self.assertEqual(code, 0, error)
        self.assertEqual(len(self.server.paths), 101)
        self.assertEqual(report_value(output, "Total Requests"), "101")
        self.assertEqual(report_value(output, "Successful Requests"), "101")

    def test_zero_count_continues_until_interrupted_with_partial_results(self):
        self.server.statuses = iter((200, 503, 200))

        def interrupt_after_three(session, method, url, **options):
            self.assertEqual(url, self.url + "/ok")
            if len(self.server.paths) == 3:
                raise KeyboardInterrupt
            return self.request(session, method, url, **options)

        with (
            patch("requests.sessions.Session.request", autospec=True, side_effect=interrupt_after_three),
            patch("time.sleep") as pause,
        ):
            code, output, error = run_cli("monitor.py", "--url", self.url + "/ok", "--count", "0")
        self.assertEqual(code, 130, error)
        self.assertEqual(self.server.paths, ["/ok", "/ok", "/ok"])
        self.assertEqual(report_value(output, "Total Requests"), "3")
        self.assertEqual(report_value(output, "Successful Requests"), "2")
        self.assertEqual(report_value(output, "Failed Requests"), "1")
        self.assertIn("unlimited", output)
        self.assertIn("TEST INTERRUPTED", output)
        self.assertEqual(pause.call_args_list, [call(1), call(1), call(1)])

    def test_http_errors_are_counted_as_failed_requests(self):
        self.server.statuses = iter((200, 204, 404, 500))
        code, output, _ = self.run_monitor("--url", self.url + "/mixed", "-n", "4")
        self.assertEqual(code, 1)
        self.assertEqual(report_value(output, "Total Requests"), "4")
        self.assertEqual(report_value(output, "Successful Requests"), "2")
        self.assertEqual(report_value(output, "Failed Requests"), "2")
        for status in (200, 204, 404, 500):
            self.assertRegex(output, rf"(?m)^\s+{status}: 1$")

    def test_redirect_does_not_add_unrequested_network_calls(self):
        code, output, _ = self.run_monitor("--url", self.url + "/redirect")
        self.assertEqual(code, 1)
        self.assertEqual(self.server.paths, ["/redirect"])
        self.assertEqual(report_value(output, "Failed Requests"), "1")
        self.assertRegex(output, r"(?m)^\s+302: 1$")

    def test_redirect_status_is_preserved_without_waiting_for_its_body(self):
        code, output, error = self.run_monitor(
            "--url", self.url + "/redirect-body", "--timeout", "0.05",
        )
        self.assertEqual(code, 1)
        self.assertEqual(self.server.paths, ["/redirect-body"])
        self.assertRegex(output, r"(?m)^\s+302: 1$")
        self.assertNotEqual(report_value(output, "Average Latency"), "N/A")
        self.assertEqual(error, "")

    def test_latency_checks_headers_without_downloading_the_body(self):
        code, output, error = self.run_monitor("--url", self.url + "/headers-only")
        self.assertEqual(code, 0, error)
        self.assertEqual(report_value(output, "Successful Requests"), "1")
        self.assertRegex(report_value(output, "Average Latency"), r"^\d+\.\d{2} ms$")

    def test_timeout_is_reported_as_a_failed_request(self):
        code, output, error = self.run_monitor(
            "--url", self.url + "/slow", "--timeout", "0.02",
        )
        self.assertEqual(code, 1)
        self.assertEqual(report_value(output, "Total Requests"), "1")
        self.assertEqual(report_value(output, "Failed Requests"), "1")
        self.assertEqual(report_value(output, "Average Latency"), "N/A")
        self.assertIn("timed out", error.lower())

    def test_connection_failure_is_reported(self):
        with socket.socket() as unused:
            unused.bind(("127.0.0.1", 0))
            url = f"http://127.0.0.1:{unused.getsockname()[1]}/"

            def local_request(session, method, target, **options):
                if target != url:
                    raise KeyboardInterrupt
                return self.request(session, method, target, **options)

            with patch("requests.sessions.Session.request", autospec=True, side_effect=local_request):
                code, output, error = run_cli("monitor.py", "--url", url, "--timeout", "0.1")
        self.assertEqual(code, 1)
        self.assertEqual(report_value(output, "Failed Requests"), "1")
        self.assertTrue(error.strip())

    def test_repeated_runs_start_with_fresh_statistics(self):
        for _ in range(2):
            code, output, error = self.run_monitor("--url", self.url + "/ok")
            self.assertEqual(code, 0, error)
            self.assertEqual(report_value(output, "Total Requests"), "1")
            self.assertEqual(report_value(output, "Successful Requests"), "1")

    def test_invalid_arguments_fail_before_any_request(self):
        cases = (
            ("--url", ""),
            ("--url", "file:///etc/passwd"),
            ("--url", "http://"),
            ("--url", "http://127.0.0.1:65536/"),
            ("--url", "http://user:password@127.0.0.1/"),
            ("--url", self.url + "/", "--count", "-1"),
            ("--url", self.url + "/", "--timeout", "0"),
            ("--url", self.url + "/", "--timeout", "nan"),
            ("--url", self.url + "/", "--timeout", "inf"),
            ("--url", self.url + "/", "--timeout", "61"),
        )
        for arguments in cases:
            with self.subTest(arguments=arguments):
                with patch("requests.sessions.Session.request", side_effect=KeyboardInterrupt) as get:
                    code, _, error = run_cli("monitor.py", *arguments)
                self.assertEqual(code, 2, error)
                get.assert_not_called()

    def test_interruption_prints_partial_results(self):
        def interrupt_after_first(session, method, url, **options):
            if self.server.paths or not url.startswith(self.url + "/"):
                raise KeyboardInterrupt
            return self.request(session, method, url, **options)

        with patch("requests.sessions.Session.request", autospec=True, side_effect=interrupt_after_first), patch("time.sleep"):
            code, output, _ = run_cli("monitor.py", "--url", self.url + "/ok", "--count", "3")
        self.assertEqual(code, 130)
        self.assertEqual(report_value(output, "Total Requests"), "1")
        self.assertEqual(report_value(output, "Successful Requests"), "1")
        self.assertIn("INTERRUPTED", output)

    def test_interruption_before_first_response_has_empty_statistics(self):
        with patch("requests.sessions.Session.request", side_effect=KeyboardInterrupt):
            code, output, _ = run_cli("monitor.py", "--url", self.url + "/ok")
        self.assertEqual(code, 130)
        self.assertEqual(report_value(output, "Total Requests"), "0")
        self.assertEqual(report_value(output, "Average Latency"), "N/A")

    def test_missing_dependency_has_install_instructions(self):
        result = subprocess.run(
            [sys.executable, "-S", "monitor.py", "--url", self.url + "/ok"],
            cwd=ROOT, capture_output=True, text=True, timeout=10,
        )
        self.assertEqual(result.returncode, 1)
        self.assertIn("pip install -r requirements.txt", result.stderr)
        self.assertNotIn("Traceback", result.stderr)


if __name__ == "__main__":
    unittest.main()
