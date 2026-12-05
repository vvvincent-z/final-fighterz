import importlib.util
import tempfile
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "final-fighterz" / "scripts" / "review_sources.py"
SPEC = importlib.util.spec_from_file_location("review_sources", SCRIPT)
sources_module = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(sources_module)
build_inventory = sources_module.build_inventory


class InventoryTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name) / "课程资料"
        self.root.mkdir()

    def write(self, relative, content="source"):
        path = self.root / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(content, encoding="utf-8")
        return path

    def test_stable_ids_distinct_paths_and_change_hash(self):
        path = self.write("lecture/第一课.txt", "first")
        self.write("assignment/第一课.txt", "another")
        first = build_inventory(self.root)
        self.assertEqual(len(first["sources"]), 2)
        self.assertEqual(len({s["id"] for s in first["sources"]}), 2)
        before = next(s for s in first["sources"] if s["path"] == "lecture/第一课.txt")
        path.write_text("changed", encoding="utf-8")
        after = next(s for s in build_inventory(self.root)["sources"] if s["path"] == before["path"])
        self.assertEqual(before["id"], after["id"])
        self.assertNotEqual(before["sha256"], after["sha256"])
        self.assertTrue(after["hint_only"])
        self.assertEqual(after["kind_hint"], "lecture")
        self.assertEqual(first["counts"]["assignment"], 1)

    def test_excludes_generated_and_hidden_files_at_any_depth(self):
        self.write("nested/lecture.md")
        for relative in ("产出/review.md", "nested/outputs/review.md", ".coach/token.txt",
                         "nested/.exam-review/source.txt", "node_modules/x.txt", ".secret.txt",
                         "nested/.secrets/key.txt", ".git/history.txt"):
            self.write(relative)
        inventory = build_inventory(self.root)
        self.assertEqual([s["path"] for s in inventory["sources"]], ["nested/lecture.md"])

    def test_duplicate_content_keeps_both_sources_and_points_to_first(self):
        self.write("a/lecture.txt", "same content")
        self.write("b/lecture.txt", "same content")
        self.write("c/lecture.txt", "different")
        sources = build_inventory(self.root)["sources"]
        self.assertEqual(len(sources), 3)
        self.assertNotIn("duplicate_of", sources[0])
        self.assertEqual(sources[1]["duplicate_of"], sources[0]["id"])
        self.assertNotIn("duplicate_of", sources[2])

    def test_unsupported_materials_are_reported_alongside_supported_sources(self):
        self.write("lecture.md", "Supported lecture")
        for relative in ("scan.jpg", "old-assignment.DOC", "data.xlsx"):
            self.write(relative, "unsupported content must not be parsed")
        self.write(".hidden.jpg")
        self.write("产出/generated.doc")
        self.write("nested/.exam-review/private.xlsx")
        inventory = build_inventory(self.root)
        self.assertEqual([source["path"] for source in inventory["sources"]], ["lecture.md"])
        self.assertEqual(inventory["skipped_files"], [
            {"path": "data.xlsx", "format": "xlsx", "reason": "unsupported-format"},
            {"path": "old-assignment.DOC", "format": "doc", "reason": "unsupported-format"},
            {"path": "scan.jpg", "format": "jpg", "reason": "unsupported-format"},
        ])
        unsupported = [warning for warning in inventory["warnings"] if warning["code"] == "unsupported-format"]
        self.assertEqual([warning["path"] for warning in unsupported], ["data.xlsx", "old-assignment.DOC", "scan.jpg"])

    def test_pptx_natural_slide_order_and_run_text(self):
        path = self.root / "lecture.pptx"
        with zipfile.ZipFile(path, "w") as archive:
            for index in (10, 2, 1):
                xml = ('<s xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main">'
                       f'<a:p><a:r><a:t>Slide {index}</a:t></a:r><a:r><a:t> text</a:t></a:r></a:p></s>')
                archive.writestr(f"ppt/slides/slide{index}.xml", xml)
        source = build_inventory(self.root)["sources"][0]
        self.assertEqual(source["slides"], 3)
        self.assertEqual([u["text"] for u in source["text_units"]], ["Slide 1 text", "Slide 2 text", "Slide 10 text"])
        self.assertEqual([u["slide"] for u in source["text_units"]], [1, 2, 3])

    def test_docx_preserves_paragraphs_and_table_order(self):
        path = self.root / "assignment.docx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("word/document.xml", '''<w:document xmlns:w="http://schemas.openxmlformats.org/wordprocessingml/2006/main"><w:body><w:p><w:r><w:t>Question </w:t></w:r><w:r><w:t>one</w:t></w:r></w:p><w:tbl><w:tr><w:tc><w:p><w:r><w:t>Table value</w:t></w:r></w:p></w:tc></w:tr></w:tbl><w:p><w:r><w:t>Answer</w:t></w:r></w:p></w:body></w:document>''')
        units = build_inventory(self.root)["sources"][0]["text_units"]
        self.assertEqual([u["text"] for u in units], ["Question one", "Table value", "Answer"])
        self.assertEqual([u["paragraph"] for u in units], [1, 2, 3])

    def test_pptx_reordered_presentation_uses_visible_order(self):
        path = self.root / "lecture.pptx"
        with zipfile.ZipFile(path, "w") as archive:
            archive.writestr("ppt/presentation.xml", '''<p:presentation xmlns:p="http://schemas.openxmlformats.org/presentationml/2006/main" xmlns:r="http://schemas.openxmlformats.org/officeDocument/2006/relationships"><p:sldIdLst><p:sldId r:id="second"/><p:sldId r:id="first"/></p:sldIdLst></p:presentation>''')
            archive.writestr("ppt/_rels/presentation.xml.rels", '''<Relationships><Relationship Id="first" Target="slides/slide1.xml"/><Relationship Id="second" Target="slides/slide2.xml"/></Relationships>''')
            for index in (1, 2):
                archive.writestr(f"ppt/slides/slide{index}.xml", f'<s xmlns:a="http://schemas.openxmlformats.org/drawingml/2006/main"><a:p><a:r><a:t>Slide {index}</a:t></a:r></a:p></s>')
        units = build_inventory(self.root)["sources"][0]["text_units"]
        self.assertEqual([u["text"] for u in units], ["Slide 2", "Slide 1"])
        self.assertEqual([u["slide"] for u in units], [1, 2])

    def test_html_omits_scripts_but_keeps_assignment_text(self):
        self.write("assignment.html", '<h1>Problem</h1><script>secret()</script><style>hidden</style><p>Find &amp; explain.</p>')
        source = build_inventory(self.root)["sources"][0]
        text = " ".join(u["text"] for u in source["text_units"])
        self.assertIn("Find & explain.", text)
        self.assertNotIn("secret", text)
        self.assertNotIn("hidden", text)

    def test_missing_pdf_reader_and_legacy_ppt_are_explicit(self):
        (self.root / "past-paper.pdf").write_bytes(b"not parsed without a reader")
        (self.root / "lecture.ppt").write_bytes(b"legacy format")
        with patch.object(sources_module, "import_module", side_effect=ImportError("unavailable")):
            inventory = build_inventory(self.root)
        self.assertTrue(all(s["extraction"]["status"] == "needs-reader" for s in inventory["sources"]))
        self.assertEqual(inventory["counts"]["past-paper"], 1)
        self.assertIn("pdf-reader-unavailable", [w["code"] for w in inventory["warnings"]])

    def test_corrupt_document_reported_and_other_sources_retained(self):
        (self.root / "bad.pptx").write_bytes(b"corrupt zip")
        self.write("valid.txt", "readable")
        inventory = build_inventory(self.root)
        self.assertEqual(len(inventory["sources"]), 2)
        self.assertEqual(inventory["sources"][0]["extraction"]["status"], "error")
        self.assertEqual(inventory["warnings"][0]["path"], "bad.pptx")

    def test_symlink_files_and_directories_not_followed(self):
        outside = Path(self.temp.name) / "outside"
        outside.mkdir()
        (outside / "secret.txt").write_text("must not read", encoding="utf-8")
        try:
            (self.root / "linked.txt").symlink_to(outside / "secret.txt")
            (self.root / "linked-dir").symlink_to(outside, target_is_directory=True)
        except OSError:
            self.skipTest("symlinks require privileges on this platform")
        self.assertEqual(build_inventory(self.root)["sources"], [])


if __name__ == "__main__":
    unittest.main()
