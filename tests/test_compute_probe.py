"""Synthetic inventory only. Never launch a device command or read package metadata."""
from contextlib import redirect_stderr, redirect_stdout
from functools import partial
import io
import json
from pathlib import Path
import subprocess
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

SCRIPTS = Path(__file__).resolve().parents[1] / "compute-colab-runner" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import probe_resources as probe


class ComputeProbeTests(unittest.TestCase):
    def test_paths_are_opt_in_and_metadata_failures_are_local(self):
        def report(*args):
            out = io.StringIO()
            with redirect_stdout(out):
                self.assertEqual(probe.main(["--disk-path", "private-project", *args]), 0)
            return json.loads(out.getvalue())

        disk = SimpleNamespace(total=100, free=30)
        target = Path("private-project")
        versions = [PermissionError("private"), "1.2", KeyError("Version"),
                    probe.importlib.metadata.PackageNotFoundError(), ValueError("private")]
        collect = partial(probe.collect, gpu_query=lambda: {}, power_query=lambda: {})
        with patch.object(probe, "collect", collect), \
             patch.object(Path, "resolve", return_value=target), \
             patch.object(Path, "is_dir", return_value=True), \
             patch.object(probe.shutil, "disk_usage", return_value=disk), \
             patch.object(probe.sys, "executable", "private-python"), \
             patch.object(probe.platform, "machine", return_value="x86_64"), \
             patch.object(probe.platform, "system", return_value="Linux"), \
             patch.object(probe.os, "cpu_count", return_value=2), \
             patch.object(probe, "memory_bytes", return_value={}), \
             patch.object(probe.importlib.metadata, "version", side_effect=versions * 2):
            public = report()
            local = report("--include-paths")
        self.assertNotIn("private", json.dumps(public))
        self.assertIsNone(public["python_executable"])
        self.assertEqual(public["disk_bytes"], {"path": None, "total": 100, "free": 30})
        self.assertEqual(public["installed_packages"],
                         {"torch": None, "numpy": "1.2", "Pillow": None,
                          "tensorflow": None, "jax": None})
        self.assertEqual(local["python_executable"], "private-python")
        self.assertEqual(local["disk_bytes"]["path"], str(target))

    def test_cli_rejects_remote_paths_and_bad_flags_before_resolution(self):
        for args in [["--disk-path", path] for path in
                     ("", "//private/data", r"\\private\data", "https://private/data")] + [
                         ["--disk-path", "private", "--include"], ["--private"]]:
            out = io.StringIO()
            with self.subTest(args=args), patch.object(Path, "resolve") as resolve, \
                 redirect_stdout(out), redirect_stderr(out):
                self.assertEqual(probe.main(args), 2)
                resolve.assert_not_called()
                self.assertNotIn("private", out.getvalue())
                self.assertIn("error", json.loads(out.getvalue()))

    def test_unreadable_directory_does_not_echo_input(self):
        out = io.StringIO()
        with patch.object(Path, "resolve", side_effect=PermissionError("private")), \
             redirect_stdout(out):
            self.assertEqual(probe.main(["--disk-path", "private"]), 2)
        self.assertNotIn("private", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["error"], "PermissionError")

    def test_gpu_memory_is_finite_or_unknown(self):
        csv_data = '"GPU, A", 1024, 0, 1\nGPU B, 1e999, -3, 2\nGPU C, N/A, NaN, 3\n'
        runner = Mock(return_value=SimpleNamespace(returncode=0, stdout=csv_data))
        result = probe.query_gpu(runner, lambda name: name)
        json.dumps(result, allow_nan=False)
        first, second, third = result["devices"]
        self.assertEqual(first, {"name": "GPU, A", "total_mib": 1024,
                                 "free_mib": 0, "driver": "1"})
        for gpu in (second, third):
            self.assertIsNone(gpu["total_mib"])
            self.assertIsNone(gpu["free_mib"])

    def test_gpu_errors_do_not_leak_command_output(self):
        runner = Mock()
        self.assertEqual(probe.query_gpu(runner, lambda _: None)["status"], "unavailable")
        runner.assert_not_called()
        for error in [subprocess.TimeoutExpired("private", 10), PermissionError("private"),
                      SimpleNamespace(returncode=0, stdout='GPU, 10, 5, "private'),
                      SimpleNamespace(returncode=1, stderr="private")]:
            with self.subTest(error=error):
                result = probe.query_gpu(Mock(side_effect=[error]), lambda _: "private")
                self.assertEqual(result["status"], "error")
                self.assertIsNone(result["devices"])
                self.assertNotIn("private", json.dumps(result))

    def test_unknown_memory_and_power_are_not_zero(self):
        with patch.object(probe.platform, "system", return_value="Linux"), \
             patch.object(probe.os, "sysconf", create=True, side_effect=[4096, 1024, -1]):
            self.assertEqual(probe.memory_bytes(), {"total": 4194304, "available": None})
            self.assertIsNone(probe.query_power()["ac_connected"])
        unknown = probe.decode_power(255, 255, 255, 0xffffffff, 255)
        for field, value in unknown.items():
            if field != "status":
                self.assertIsNone(value, field)
        low = probe.decode_power(0, 2, 10, 600, 1)
        self.assertTrue(low["battery_low"])
        self.assertFalse(low["ac_connected"])


if __name__ == "__main__":
    unittest.main()
