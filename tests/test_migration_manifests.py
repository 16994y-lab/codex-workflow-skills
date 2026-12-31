"""Synthetic, in-memory manifest comparisons. No files are scanned or written."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "project-migration-audit" / "scripts"
sys.path.insert(0, str(SCRIPTS))
import compare_manifests as cli


HEADER = "path,size,sha256\n"
A, B = "ab" * 32, "cd" * 32


def entry(name="demo.txt", size=12, digest=A):
    return f"{name},{size},{digest}\n"


def run(left, right, args=("first-private.csv", "second-private.csv")):
    def open_csv(path, **options):
        data = {args[0]: left, args[1]: right}[str(path)]
        raw = io.BytesIO(data if isinstance(data, bytes) else data.encode("utf-8"))
        return io.TextIOWrapper(raw, encoding=options["encoding"], newline=options["newline"])

    output = io.StringIO()
    with patch.object(Path, "is_file", return_value=True), \
            patch.object(Path, "samefile", return_value=False), \
            patch.object(Path, "open", autospec=True, side_effect=open_csv), \
            redirect_stdout(output):
        code = cli.main(list(args))
    return code, json.loads(output.getvalue())


class ManifestTests(unittest.TestCase):
    def test_same_file_or_alias_cannot_confirm_a_copy(self):
        output = io.StringIO()
        with patch.object(Path, "is_file", return_value=True), \
                patch.object(Path, "samefile", return_value=True), \
                patch.object(Path, "open") as opened, redirect_stdout(output):
            self.assertEqual(cli.main(["private.csv", "alias.csv"]), 2)
            self.assertEqual(json.loads(output.getvalue())["error"], "same_manifest_file")
            opened.assert_not_called()

    def test_normalization_and_reordered_entries(self):
        left = "\ufeff" + HEADER + entry(r'"目录\a,b.txt"') + entry("empty", 0, B)
        right = f'sha256,size,path\r\n{B},0,empty\r\n{A.upper()},12,"目录/a,b.txt"\r\n'
        code, result = run(left, right)
        self.assertEqual(code, 0)
        self.assertEqual(result["result"], "equal")
        self.assertEqual(result["source_bytes"], 12)
        self.assertEqual(result["mismatch_count"], 0)

    def test_differences_are_disjoint_and_anonymous(self):
        left = HEADER + entry("size") + entry("hash") + entry("both") + entry("private-only")
        right = HEADER + entry("size", 10) + entry("hash", 12, B) + entry("both", 7, B) + entry("new", 3)
        code, result = run(left, right)
        self.assertEqual(code, 1)
        self.assertEqual(result, {
            "result": "different", "source_count": 4, "source_bytes": 48,
            "destination_count": 4, "destination_bytes": 32,
            "missing_count": 1, "extra_count": 1, "mismatch_count": 3,
        })

    def test_paths(self):
        for name in ("", "/root", r"\root", r"X:\a", "X:relative", r"\\server\dir",
                     "../a", r"x\..\y", "./a", "a/.", "a//b", "a/", "a:stream",
                     "nul.txt", "a/COM1", "trail. ", "a\x00b"):
            with self.subTest(name=name):
                self.assertEqual(run(HEADER + entry(name), HEADER + entry())[0], 2)

    def test_aliases_and_collisions_on_either_side(self):
        for names in [(r"a\b", "a/b"), ("A", "a"), ("A/x", "a/y"),
                      ("a", "a/b"), ("a/b", "a")]:
            bad = HEADER + entry(names[0]) + entry(names[1])
            with self.subTest(names=names):
                self.assertEqual(run(HEADER + entry(), bad)[0], 2)
                self.assertEqual(run(bad, HEADER + entry())[0], 2)
        self.assertEqual(run(HEADER + entry("X"), HEADER + entry("x"))[0], 2)

    def test_malformed_input_gives_no_partial_diff(self):
        malformed = ["", HEADER, "path,path,sha256\n" + entry(), HEADER + 'bad,"quote\n',
                     HEADER + "missing,column\n", b"\xff\xfe", HEADER + entry() + "\n"]
        malformed.extend(HEADER + entry("private", size) for size in ("-1", "+3", "1.2", "", "NaN", 2**63))
        malformed.extend(HEADER + entry("private", 1, h) for h in (A[:-1], A + "0", "x" * 64, ""))
        for bad in malformed:
            with self.subTest(bad=bad):
                code, result = run(HEADER + entry(), bad)
                self.assertEqual(code, 2)
                self.assertEqual(result["result"], "invalid")
                self.assertEqual(set(result), {"result", "error"})
                self.assertNotIn("private", json.dumps(result))
                self.assertNotIn(A, json.dumps(result))

    def test_external_paths_never_open(self):
        for name in ("https://example.invalid/a", r"\\server\private", "//server/private"):
            with patch.object(Path, "is_file") as probe, redirect_stdout(io.StringIO()):
                self.assertEqual(cli.main([name, "dest.csv"]), 2)
                probe.assert_not_called()


if __name__ == "__main__":
    unittest.main()
