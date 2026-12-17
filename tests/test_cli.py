"""Exercise the same commands and exit codes documented in the README."""

import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path


CLI = Path(__file__).resolve().parents[1] / "roblox_build_check.py"


class CliTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        self.project_dir = self.root / "game"
        self.project_dir.mkdir()
        self.project = self.project_dir / "demo.project.json"
        self.manifest = self.project_dir / "demo.stamp.json"
        self.write_project({"$className": "DataModel"})

    def write_project(self, tree):
        self.project.write_text(json.dumps({"name": "Demo", "tree": tree}), encoding="utf-8")

    def write_files_for_stamp(self):
        self.source = self.root / "source.txt"
        self.output = self.project_dir / "generated.txt"
        self.source.write_bytes(b"fresh")
        self.output.write_bytes(b"FRESH")

    def run_cli(self, *args, code=0):
        result = subprocess.run(
            [sys.executable, str(CLI), *map(str, args)],
            cwd=self.root,
            env={**os.environ, "PYTHONUTF8": "1"},
            capture_output=True,
            text=True,
            encoding="utf-8",
            check=False,
        )
        self.assertEqual(result.returncode, code, result.stdout + result.stderr)
        self.assertNotIn("Traceback", result.stderr)
        return result.stdout + result.stderr

    def stamp(self, code=0):
        return self.run_cli(
            "stamp", self.manifest.relative_to(self.root),
            "--output", "generated.txt", "--input", "../source.txt", code=code,
        )

    def check(self, code=0, with_manifest=False):
        args = [self.project.relative_to(self.root)]
        if with_manifest:
            args.extend(["--manifest", self.manifest.relative_to(self.root)])
        return self.run_cli("check", *args, code=code)

    def test_nested_targets_use_project_directory_and_skip_metadata(self):
        (self.project_dir / "папка demo").mkdir()
        (self.root / "shared.txt").write_text("shared", encoding="utf-8")
        self.write_project({
            "ReplicatedStorage": {
                "Folder": {"$path": "папка demo"},
                "Shared": {"$path": "../shared.txt"},
                "Notes": {"$path": {"optional": "missing.txt"}},
                "Default": {"$path": None},
                "$properties": {"$path": "not a tree node"},
                "$attributes": {"$path": "not a tree node either"},
            },
        })
        self.assertIn("OK:", self.check())

    def test_missing_required_target_fails_even_with_explicit_class(self):
        self.write_project({
            "Workspace": {
                "First": {"$className": "Folder", "$path": "absent.rbxm"},
                "Second": {"$path": "missing.txt"},
            },
        })
        report = self.check(code=1)
        self.assertIn("tree['Workspace']['First'].$path: missing target 'absent.rbxm'", report)
        self.assertIn("tree['Workspace']['Second'].$path: missing target 'missing.txt'", report)

    def test_malformed_projects_report_usage_errors(self):
        for tree in ([], {"Widget": {}, "Bad": []}, {"$path": 22}, {"$path": {"optional": None}}):
            with self.subTest(tree=tree):
                self.write_project(tree)
                self.assertIn("error:", self.check(code=2))
        self.project.write_text('{"name": "Demo", "tree": { /* JSONC */ }}', encoding="utf-8")
        self.assertIn("invalid JSON", self.check(code=2))

    def test_content_not_mtime_and_check_does_not_write(self):
        self.write_files_for_stamp()
        self.stamp()
        original = self.manifest.read_bytes()
        source_stat = self.source.stat()
        os.utime(self.source, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns + 10**9))
        self.assertIn("OK:", self.check(with_manifest=True))
        self.source.write_bytes(b"other")
        os.utime(self.source, ns=(source_stat.st_atime_ns, source_stat.st_mtime_ns))
        self.assertIn("input '../source.txt' changed since stamp", self.check(code=1, with_manifest=True))
        self.assertEqual(self.manifest.read_bytes(), original)

    def test_changed_output_and_missing_input_reported_together(self):
        self.write_files_for_stamp()
        self.stamp()
        self.source.unlink()
        self.output.write_bytes(b"wrong generated content")
        report = self.check(code=1, with_manifest=True)
        self.assertIn("missing input '../source.txt'", report)
        self.assertIn("output 'generated.txt' changed since stamp", report)
        self.output.unlink()
        self.assertIn("missing output 'generated.txt'", self.check(code=1, with_manifest=True))

    def test_missing_or_invalid_stamp(self):
        self.assertIn("missing stamp", self.check(code=1, with_manifest=True))
        self.assertFalse(self.manifest.exists())
        self.manifest.write_bytes(b'{"version":1,"output":"x","sha256":{"x":"invalid"}}')
        self.assertIn("invalid output or file hashes", self.check(code=2, with_manifest=True))
        self.manifest.write_bytes(b'{"version":true}')
        self.assertIn("expected a version 1 stamp", self.check(code=2, with_manifest=True))

    def test_stamp_preserves_non_stamp_and_can_refresh_valid_stamp(self):
        self.write_files_for_stamp()
        original = self.project.read_bytes()
        report = self.run_cli(
            "stamp", self.project, "--output", self.output.name,
            "--input", "../source.txt", code=2,
        )
        self.assertIn("refusing to overwrite", report)
        self.assertEqual(self.project.read_bytes(), original)

        self.stamp()
        self.source.write_bytes(b"updated")
        self.output.write_bytes(b"UPDATED")
        self.check(code=1, with_manifest=True)
        self.stamp()
        self.check(with_manifest=True)


    def test_stamp_rejects_output_alias_and_keeps_prior_manifest_on_failure(self):
        self.write_files_for_stamp()
        self.stamp()
        original = self.manifest.read_bytes()
        self.run_cli("stamp", self.manifest, "--output", self.output.name, "--input", self.output.name, code=2)
        self.run_cli(
            "stamp", self.manifest, "--output", self.manifest.name,
            "--input", "../source.txt", code=2,
        )
        self.source.unlink()
        self.stamp(code=2)
        self.assertEqual(self.manifest.read_bytes(), original)


if __name__ == "__main__":
    unittest.main()
