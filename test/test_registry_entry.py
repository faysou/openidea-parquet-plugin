import hashlib
import json
import subprocess
import sys
import tempfile
import tomllib
import unittest
from pathlib import Path
from zipfile import ZipFile

SCRIPT = Path(__file__).resolve().parents[1] / "scripts/registry-entry.py"


class RegistryEntryTest(unittest.TestCase):
    def test_append_preserves_versions_and_retry_keeps_bytes(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "publishers").mkdir()
            (root / "plugins").mkdir()
            (root / "publishers/faysou.toml").write_text('keys = ["test-key"]\n')
            entry = root / "plugins/faysou.parquet-viewer.toml"
            original = (
                'repository = "https://github.com/faysou/openidea-parquet-plugin"\n\n'
                '[[versions]]\nversion = "0.1.1"\npackage = "https://example.com/old"\n'
                'sha256 = "old-checksum"\n'
            )
            entry.write_text(original)
            package = root / "plugin.oiplugin"
            with ZipFile(package, "w") as archive:
                archive.writestr("plugin.toml", 'id = "faysou.parquet-viewer"\nversion = "0.1.2"\n')
                archive.writestr("SIGNATURE.json", json.dumps({"publisher": "faysou", "key": "test-key"}))
            command = [sys.executable, str(SCRIPT), str(package), str(root), "--tag", "v0.1.2"]
            first = subprocess.run(command, capture_output=True, text=True)
            contents = entry.read_bytes()
            retry = subprocess.run(command, capture_output=True, text=True)
            versions = tomllib.loads(contents.decode())["versions"]
            expected = {
                "version": "0.1.2",
                "package": "https://github.com/faysou/openidea-parquet-plugin/releases/download/v0.1.2/faysou.parquet-viewer-0.1.2.oiplugin",
                "sha256": hashlib.sha256(package.read_bytes()).hexdigest(),
            }

            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(retry.returncode, 0, retry.stderr)
            self.assertTrue(contents.decode().startswith(original))
            self.assertEqual(versions, [tomllib.loads(original)["versions"][0], expected])
            self.assertEqual(entry.read_bytes(), contents)

    def test_invalid_release_leaves_entry_unchanged(self):
        for case, message in (
            ("tag", "expected faysou.parquet-viewer and a tag matching its version"),
            ("key", "package must be signed with a registered faysou key"),
            ("checksum", "this version is already registered with different package details"),
        ):
            with self.subTest(case=case), tempfile.TemporaryDirectory() as directory:
                root = Path(directory)
                (root / "publishers").mkdir()
                (root / "plugins").mkdir()
                (root / "publishers/faysou.toml").write_text('keys = ["test-key"]\n')
                entry = root / "plugins/faysou.parquet-viewer.toml"
                original = (
                    'repository = "https://github.com/faysou/openidea-parquet-plugin"\n\n'
                    '[[versions]]\nversion = "0.1.2"\npackage = "https://example.com/changed"\n'
                    'sha256 = "different-checksum"\n'
                )
                entry.write_text(original)
                package = root / "plugin.oiplugin"
                with ZipFile(package, "w") as archive:
                    archive.writestr("plugin.toml", 'id = "faysou.parquet-viewer"\nversion = "0.1.2"\n')
                    key = "another-key" if case == "key" else "test-key"
                    archive.writestr("SIGNATURE.json", json.dumps({"publisher": "faysou", "key": key}))
                tag = "v0.1.3" if case == "tag" else "v0.1.2"
                result = subprocess.run(
                    [sys.executable, str(SCRIPT), str(package), str(root), "--tag", tag],
                    capture_output=True,
                    text=True,
                )

                self.assertEqual(result.returncode, 2)
                self.assertIn(message, result.stderr)
                self.assertEqual(entry.read_text(), original)


if __name__ == "__main__":
    unittest.main()
