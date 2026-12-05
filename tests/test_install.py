import importlib.util
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

SCRIPT = Path(__file__).resolve().parents[1] / "scripts" / "install.py"
SPEC = importlib.util.spec_from_file_location("exam_review_install_tests", SCRIPT)
installer = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(installer)


class InstallTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        self.skills = self.root / "agent-skills"

    def test_isolated_install_runs_cli_without_repository_on_pythonpath(self):
        result = installer.install("codex", skills_dir=self.skills)
        installed = Path(result["installed"])
        self.assertTrue((installed / "SKILL.md").is_file())
        self.assertTrue((installed / "backend.lock.json").is_file())
        self.assertIsNone(result["backup"])
        environment = os.environ.copy()
        environment.pop("PYTHONPATH", None)
        environment.update(PYTHONUTF8="1", PYTHONIOENCODING="utf-8")
        executed = subprocess.run([sys.executable, str(installed / "scripts" / "exam_review.py"), "--help"],
                                  cwd=self.root, env=environment, text=True, encoding="utf-8",
                                  capture_output=True, timeout=30, shell=False)
        self.assertEqual(executed.returncode, 0, executed.stderr)
        self.assertIn("prepare", executed.stdout)
        self.assertIn("sync", executed.stdout)
        self.assertIn("当前对话", result["next_action"])

    def test_repeated_install_refuses_to_overwrite(self):
        installed = Path(installer.install("claude", skills_dir=self.skills)["installed"])
        marker = installed / "keep-existing.txt"
        marker.write_text("old content", encoding="utf-8")
        with self.assertRaises(ValueError):
            installer.install("claude", skills_dir=self.skills)
        self.assertEqual(marker.read_text(encoding="utf-8"), "old content")

    def test_update_keeps_old_files_in_backup_outside_skill_discovery(self):
        installed = Path(installer.install("codex", skills_dir=self.skills)["installed"])
        (installed / "keep-old.txt").write_text("old content", encoding="utf-8")
        old_skill = (installed / "SKILL.md").read_bytes()
        result = installer.install("codex", skills_dir=self.skills, update=True, backup_dir=self.root / "backups")
        backup = Path(result["backup"])
        self.assertFalse(backup.is_relative_to(self.skills))
        self.assertEqual((backup / "keep-old.txt").read_text(encoding="utf-8"), "old content")
        self.assertEqual((backup / "SKILL.md").read_bytes(), old_skill)
        self.assertFalse((installed / "keep-old.txt").exists())
        self.assertTrue((installed / "scripts" / "exam_review.py").is_file())

    def test_backup_inside_skills_is_rejected_without_moving_existing_install(self):
        installed = Path(installer.install("codex", skills_dir=self.skills)["installed"])
        marker = installed / "keep-old.txt"
        marker.write_text("old content", encoding="utf-8")
        for backup in (self.skills, self.skills / "backups"):
            with self.subTest(backup=backup), self.assertRaises(ValueError):
                installer.install("codex", skills_dir=self.skills, update=True, backup_dir=backup)
        self.assertEqual(marker.read_text(encoding="utf-8"), "old content")


if __name__ == "__main__":
    unittest.main()
