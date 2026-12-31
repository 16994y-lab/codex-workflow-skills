"""In-memory synthetic fixtures only. No device, trace or local log required."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "windows-popup-audit" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import handle_trend


HEADER = "utc,system_handles\n"
FIRST = "2030-01-01T00:00:00Z,100\n"


class HandleTrendTests(unittest.TestCase):
    def test_offsets_gap_boundary_and_memory(self):
        report = handle_trend.summarize(io.StringIO(
            "utc,system_handles,nonpaged_MiB,ignored\n"
            "2030-01-01T08:00:00+08:00,100,25.2,private\n"
            "2030-01-01T00:01:30Z,140,26,private\n"
            "2030-01-01T00:03:00.1Z,80,23.1,private\n"
            "2030-01-01T00:03:30.100Z,92,25,private\n"
        ))
        self.assertFalse(report["boot_id_present"])
        self.assertNotIn("private", json.dumps(report))
        self.assertEqual(report["valid_samples"], 4)
        part, = report["segments"]
        self.assertEqual(part["first_utc"], "2030-01-01T00:00:00Z")
        self.assertEqual(part["last_utc"], "2030-01-01T00:03:30.100000Z")
        self.assertEqual(part["span_seconds"], 210.1)
        self.assertEqual(part["observed_seconds"], 120)
        self.assertEqual(part["gap_count"], 1)
        self.assertEqual(part["largest_gap_seconds"], 90.1)
        self.assertEqual(part["nonpaged_MiB"]["delta"], -0.2)
        self.assertEqual(part["system_handles"], {
            "first": 100, "last": 92, "min": 80, "max": 140, "delta": -8,
            "peak_utc": "2030-01-01T00:01:30Z",
            "largest_rise": {"amount": 40, "from_utc": "2030-01-01T00:00:00Z",
                             "to_utc": "2030-01-01T00:01:30Z", "seconds": 90},
        })
        self.assertEqual(part["nonpaged_MiB"]["largest_rise"]["amount"], 1.9)

    def test_rise_excludes_gaps_and_preserves_first_peak(self):
        part, = handle_trend.summarize(io.StringIO(
            HEADER + FIRST + "2030-01-01T00:00:05Z,98\n"
            "2030-01-01T00:03:00Z,200\n2030-01-01T00:03:10Z,200\n"
        ))["segments"]
        self.assertEqual(part["system_handles"]["peak_utc"], "2030-01-01T00:03:00Z")
        self.assertIsNone(part["system_handles"]["largest_rise"])
        self.assertEqual(part["system_handles"]["delta"], 100)

    def test_boot_boundaries_are_never_counted(self):
        report = handle_trend.summarize(io.StringIO(
            "utc,system_handles,boot_id\n"
            "2030-01-01T00:00:00Z,100,secret-A\n"
            "2030-01-01T00:00:10Z,150,secret-A\n"
            "2030-01-01T00:15:30Z,40,secret-B\n"
        ))
        self.assertTrue(report["boot_id_present"])
        self.assertNotIn("secret", json.dumps(report))
        first, second = report["segments"]
        self.assertEqual(first["system_handles"]["delta"], 50)
        self.assertEqual(first["gap_count"], 0)
        self.assertEqual(second["system_handles"]["delta"], 0)
        self.assertIsNone(second["system_handles"]["largest_rise"])
        self.assertEqual(second["largest_gap_seconds"], 0)
        self.assertEqual(second["observed_seconds"], 0)

    def test_malformed_input_fails_as_a_whole(self):
        start = HEADER + FIRST
        for error, data in [
            ("invalid_header", "utc,system_handles,utc\n"),
            ("no_samples", HEADER),
            ("missing_boot_id", "utc,system_handles,boot_id\n2030-01-01T00:00:00Z,2,\n"),
            ("noncontiguous_boot_id", "utc,system_handles,boot_id\n"
             "2030-01-01T00:00:00Z,2,A\n2030-01-01T00:00:01Z,3,B\n2030-01-01T00:00:02Z,4,A\n"),
            ("duplicate_time", start + "2030-01-01T08:00:00+08:00,999\n"),
            ("out_of_order", start + "2029-12-31T23:59:59Z,1\n"),
            ("expected_iso_timestamp_with_timezone", start + "2030-01-01T00:00:01,3\n"),
            ("invalid_timestamp", start + "2030-02-30T00:00:00Z,2\n"),
            ("wrong_column_count", start + "\n"),
            ("malformed_csv", start + '"unterminated'),
            ("invalid_system_handles", start + "2030-01-01T00:00:01Z,-1\n"),
            ("invalid_nonpaged_MiB", "utc,system_handles,nonpaged_MiB\n2030-01-01T00:00:00Z,2,NaN\n"),
        ]:
            with self.subTest(error=error), self.assertRaises(handle_trend.InputError) as caught:
                handle_trend.summarize(io.StringIO(data))
            self.assertEqual(caught.exception.details["error"], error)

    def test_csv_cli_reads_bom_and_discloses_no_paths(self):
        payload = "\ufeff" + HEADER + FIRST + "2030-01-01T00:00:09Z,105\n"
        raw = io.BytesIO(payload.encode("utf-8"))
        out = io.StringIO()
        with patch.object(Path, "is_file", return_value=True), \
             patch.object(Path, "open", side_effect=lambda mode, **kw: io.TextIOWrapper(raw, **kw)), \
             redirect_stdout(out):
            result = handle_trend.main(["anonymous.csv", "--max-gap-seconds", "8"])
        self.assertEqual(result, 0)
        self.assertNotIn("anonymous", out.getvalue())
        self.assertEqual(json.loads(out.getvalue())["segments"][0]["gap_count"], 1)

    def test_errors_do_not_echo_user_input(self):
        for args in [["//not-local/private.csv"], ["https://example.invalid/private.csv"],
                     ["private.csv", "--max-gap-seconds", "wrong"], ["--private"]]:
            out = io.StringIO()
            with patch.object(Path, "open") as opened, redirect_stdout(out):
                result = handle_trend.main(args)
            self.assertEqual(result, 2)
            self.assertNotIn("private", out.getvalue())
            self.assertIn("error", json.loads(out.getvalue()))
            opened.assert_not_called()


if __name__ == "__main__":
    unittest.main()
