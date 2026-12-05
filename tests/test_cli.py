import contextlib
import importlib.util
import io
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

SCRIPTS = Path(__file__).resolve().parents[1] / "skills" / "final-fighterz" / "scripts"
SPEC = importlib.util.spec_from_file_location("exam_review_cli_tests", SCRIPTS / "exam_review.py")
cli = importlib.util.module_from_spec(SPEC)
sys.path.insert(0, str(SCRIPTS))
try:
    SPEC.loader.exec_module(cli)
finally:
    sys.path.remove(str(SCRIPTS))


class CLITests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.course = Path(self.temp.name) / "测试课程"
        self.course.mkdir()
        (self.course / "lecture.md").write_text("Lecture: Ohm's law\nV = I R\n", encoding="utf-8")
        (self.course / "assignment.md").write_text("Assignment: find I given V and R.\n", encoding="utf-8")

    def prepare(self, *extra):
        args = cli.parser().parse_args([
            "prepare", "--course-dir", str(self.course), "--course", "EEE101",
            "--mode", "rescue", "--date", "2030-01-02", *extra,
        ])
        result = cli.prepare(args)
        manifest = json.loads(Path(result["manifest"]).read_text(encoding="utf-8"))
        return result, manifest

    def document(self, result, manifest, location="l1"):
        path = Path(result["output_path"])
        path.parent.mkdir(parents=True, exist_ok=True)
        source_id = manifest["selected_source_ids"][0]
        path.write_text(f"Review [$placeholder$]\nSupported concept [{source_id}:{location}]\n", encoding="utf-8")
        return path

    def test_selected_sync_records_acquisition_in_the_requested_source_root(self):
        destination = self.course.parent / 'chosen download root' / 'EEE101'
        payload = {'course_dir': str(destination.resolve()), 'complete': True, 'downloaded': [], 'exit_code': 0}
        courses = [{'id': 7, 'code': 'EEE101', 'name': 'Circuits'}]
        with patch.object(cli, 'run_worker', return_value=payload) as run:
            result = cli.sync_selected(Path('fixture-adapter'), 'fixture-profile', '7', courses, destination)
        self.assertEqual(result['course_dir'], str(destination.resolve()))
        self.assertTrue((destination / '.exam-review' / 'acquisition.json').is_file())
        self.assertFalse((self.course / '.exam-review' / 'acquisition.json').exists())
        flags = run.call_args.args[2]
        self.assertEqual(flags[flags.index('--output-dir') + 1], str(destination.resolve()))

    def test_prepare_creates_index_text_and_brief_without_claiming_finished_review(self):
        (self.course / "lecture-copy.md").write_bytes((self.course / "lecture.md").read_bytes())
        result, manifest = self.prepare()
        self.assertFalse(result["document_generated"])
        self.assertEqual(result["duplicates_omitted"], 1)
        self.assertEqual(result["selected_sources"], 2)
        self.assertEqual(len(manifest["sources"]), 3)
        self.assertEqual(manifest["language"], "zh")
        self.assertEqual(manifest["output_format"], "md")
        self.assertFalse(Path(result["output_path"]).exists())
        self.assertIn("中间文件", Path(result["brief"]).read_text(encoding="utf-8"))
        selected = set(manifest["selected_source_ids"])
        text_files = []
        for source in manifest["sources"]:
            self.assertTrue(all("text" not in unit for unit in source["text_units"]))
            if source["id"] in selected:
                text_file = Path(source["text_file"])
                self.assertTrue(text_file.is_file())
                self.assertIn(source["id"], text_file.read_text(encoding="utf-8"))
                text_files.append(text_file)
        self.assertEqual(len(text_files), 2)

    def test_existing_output_suggests_new_filename_and_preserves_original(self):
        first, manifest = self.prepare()
        original = self.document(first, manifest)
        before = original.read_bytes()
        second, _ = self.prepare()
        self.assertNotEqual(second["output_path"], str(original))
        self.assertTrue(Path(second["output_path"]).stem.endswith("-02"))
        self.assertEqual(original.read_bytes(), before)
        self.assertFalse(Path(second["output_path"]).exists())

    def test_check_detects_source_content_changed_after_preparation(self):
        result, manifest = self.prepare()
        document = self.document(result, manifest)
        source = next(source for source in manifest["sources"] if source["id"] in manifest["selected_source_ids"])
        (self.course / source["path"]).write_text("changed source", encoding="utf-8")
        checked = cli.check_document(result["manifest"], document)
        self.assertFalse(checked["passed"])
        self.assertNotEqual(checked["exit_code"], 0)
        self.assertTrue(any("发生变化" in error for error in checked["errors"]))

    def test_check_rejects_nonexistent_source_position(self):
        result, manifest = self.prepare()
        checked = cli.check_document(result["manifest"], self.document(result, manifest, "l999"))
        self.assertFalse(checked["passed"])
        self.assertTrue(any("位置" in error for error in checked["errors"]))

    def test_custom_without_request_returns_actionable_cli_error(self):
        stdout = io.StringIO()
        with contextlib.redirect_stdout(stdout):
            code = cli.main(["prepare", "--course-dir", str(self.course), "--mode", "custom"])
        self.assertEqual(code, 2)
        self.assertIn("--request", json.loads(stdout.getvalue())["error"])
        self.assertFalse((self.course / ".exam-review").exists())

    def test_exclusions_require_existing_paths_and_match_selected_sources(self):
        result, manifest = self.prepare("--exclude-source", "assignment.md")
        selected = {source["path"] for source in manifest["sources"] if source["id"] in manifest["selected_source_ids"]}
        self.assertEqual(selected, {"lecture.md"})
        self.assertEqual(manifest["excluded_sources"], ["assignment.md"])
        with self.assertRaises(ValueError):
            self.prepare("--exclude-source", "does-not-exist.md")

    def test_excluding_first_duplicate_promotes_remaining_copy_to_selected_source(self):
        (self.course / "a-copy.md").write_bytes((self.course / "lecture.md").read_bytes())
        result, manifest = self.prepare("--exclude-source", "a-copy.md")
        selected = {source["path"]: source for source in manifest["sources"]
                    if source["id"] in manifest["selected_source_ids"]}
        self.assertEqual(set(selected), {"lecture.md", "assignment.md"})
        self.assertNotIn("duplicate_of", selected["lecture.md"])
        self.assertTrue(Path(selected["lecture.md"]["text_file"]).is_file())
        self.assertEqual(result["selected_sources"], 2)

    def test_download_acquisition_gaps_are_carried_to_manifest(self):
        state = self.course / ".exam-review"
        state.mkdir()
        acquisition = {"complete": False, "errors": [{"file": "missing.pdf", "reason": "locked"}],
                       "warnings": ["Only part of the course was accessible."]}
        (state / "acquisition.json").write_text(json.dumps(acquisition), encoding="utf-8")
        result, manifest = self.prepare()
        self.assertEqual(manifest["acquisition"], acquisition)
        self.assertFalse(result["document_generated"])
        self.assertIn("缺口", Path(result["brief"]).read_text(encoding="utf-8"))

    def test_check_passes_existing_citation_and_balanced_math(self):
        result, manifest = self.prepare()
        checked = cli.check_document(result["manifest"], self.document(result, manifest))
        self.assertTrue(checked["passed"], checked["errors"])
        self.assertEqual(checked["citation_count"], 1)
        self.assertIn("须另行核验", checked["limitations"])


if __name__ == "__main__":
    unittest.main()
