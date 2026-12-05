import hashlib
import importlib.util
import io
import json
import tempfile
import types
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "final-fighterz" / "scripts" / "review_runtime.py"
SPEC = importlib.util.spec_from_file_location("review_runtime_tests", SCRIPT)
runtime = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(runtime)


def archive_bytes(extra=None):
    buffer = io.BytesIO()
    with zipfile.ZipFile(buffer, "w") as archive:
        archive.writestr("upstream/LICENSE", "Required Notice: synthetic test fixture")
        archive.writestr("upstream/tools/canvas_api.py", "# synthetic fixture")
        archive.writestr("upstream/tools/cc_config.py", "# synthetic fixture")
        if extra:
            for name, content in extra:
                archive.writestr(name, content)
    return buffer.getvalue()


class RuntimeTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)

    def test_verified_archive_extracts_with_original_notice(self):
        data = archive_bytes()
        extracted = runtime.extract_verified_archive(data, self.root / "extract", hashlib.sha256(data).hexdigest())
        self.assertEqual(extracted, self.root / "extract" / "upstream")
        self.assertIn("Required Notice:", (extracted / "LICENSE").read_text())

    def test_hash_mismatch_rejected_before_any_extraction(self):
        target = self.root / "never-created"
        with self.assertRaises(ValueError):
            runtime.extract_verified_archive(archive_bytes(), target, "0" * 64)
        self.assertFalse(target.exists())

    def test_traversal_absolute_and_windows_paths_rejected(self):
        names = ("upstream/../../escape.txt", "/absolute.txt", "C:/absolute.txt", "upstream\\..\\..\\escape.txt")
        for index, name in enumerate(names):
            with self.subTest(name=name):
                data = archive_bytes([(name, "must not write")])
                target = self.root / f"extract-{index}"
                with self.assertRaises(ValueError):
                    runtime.extract_verified_archive(data, target, hashlib.sha256(data).hexdigest())
                self.assertFalse(target.exists())
        self.assertFalse((self.root / "escape.txt").exists())

    def test_archive_symlink_rejected_without_os_link_privileges(self):
        info = zipfile.ZipInfo("upstream/linked")
        info.create_system = 3
        info.external_attr = (0o120777 << 16)
        data = archive_bytes([(info, "../../outside")])
        target = self.root / "extract"
        with self.assertRaises(ValueError):
            runtime.extract_verified_archive(data, target, hashlib.sha256(data).hexdigest())
        self.assertFalse(target.exists())

    def test_multiple_roots_and_missing_license_are_rejected(self):
        data = archive_bytes([("another/file.txt", "another root")])
        with self.assertRaises(ValueError):
            runtime.extract_verified_archive(data, self.root / "multiple", hashlib.sha256(data).hexdigest())
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w") as archive:
            archive.writestr("upstream/tools/canvas_api.py", "# module")
        data = buffer.getvalue()
        with self.assertRaises(ValueError):
            runtime.extract_verified_archive(data, self.root / "missing", hashlib.sha256(data).hexdigest())

    def test_json_result_accepts_leading_logs_and_braces(self):
        expected = {"courses": [{"name": "课程"}], "exit_code": 0}
        stdout = "progress {not-json}\nold-log {}\n" + json.dumps(expected, ensure_ascii=False) + "\n"
        self.assertEqual(runtime.decode_result(stdout), expected)

    def test_invalid_or_trailing_output_cannot_be_success(self):
        for stdout in ("no JSON", '[1, 2]', '{"ok": true}\ntrailing-log'):
            with self.subTest(stdout=stdout), self.assertRaises(ValueError):
                runtime.decode_result(stdout)

    def test_bootstrap_uses_verified_local_archive_without_network(self):
        data = archive_bytes()
        local_archive = self.root / "source.zip"
        local_archive.write_bytes(data)
        lock = {"revision": "a" * 40, "sha256": hashlib.sha256(data).hexdigest(),
                "url": "https://example.invalid/source.zip", "license": "test-license", "notice": "test-notice"}
        with patch.object(runtime, "lock_data", return_value=lock), \
                patch.object(runtime, "cache_root", return_value=self.root / "cache"), \
                patch.object(runtime.urllib.request, "urlopen") as network:
            result = runtime.bootstrap(local_archive)
            network.assert_not_called()
            self.assertFalse(result["registered_upstream_skill"])
            self.assertTrue((Path(result["backend_dir"]) / "LICENSE").is_file())
            self.assertTrue(runtime.bootstrap(local_archive)["already_present"])

    def test_incomplete_existing_cache_not_reported_as_ready(self):
        data = archive_bytes()
        local_archive = self.root / "source.zip"
        local_archive.write_bytes(data)
        lock = {"revision": "b" * 40, "sha256": hashlib.sha256(data).hexdigest(),
                "url": "https://example.invalid/source.zip", "license": "test-license", "notice": "test-notice"}
        cache = self.root / "cache"
        (cache / lock["revision"]).mkdir(parents=True)
        with patch.object(runtime, "lock_data", return_value=lock), patch.object(runtime, "cache_root", return_value=cache):
            try:
                result = runtime.bootstrap(local_archive)
            except ValueError:
                return  # Refusing an incomplete cache is also acceptable.
        self.assertTrue((Path(result["backend_dir"]) / "tools" / "canvas_api.py").is_file())

    def test_worker_nonzero_process_exit_cannot_be_reported_successful(self):
        completed = types.SimpleNamespace(stdout='{"exit_code": 0, "ok": true}', stderr="private", returncode=2)
        with patch.object(runtime.subprocess, "run", return_value=completed) as run:
            result = runtime.run_worker("worker.py", self.root, ["--action", "test"])
        self.assertEqual(result["exit_code"], 2)
        self.assertFalse(run.call_args.kwargs["shell"])


if __name__ == "__main__":
    unittest.main()
