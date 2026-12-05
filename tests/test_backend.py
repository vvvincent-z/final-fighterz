"""Offline behavior tests; no real profile, credentials, or school requests."""
import importlib.util
import json
import os
from pathlib import Path
import tempfile
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch


SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "final-fighterz" / "scripts" / "review_backend.py"
spec = importlib.util.spec_from_file_location("review_backend", SCRIPT)
backend = importlib.util.module_from_spec(spec)
spec.loader.exec_module(backend)
connector_spec = importlib.util.spec_from_file_location("review_connect", SCRIPT.with_name("review_connect.py"))
connector = importlib.util.module_from_spec(connector_spec)
connector_spec.loader.exec_module(connector)


def temporary_directory():
    # The Windows desktop sandbox may deny its redirected system temp path.
    return tempfile.TemporaryDirectory(dir=Path(__file__).resolve().parents[1])


class FakeAPI:
    def __init__(self, routes):
        self.routes, self.requests, self.downloads = routes, [], []

    def get(self, path):
        self.requests.append(path)
        result = self.routes[path]
        if isinstance(result, Exception):
            raise result
        return result

    def download(self, file_id, dest_dir, max_bytes=None):
        self.downloads.append(str(file_id))
        dest = Path(dest_dir) / "same-name.pdf"
        dest.write_bytes(("file " + str(file_id)).encode())
        return {"saved": str(dest), "name": dest.name, "bytes": dest.stat().st_size}


class FakeContext:
    def __init__(self, root, api):
        self.root, self.api = Path(root), api
        self.cfg = {"lms": "canvas", "canvas_host": "https://school.example", "courses": [
            {"id": 7, "code": "MATH101", "name": "Mathematics"},
            {"id": 9, "code": "MATH201", "name": "Mathematics advanced"}]}

    def materials_dir(self, code):
        return str(self.root / code / "materials")

    def course_dir(self, code):
        return str(self.root / code)


def routes():
    return {"/api/v1/courses/7/files?per_page=100": [{"id": 1}, {"id": 2}],
            "/api/v1/courses/7/modules?per_page=100": [],
            "/api/v1/courses/7/pages?per_page=100": [],
            "/api/v1/courses/7/assignments?per_page=100": []}


class BackendTests(unittest.TestCase):
    def test_selected_course_only_and_duplicate_filenames(self):
        with temporary_directory() as tmp:
            api = FakeAPI(routes())
            result = backend.sync_course(FakeContext(tmp, api), "MATH101")
            self.assertTrue(result["complete"])
            self.assertTrue(all("/courses/7/" in path for path in api.requests))
            paths = [Path(r["saved"]) for r in result["downloaded"]]
            self.assertEqual(len(set(paths)), 2)
            self.assertEqual({p.read_bytes() for p in paths}, {b"file 1", b"file 2"})

    def test_ambiguity_does_not_access_api(self):
        api = FakeAPI({})
        with temporary_directory() as tmp:
            with self.assertRaises(backend.CourseSelectionError) as caught:
                backend.sync_course(FakeContext(tmp, api), "MATH")
            self.assertEqual(len(caught.exception.candidates), 2)
            self.assertEqual(api.requests, [])

    def test_failed_index_cannot_claim_complete(self):
        data = routes()
        data["/api/v1/courses/7/files?per_page=100"] = RuntimeError("paging cap")
        with temporary_directory() as tmp:
            result = backend.sync_course(FakeContext(tmp, FakeAPI(data)), "MATH101")
            self.assertFalse(result["complete"])
            self.assertFalse(result["coverage"]["indexes"]["course files"]["complete"])

    def test_module_count_mismatch_cannot_claim_complete(self):
        data = routes()
        data["/api/v1/courses/7/modules?per_page=100"] = [{"id": 8, "items_count": 2}]
        data["/api/v1/courses/7/modules/8/items?per_page=100"] = [{"id": 88, "type": "File", "content_id": 1}]
        with temporary_directory() as tmp:
            result = backend.sync_course(FakeContext(tmp, FakeAPI(data)), "MATH101")
            self.assertFalse(result["complete"])
            self.assertTrue(any("count differs" in e for e in result["errors"]))

    def test_assignment_html_and_attachment_are_included(self):
        data = routes()
        data["/api/v1/courses/7/assignments?per_page=100"] = [{"id": 19, "name": "Practice",
            "description": '<p>Find x.</p><a href="/courses/7/files/3/download">question</a><script>alert(1)</script>',
            "html_url": "https://school.example/courses/7/assignments/19"}]
        with temporary_directory() as tmp:
            api = FakeAPI(data)
            result = backend.sync_course(FakeContext(tmp, api), "MATH101")
            self.assertTrue(result["complete"])
            html = next(r for r in result["downloaded"] if r["kind"] == "assignments")
            text = Path(html["saved"]).read_text(encoding="utf-8")
            self.assertIn("Find x.", text)
            self.assertNotIn("<script>", text)
            self.assertIn("3", api.downloads)

    def test_skipped_download_reports_incomplete(self):
        with temporary_directory() as tmp:
            api = FakeAPI(routes())
            api.download = lambda *args, **kwargs: {"locked": True, "name": "Locked"}
            result = backend.sync_course(FakeContext(tmp, api), "MATH101")
            self.assertFalse(result["complete"])
            self.assertTrue(result["warnings"])

    def test_existing_snapshot_is_not_overwritten(self):
        with temporary_directory() as tmp:
            ctx = FakeContext(tmp, FakeAPI(routes()))
            first = backend.sync_course(ctx, "MATH101")
            second = backend.sync_course(ctx, "MATH101")
            self.assertNotEqual(first["download_dir"], second["download_dir"])
            self.assertEqual(first["course_dir"], second["course_dir"])
            self.assertTrue(all(Path(r["saved"]).is_file() for r in first["downloaded"]))

    def test_requested_destination_is_the_review_source_root_and_keeps_snapshots(self):
        with temporary_directory() as tmp:
            root = Path(tmp)
            ctx = FakeContext(root / 'old-profile-root', FakeAPI(routes()))
            destination = root / 'chosen root' / 'MATH101'
            first = backend.sync_course(ctx, 'MATH101', output_dir=destination)
            original = {r['saved']: Path(r['saved']).read_bytes() for r in first['downloaded']}
            second = backend.sync_course(ctx, 'MATH101', output_dir=destination)
            self.assertEqual(first['course_dir'], str(destination.resolve()))
            self.assertTrue(Path(first['download_dir']).is_relative_to(destination.resolve()))
            self.assertNotEqual(first['download_dir'], second['download_dir'])
            self.assertEqual(original, {p: Path(p).read_bytes() for p in original})
            self.assertFalse((root / 'old-profile-root').exists())

    def test_external_link_marks_coverage_incomplete(self):
        data = routes()
        data["/api/v1/courses/7/assignments?per_page=100"] = [{"id": 19, "name": "Practice",
            "description": '<a href="https://external.example/paper.pdf">paper</a>'}]
        with temporary_directory() as tmp:
            result = backend.sync_course(FakeContext(tmp, FakeAPI(data)), "MATH101")
            self.assertFalse(result["complete"])
            self.assertTrue(any("External resource" in w for w in result["warnings"]))

    def test_moodle_fetches_only_selected_structure_and_exports_assignment(self):
        calls = []
        def state(api, course_id):
            calls.append(course_id)
            return {"cm": [{"id": 4, "module": "assign", "name": "Practice"}]}
        def modules(api, run, errors, code, course_state, host, files):
            self.assertEqual(code, "MATH101")
            return [{"items": [{"id": 4, "type": "Assignment", "title": "Practice",
                                  "html_url": host + "/mod/assign/view.php?id=4"}]}]
        fake_mdl = SimpleNamespace(_state=state, _modules=modules)
        with temporary_directory() as tmp, patch.dict(sys.modules, {"mdl_collect": fake_mdl}):
            api = FakeAPI({})
            api.page = lambda url: '<p>Assignment text</p><a href="/pluginfile.php/99/intro/paper.pdf">paper</a>'
            ctx = FakeContext(tmp, api)
            ctx.cfg["lms"] = "moodle"
            result = backend.sync_course(ctx, "MATH101")
            self.assertEqual(calls, [7])
            self.assertFalse(result["complete"])
            self.assertTrue(any(x["kind"] == "assignments" for x in result["downloaded"]))
            self.assertEqual(api.downloads, ["https://school.example/pluginfile.php/99/intro/paper.pdf"])
            self.assertEqual(api.requests, [])

    def test_review_profile_token_cannot_fall_back_to_global_token(self):
        global_reads = []
        fake_token = SimpleNamespace(token=lambda: global_reads.append(True))
        with temporary_directory() as tmp, patch.dict(sys.modules, {"cc_token": fake_token, "review_connect": connector}):
            ctx = SimpleNamespace(home=tmp, cfg={"exam_review_profile": True, "canvas_host": "https://school.example"})
            backend.isolate_profile_token(ctx)
            with self.assertRaises(ValueError):
                fake_token.token()
            (Path(tmp) / "canvas-token").write_text("synthetic-school-token", encoding="utf-8")
            (Path(tmp) / "token-host.json").write_text(json.dumps({"host": "https://other.example"}), encoding="utf-8")
            with self.assertRaises(ValueError):
                fake_token.token()
            (Path(tmp) / "token-host.json").write_text(json.dumps({"host": "https://school.example"}), encoding="utf-8")
            self.assertEqual(fake_token.token(), "synthetic-school-token")
            self.assertEqual(global_reads, [])

    def test_review_root_ignores_upstream_environment_overrides(self):
        # External legacy environment identifiers must retain their exact names.
        fake_brand = SimpleNamespace(env_name=lambda key: "JIUJIASTUDY_" + key,
                                     LEGACY_ENV_PREFIXES=("JIUJIA", "STCANVAS", "COURSECOACH"))
        overrides = {name + "_ROOT": "unrelated-folder" for name in ("JIUJIASTUDY", "JIUJIA", "STCANVAS", "COURSECOACH")}
        with patch.dict(os.environ, overrides), patch.dict(sys.modules, {"brand": fake_brand}):
            backend.isolate_profile_root(SimpleNamespace(cfg={"exam_review_profile": True}))
            self.assertTrue(all(name not in os.environ for name in overrides))
        with patch.dict(os.environ, overrides), patch.dict(sys.modules, {"brand": fake_brand}):
            backend.isolate_profile_root(SimpleNamespace(cfg={}))
            self.assertTrue(all(name in os.environ for name in overrides))

    def test_fresh_courses_are_used_without_writing_profile(self):
        with temporary_directory() as tmp:
            profile = Path(tmp) / "config.json"
            original = '{"courses": [{"id": 7, "code": "MATH101"}]}\n'
            profile.write_text(original, encoding="utf-8")
            data = {path.replace("/courses/7/", "/courses/11/"): value for path, value in routes().items()}
            ctx = FakeContext(tmp, FakeAPI(data))
            ctx.save_config = lambda: self.fail("Discovery must not save the original profile")
            backend.override_courses(ctx, json.dumps([{"id": 11, "code": "NEW101", "name": "New course"}]))
            result = backend.sync_course(ctx, "NEW101")
            self.assertTrue(result["complete"])
            self.assertEqual(result["course"]["id"], 11)
            self.assertEqual(profile.read_text(encoding="utf-8"), original)
            self.assertTrue(all("/courses/11/" in path for path in ctx.api.requests))

    def test_fresh_course_override_requires_a_valid_list(self):
        ctx = SimpleNamespace(cfg={"courses": []})
        for raw in ('{}', '[{"id": 11}]', '[{"id": 11, "code": ""}]'):
            with self.assertRaises(ValueError):
                backend.override_courses(ctx, raw)
        self.assertEqual(ctx.cfg["courses"], [])

    def test_dedicated_config_survives_upstream_missing_state_adaptation(self):
        class AdaptingContext:
            def __init__(self, home, quiet=True):
                self.home = str(home)
                # Simulate upstream treating a missing state as v1 and dropping
                # dedicated profile fields, despite schema_version=3 config.
                self.raw_cfg = {"root": "wrong-root", "lms": "canvas"}
                self.cfg = dict(self.raw_cfg)
        with temporary_directory() as tmp:
            raw = {"schema_version": 3, "exam_review_profile": True, "lms": "moodle",
                   "canvas_host": "https://school.example/moodle", "root": str(Path(tmp) / "materials"),
                   "materials": {"auto_download": False}, "courses": []}
            profile = Path(tmp) / "config.json"
            original = json.dumps(raw)
            profile.write_text(original, encoding="utf-8")
            self.assertFalse((Path(tmp) / "state.json").exists())
            with patch.dict(sys.modules, {"cc_config": SimpleNamespace(Ctx=AdaptingContext)}):
                ctx = connector.make_context(Path(tmp))
            self.assertTrue(ctx.cfg["exam_review_profile"])
            self.assertEqual(ctx.cfg["root"], raw["root"])
            self.assertEqual(ctx.cfg["lms"], "moodle")
            self.assertEqual(ctx.raw_cfg, raw)
            self.assertEqual(profile.read_text(encoding="utf-8"), original)
            self.assertFalse((Path(tmp) / "state.json").exists())


if __name__ == "__main__":
    unittest.main()
