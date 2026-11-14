"""Focused HTTP safety checks that also run with the standard library alone."""

import json
import os
import tempfile
import threading
import unittest
from http.client import HTTPConnection
from pathlib import Path
from unittest.mock import patch

import api_server
from docstring import docstring_checker
from scanner.walker import walk_project
from scanner.parser_dispatch import parse_file_report


class ApiSecurityTests(unittest.TestCase):
    def setUp(self):
        self.server = api_server.ThreadingHTTPServer(("127.0.0.1", 0), api_server.ApiRequestHandler)
        self.thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.thread.start()

    def tearDown(self):
        self.server.shutdown()
        self.server.server_close()
        self.thread.join()

    def request(self, method, path, body=None, headers=None):
        conn = HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            conn.request(method, path, body=body, headers=headers or {})
            response = conn.getresponse()
            return response.status, dict(response.getheaders()), response.read()
        finally:
            conn.close()

    def test_realpath_allowlist_blocks_symlink_escape(self):
        root = os.path.abspath("allowed")
        link = os.path.join(root, "link.py")
        target = os.path.abspath(os.path.join("outside", "secret.py"))
        realpath = os.path.realpath
        with patch.dict(os.environ, {"MAP_PROJECT_ALLOWED_ROOT": root}), \
             patch.object(api_server.os.path, "realpath", side_effect=lambda p: target if p == link else realpath(p)):
            with self.assertRaises(PermissionError):
                api_server._enforce_allowed_path(link)

    def test_cors_is_opt_in_and_exact(self):
        with patch.dict(os.environ, {"MAP_PROJECT_CORS_ORIGINS": "https://example.test"}):
            _, headers, _ = self.request("OPTIONS", "/api/scan", headers={"Origin": "https://bad.test"})
            self.assertNotIn("Access-Control-Allow-Origin", headers)
            _, headers, _ = self.request("OPTIONS", "/api/scan", headers={"Origin": "https://example.test"})
            self.assertEqual(headers["Access-Control-Allow-Origin"], "https://example.test")

    def test_large_body_is_rejected_without_reading_it(self):
        status, _, body = self.request("POST", "/api/scan", headers={"Content-Length": str(1024 * 1024 + 1)})
        self.assertEqual(status, 400)
        self.assertEqual(json.loads(body)["error"], "bad-request")

    def test_non_loopback_requires_opt_in(self):
        with self.assertRaises(ValueError):
            api_server.serve_api("0.0.0.0", 0)

    def test_walker_stops_at_file_limit(self):
        class IncludeAll:
            def maybe_load(self, directory):
                pass

            def is_ignored(self, path):
                return False

        with patch("scanner.walker.os.walk", return_value=iter([("root", [], ["a.py", "b.py"])])):
            with self.assertRaisesRegex(ValueError, "file limit"):
                walk_project("root", IncludeAll(), max_files=1)

    def test_disappearing_file_is_reported_without_crashing(self):
        with patch("scanner.parser_dispatch.os.path.getsize", side_effect=FileNotFoundError("gone")):
            report = parse_file_report("gone.py")
        self.assertEqual(report["diagnostics"][0]["code"], "file-unavailable")

    def test_builtin_docstring_standards_exist(self):
        self.assertTrue(Path(docstring_checker._STANDARDS_PATH).is_file())

    def test_parse_file_and_error_responses(self):
        with tempfile.TemporaryDirectory() as root:
            path = Path(root) / "sample.py"
            path.write_text("def example():\n    return 1\n", encoding="utf-8")
            with patch.dict(os.environ, {"MAP_PROJECT_ALLOWED_ROOT": root}):
                payload = json.dumps({"path": str(path)})
                status, _, body = self.request("POST", "/api/parse-file", payload)
                self.assertEqual(status, 200)
                self.assertTrue(any(item.get("name") == "example" for item in json.loads(body)["report"]["defs"]))
                status, _, _ = self.request("POST", "/api/parse-file", json.dumps({"path": str(path) + ".missing"}))
                self.assertEqual(status, 404)
                status, _, _ = self.request("POST", "/api/parse-file", json.dumps({"path": __file__}))
                self.assertEqual(status, 403)
                unsupported = Path(root) / "sample.unsupported"
                unsupported.write_text("sample", encoding="utf-8")
                status, _, _ = self.request("POST", "/api/parse-file", json.dumps({"path": str(unsupported)}))
                self.assertEqual(status, 400)

    def test_bad_requests_and_unknown_routes(self):
        for body in ("{", "[]"):
            status, _, response = self.request("POST", "/api/scan", body)
            self.assertEqual(status, 400)
            self.assertEqual(json.loads(response)["error"], "bad-request")
        self.assertEqual(self.request("GET", "/api/scan")[0], 404)
        self.assertEqual(self.request("GET", "/missing")[0], 404)

    def test_filter_exposure_preserves_input(self):
        exposure = {"formats": {"produce": {"json": [{"confidence": 0.2}, {"confidence": 0.9}]}}}
        filtered = api_server._filter_exposure(exposure, 0.5)
        self.assertEqual(len(filtered["formats"]["produce"]["json"]), 1)
        self.assertEqual(len(exposure["formats"]["produce"]["json"]), 2)

    def test_scan_confidence_filters_reports_and_exposure(self):
        root = os.getcwd()
        reports = [{"path": "low.py", "parser": {"confidence": 0.2}},
                   {"path": "high.py", "parser": {"confidence": 0.9}}]
        exposure = {"schemas": [{"confidence": 0.2}, {"confidence": 0.9}]}
        with patch.dict(os.environ, {"MAP_PROJECT_ALLOWED_ROOT": root}), \
             patch.object(api_server, "_collect_file_reports", return_value=reports), \
             patch.object(api_server, "build_exposure", return_value=exposure):
            body = json.dumps({"root": root, "include_file_reports": True, "include_structure": False})
            status, _, response = self.request("POST", "/api/scan?min_confidence=0.5", body)
        data = json.loads(response)
        self.assertEqual(status, 200)
        self.assertEqual([r["path"] for r in data["file_reports"]], ["high.py"])
        self.assertEqual(len(data["feature_exposure"]["schemas"]), 1)

    def test_served_contract_matches_checked_in_file(self):
        status, _, response = self.request("GET", "/openapi.json")
        contract = Path(api_server.__file__).with_name("openapi.json")
        self.assertEqual(status, 200)
        self.assertEqual(json.loads(response), json.loads(contract.read_text(encoding="utf-8")))


if __name__ == "__main__":
    unittest.main()
