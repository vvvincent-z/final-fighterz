import argparse
import importlib.util
import json
import sys
import tempfile
import types
import unittest
import urllib.error
from pathlib import Path
from unittest.mock import Mock, patch

SCRIPT = Path(__file__).resolve().parents[1] / "skills" / "final-fighterz" / "scripts" / "review_connect.py"
SPEC = importlib.util.spec_from_file_location("review_connect_tests", SCRIPT)
connect = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(connect)


class ConnectionTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        # Windows runners may expose TEMP through an 8.3 alias; production
        # canonicalizes --home before passing it to the upstream session API.
        self.root = Path(self.temp.name).resolve()
        self.home = self.root / "profile"

    def args(self, **kwargs):
        values = {"site": "https://canvas.example.invalid/courses/1", "platform": None,
                  "root": str(self.root / "materials"), "home": str(self.home), "action": "setup"}
        values.update(kwargs)
        return argparse.Namespace(**values)

    def config(self, **kwargs):
        values = {"canvas_host": "https://canvas.example.invalid", "lms": "canvas",
                  "exam_review_profile": True, "courses": []}
        values.update(kwargs)
        connect.save_json(self.home / "config.json", values)
        return values

    def host_module(self, detection):
        module = types.ModuleType("cc_host")
        module.detect_lms = Mock(return_value=detection)
        return module

    def test_http_and_embedded_credentials_rejected_before_detection(self):
        host = self.host_module(("canvas", "https://canvas.example.invalid"))
        for url in ("http://canvas.example.invalid", "https://alice:password@canvas.example.invalid",
                    "https://alice@canvas.example.invalid", "file:///etc/hosts"):
            with self.subTest(url=url), patch.dict(sys.modules, {"cc_host": host}), self.assertRaises(ValueError):
                connect.setup(self.home, self.args(site=url))
        host.detect_lms.assert_not_called()
        self.assertFalse(self.home.exists())

    def test_unrecognized_platform_does_not_create_profile(self):
        host = self.host_module((None, None))
        with patch.dict(sys.modules, {"cc_host": host}):
            result = connect.setup(self.home, self.args(site="https://portal.example.invalid"))
        self.assertEqual(result["exit_code"], 2)
        self.assertEqual(result["supported"], ["canvas", "moodle"])
        self.assertFalse(self.home.exists())

    def test_explicit_platform_conflict_is_rejected(self):
        with patch.dict(sys.modules, {"cc_host": self.host_module(("canvas", "https://canvas.example.invalid"))}):
            with self.assertRaises(ValueError):
                connect.setup(self.home, self.args(platform="moodle"))
        self.assertFalse(self.home.exists())

    def test_existing_profile_for_other_host_not_overwritten(self):
        self.config(canvas_host="https://old-school.example.invalid")
        before = (self.home / "config.json").read_bytes()
        with patch.dict(sys.modules, {"cc_host": self.host_module(("canvas", "https://canvas.example.invalid"))}):
            with self.assertRaises(ValueError):
                connect.setup(self.home, self.args())
        self.assertEqual((self.home / "config.json").read_bytes(), before)

    def test_moodle_subdirectory_is_preserved(self):
        site = "https://school.example.invalid/learning"
        with patch.dict(sys.modules, {"cc_host": self.host_module(("moodle", site))}):
            result = connect.setup(self.home, self.args(site=site))
        config = json.loads((self.home / "config.json").read_text(encoding="utf-8"))
        self.assertEqual(config["canvas_host"], site)
        self.assertEqual(result["platform"], "moodle")
        self.assertTrue(config["exam_review_profile"])

    def test_own_profile_token_never_falls_back_to_coursebridge_global(self):
        config = self.config()
        (self.home / "canvas-token").write_text("own-profile-token\n", encoding="utf-8")
        connect.save_json(self.home / "token-host.json", {"host": config["canvas_host"]})
        token_module = types.ModuleType("cc_token")
        global_token = Mock(return_value="global-secret-must-not-be-read")
        token_module.token = global_token
        with patch.dict(sys.modules, {"cc_token": token_module}):
            connect.isolate_token(self.home, config)
            self.assertEqual(token_module.token(), "own-profile-token")
        global_token.assert_not_called()

    def test_missing_own_token_raises_without_reading_global_token(self):
        config = self.config()
        token_module = types.ModuleType("cc_token")
        global_token = Mock(return_value="global-secret-must-not-be-read")
        token_module.token = global_token
        with patch.dict(sys.modules, {"cc_token": token_module}):
            connect.isolate_token(self.home, config)
            with self.assertRaises(ValueError):
                token_module.token()
        global_token.assert_not_called()

    def test_token_host_binding_prevents_using_token_for_another_school(self):
        config = self.config()
        (self.home / "canvas-token").write_text("old-school-token\n", encoding="utf-8")
        connect.save_json(self.home / "token-host.json", {"host": "https://old-school.example.invalid"})
        token_module = types.ModuleType("cc_token")
        token_module.token = Mock(return_value="global-secret")
        with patch.dict(sys.modules, {"cc_token": token_module}):
            connect.isolate_token(self.home, config)
            with self.assertRaises(ValueError):
                token_module.token()

    def test_missing_token_host_binding_is_rejected(self):
        config = self.config()
        (self.home / "canvas-token").write_text("unbound-token\n", encoding="utf-8")
        token_module = types.ModuleType("cc_token")
        token_module.token = Mock(return_value="global-secret")
        with patch.dict(sys.modules, {"cc_token": token_module}):
            connect.isolate_token(self.home, config)
            with self.assertRaises(ValueError):
                token_module.token()

    def test_token_set_uses_stdin_and_only_confirmed_host(self):
        config = self.config()
        token_module = types.ModuleType("cc_token")
        token_module.read_stdin = Mock(return_value="new-private-token")
        token_module.pick_token = Mock(side_effect=lambda text: text)
        canvas_module = types.ModuleType("canvas_api")
        canvas_module.Canvas = Mock()
        with patch.dict(sys.modules, {"cc_token": token_module, "canvas_api": canvas_module}):
            result = connect.execute(self.args(action="token-set"))
        canvas_module.Canvas.assert_called_once_with(config["canvas_host"], "new-private-token")
        canvas_module.Canvas.return_value.get.assert_called_once_with("/api/v1/users/self/profile")
        self.assertEqual((self.home / "canvas-token").read_text(encoding="utf-8").strip(), "new-private-token")
        self.assertNotIn("new-private-token", json.dumps(result))
        self.assertEqual(json.loads((self.home / "token-host.json").read_text())["host"], config["canvas_host"])

    def test_token_set_refuses_to_modify_reused_coursebridge_profile(self):
        self.config(exam_review_profile=False)
        token_module = types.ModuleType("cc_token")
        token_module.read_stdin = Mock()
        with patch.dict(sys.modules, {"cc_token": token_module}):
            with self.assertRaises(ValueError):
                connect.execute(self.args(action="token-set"))
        token_module.read_stdin.assert_not_called()
        self.assertFalse((self.home / "canvas-token").exists())

    def test_login_check_uses_saved_session_and_never_opens_a_window(self):
        config = self.config(lms="moodle", canvas_host="https://school.example.invalid/learning")
        session = types.ModuleType("cc_session")
        session.check = Mock(return_value={"state": "ok", "name": "Student"})
        session.start_login = Mock()
        with patch.dict(sys.modules, {"cc_session": session}):
            result = connect.execute(self.args(action="login-check"))
        session.check.assert_called_once_with(str(self.home), config["canvas_host"])
        session.start_login.assert_not_called()
        self.assertEqual(result["host"], config["canvas_host"])
        self.assertEqual(result["home"], str(self.home))
        self.assertEqual(result["platform"], "moodle")
        self.assertTrue(result["authenticated"])
        self.assertFalse(result["awaiting_user"])
        self.assertEqual(result["next_action"], "backend courses")
        self.assertEqual(result["exit_code"], 0)

    def test_repeated_login_check_does_not_restart_login(self):
        self.config()
        session = types.ModuleType("cc_session")
        session.check = Mock(side_effect=[{"state": "waiting"}, {"state": "ok"}])
        session.start_login = Mock()
        with patch.dict(sys.modules, {"cc_session": session}):
            first = connect.execute(self.args(action="login-check"))
            second = connect.execute(self.args(action="login-check"))
        self.assertEqual(session.check.call_count, 2)
        session.start_login.assert_not_called()
        self.assertFalse(first["authenticated"])
        self.assertTrue(first["awaiting_user"])
        self.assertEqual(first["exit_code"], 1)
        self.assertTrue(second["authenticated"])

    def test_login_waiting_maps_upstream_message_to_supported_commands(self):
        config = self.config(lms="moodle", canvas_host="https://school.example.invalid/learning")
        session = types.ModuleType("cc_session")
        session.start_login = Mock(return_value={"state": "waiting", "message": "Run login --check; secret-token", "token": "secret-token"})
        session.check = Mock()
        with patch.dict(sys.modules, {"cc_session": session}), \
                patch.object(connect.importlib.util, "find_spec", return_value=object()):
            result = connect.execute(self.args(action="login"))
        session.start_login.assert_called_once_with(str(self.home), config["canvas_host"], wait=0, lms="moodle")
        session.check.assert_not_called()
        self.assertFalse(result["authenticated"])
        self.assertTrue(result["awaiting_user"])
        self.assertIn("backend login-check", result["message"])
        self.assertIn("backend login-check", result["next_action"])
        self.assertNotIn("login --check", json.dumps(result))
        self.assertNotIn("secret-token", json.dumps(result))

    def test_login_done_is_authenticated_and_routes_to_course_discovery(self):
        self.config()
        session = types.ModuleType("cc_session")
        session.start_login = Mock(return_value={"state": "done", "message": "next: doctor", "name": "Student"})
        with patch.dict(sys.modules, {"cc_session": session}), \
                patch.object(connect.importlib.util, "find_spec", return_value=object()):
            result = connect.execute(self.args(action="login"))
        self.assertTrue(result["authenticated"])
        self.assertEqual(result["exit_code"], 0)
        self.assertEqual(result["next_action"], "backend courses")
        self.assertNotIn("doctor", json.dumps(result))

    def test_failed_or_pending_login_states_have_actionable_unconfirmed_results(self):
        config = self.config()
        actions = {"starting": "backend login-check", "none": "backend login", "expired": "backend login",
                   "no_window": "backend login", "failed": "backend login", "closed": "backend login", "timeout": "backend login"}
        for state, action in actions.items():
            with self.subTest(state=state):
                result = connect.login_reply({"state": state, "message": "upstream secret-token", "token": "secret-token"}, self.home, config)
                self.assertFalse(result["authenticated"])
                self.assertEqual(result["awaiting_user"], state == "starting")
                self.assertEqual(result["exit_code"], 1 if state == "starting" else 2)
                self.assertIn(action, result["next_action"])
                self.assertNotIn("secret-token", json.dumps(result))

    def test_login_missing_playwright_keeps_dependency_commands_without_opening_window(self):
        self.config()
        session = types.ModuleType("cc_session")
        session.start_login = Mock()
        with patch.dict(sys.modules, {"cc_session": session}), \
                patch.object(connect.importlib.util, "find_spec", return_value=None):
            result = connect.execute(self.args(action="login"))
        session.start_login.assert_not_called()
        self.assertEqual(result["state"], "dependency-missing")
        self.assertEqual(result["exit_code"], 2)
        self.assertFalse(result["authenticated"])
        self.assertEqual(result["dependency_commands"][0][1:4], ["-m", "pip", "install"])
        self.assertEqual(result["dependency_commands"][1][1:], ["-m", "playwright", "install", "chromium"])

    def test_login_check_missing_browser_dependency_returns_install_instructions(self):
        config = self.config()
        session = types.ModuleType("cc_session")
        session.check = Mock(side_effect=ImportError("playwright is missing"))
        session.start_login = Mock()
        with patch.dict(sys.modules, {"cc_session": session}), \
                patch.object(connect.importlib.util, "find_spec", return_value=None):
            result = connect.execute(self.args(action="login-check"))
        session.check.assert_called_once_with(str(self.home), config["canvas_host"])
        session.start_login.assert_not_called()
        self.assertEqual(result["state"], "dependency-missing")
        self.assertIn("dependency_commands", result)

    def test_moodle_enrollment_compatibility_does_not_require_whoami_user_id(self):
        config = self.config(lms="moodle", canvas_host="https://moodle.example.invalid/learning")
        api = types.SimpleNamespace(close=Mock())  # Older session API supplies no whoami/user id.
        ctx_module = types.ModuleType("cc_config")
        ctx_module.Ctx = Mock(return_value=types.SimpleNamespace(api=api, home=str(self.home), cfg={}, raw_cfg={}))
        courses_module = types.ModuleType("cc_courses")
        courses_module.course_code_of = Mock()
        moodle_module = types.ModuleType("mdl_collect")
        moodle_module._enrolled_all = Mock(return_value=([
            {"id": 42, "shortname": "EEE101", "fullname": "Circuit Analysis"},
        ], True))
        token_module = types.ModuleType("cc_token")
        with patch.dict(sys.modules, {"cc_config": ctx_module, "cc_courses": courses_module,
                                      "mdl_collect": moodle_module, "cc_token": token_module}), \
                patch.object(connect, "make_context", return_value=types.SimpleNamespace(api=api)):
            result = connect.list_courses(self.home, config)
        moodle_module._enrolled_all.assert_called_once_with(api)
        self.assertEqual(result["courses"], [{"id": 42, "code": "EEE101", "name": "Circuit Analysis"}])
        self.assertTrue(result["profile_updated"])
        self.assertTrue(result["warnings"])
        api.close.assert_called_once_with()

    def test_reused_profile_preserves_course_names_by_id_and_does_not_save_new_courses(self):
        config = self.config(exam_review_profile=False, courses=[
            {"id": "42", "code": "MY-EEE101", "name": "My existing course folder"},
        ])
        before = (self.home / "config.json").read_bytes()
        memory_before = json.dumps(config, sort_keys=True)
        api = types.SimpleNamespace(get=Mock(return_value=[
            {"id": 42, "course_code": "EEE101-NEW", "name": "Changed remote title"},
            {"id": 43, "course_code": "MTH202", "name": "New course"},
        ]), close=Mock())
        ctx_module = types.ModuleType("cc_config")
        ctx_module.Ctx = Mock(return_value=types.SimpleNamespace(api=api, home=str(self.home), cfg={}, raw_cfg={}))
        courses_module = types.ModuleType("cc_courses")
        courses_module.course_code_of = Mock(side_effect=lambda course: course["course_code"])
        with patch.dict(sys.modules, {"cc_config": ctx_module, "cc_courses": courses_module}):
            result = connect.list_courses(self.home, config)
        self.assertEqual(result["courses"], [
            {"id": 42, "code": "MY-EEE101", "name": "My existing course folder"},
            {"id": 43, "code": "MTH202", "name": "New course"},
        ])
        self.assertFalse(result["profile_updated"])
        self.assertEqual((self.home / "config.json").read_bytes(), before)
        self.assertEqual(json.dumps(config, sort_keys=True), memory_before)
        api.close.assert_called_once_with()

    def test_context_restores_own_config_when_upstream_adapts_missing_study_state(self):
        correct_root = str(self.root / "requested-materials")
        config = self.config(root=correct_root, schema_version=3)
        before = (self.home / "config.json").read_bytes()
        broken = types.SimpleNamespace(home=str(self.home), is_v1=True,
                                       cfg={"root": "incorrect-upstream-default"}, raw_cfg={})
        ctx_module = types.ModuleType("cc_config")
        ctx_module.Ctx = Mock(return_value=broken)
        self.assertFalse((self.home / "state.json").exists())
        with patch.dict(sys.modules, {"cc_config": ctx_module}):
            context = connect.make_context(self.home)
        self.assertIsNot(context, broken)
        ctx_module.Ctx.assert_not_called()
        self.assertEqual(context.cfg["root"], correct_root)
        self.assertTrue(context.cfg["exam_review_profile"])
        self.assertEqual(context.raw_cfg, config)
        self.assertFalse(context.is_v1)
        self.assertFalse((self.home / "state.json").exists())
        self.assertEqual((self.home / "config.json").read_bytes(), before)

    def test_context_does_not_restore_or_modify_a_reused_coursebridge_profile(self):
        self.config(exam_review_profile=False, root="existing-course-root")
        before = (self.home / "config.json").read_bytes()
        old_cfg = {"root": "upstream-adapted-root"}
        old_raw = {"root": "upstream-original-root"}
        existing = types.SimpleNamespace(home=str(self.home), is_v1=True, cfg=old_cfg, raw_cfg=old_raw)
        ctx_module = types.ModuleType("cc_config")
        ctx_module.Ctx = Mock(return_value=existing)
        with patch.dict(sys.modules, {"cc_config": ctx_module}):
            context = connect.make_context(self.home)
        self.assertIs(context.cfg, old_cfg)
        self.assertIs(context.raw_cfg, old_raw)
        self.assertTrue(context.is_v1)
        self.assertEqual((self.home / "config.json").read_bytes(), before)
        self.assertFalse((self.home / "state.json").exists())

    def test_missing_authentication_has_structured_browser_recovery(self):
        reply = connect.failure_reply(connect.LoginRequired('synthetic missing credentials'))
        self.assertEqual(reply['state'], 'needs_login')
        self.assertEqual(reply['recover_with'], 'login')
        expired = type('CanvasAuthError', (Exception,), {})('fixture secret must not be shown')
        self.assertEqual(connect.failure_reply(expired)['recover_with'], 'login')
        self.assertNotIn('fixture secret', json.dumps(connect.failure_reply(expired)))

    def test_http_and_network_failures_do_not_all_restart_login(self):
        for status in (403, 404, 429, 500, 503):
            error = urllib.error.HTTPError('https://school.example.invalid', status, 'fixture', {}, None)
            reply = connect.failure_reply(error)
            self.assertNotIn('recover_with', reply)
            self.assertEqual(reply['http_status'], status)
            error.close()
        for error in (urllib.error.URLError('fixture network failure'), TimeoutError()):
            self.assertEqual(connect.failure_reply(error)['state'], 'connection_error')

    def test_token_401_recovers_with_browser_but_unclassified_session_401_is_preserved(self):
        error = urllib.error.HTTPError('https://school.example.invalid', 401, 'fixture', {}, None)
        self.assertEqual(connect.failure_reply(error)['recover_with'], 'login')
        error.final_fighterz_session_based = True
        self.assertNotIn('recover_with', connect.failure_reply(error))
        error.close()

    def test_default_materials_root_uses_the_upstream_real_desktop(self):
        paths = types.ModuleType('cc_paths')
        paths.desktop_dir = Mock(return_value=str(self.root / 'OneDrive Desktop'))
        with patch.dict(sys.modules, {'cc_host': self.host_module(('canvas', 'https://canvas.example.invalid')),
                                      'cc_paths': paths}):
            connect.setup(self.home, self.args(root=None))
        saved = json.loads((self.home / 'config.json').read_text(encoding='utf-8'))
        self.assertEqual(Path(saved['root']), self.root / 'OneDrive Desktop' / 'FinalFighterz')
        paths.desktop_dir.assert_called_once_with()


if __name__ == "__main__":
    unittest.main()
