"""Download orchestration with injected adapters; no school or personal data."""
import importlib.util
from pathlib import Path
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import Mock

SCRIPTS = Path(__file__).resolve().parents[1] / 'skills' / 'final-fighterz' / 'scripts'
sys.path.insert(0, str(SCRIPTS))
SPEC = importlib.util.spec_from_file_location('review_download_tests', SCRIPTS / 'review_download.py')
download = importlib.util.module_from_spec(SPEC)
SPEC.loader.exec_module(download)
COURSES = [{'id': 11, 'code': 'RC101', 'name': 'Circuit Analysis'},
           {'id': 22, 'code': 'MA202', 'name': 'Advanced Mathematics'}]


class DownloadTests(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.backend = Mock(return_value=Path('/adapter'))
        self.info = {'home': '/dedicated/profile', 'needs_setup': False}
        self.discovery = {'courses': COURSES}
        self.login = {'state': 'waiting', 'authenticated': False, 'awaiting_user': True, 'exit_code': 1}
        self.sync = Mock(side_effect=lambda backend, home, query, courses, output_dir=None:
                         {'course': next(c for c in courses if str(c['id']) == query), 'complete': True,
                          'course_dir': output_dir or '/materials/' + query})

    def args(self, **changes):
        values = {'backend_dir': None, 'home': None, 'site': None, 'course': None,
                  'all_courses': False, 'destination': None}
        values.update(changes)
        return SimpleNamespace(**values)

    def connect(self, backend, action, home=None, **extra):
        self.calls.append((action, home, extra))
        if action == 'info': return self.info
        if action == 'setup': return {'home': '/dedicated/profile', 'needs_setup': False}
        if action == 'courses':
            return self.discovery.pop(0) if isinstance(self.discovery, list) else self.discovery
        if action == 'login': return self.login
        self.fail('Unexpected action: ' + action)

    def run_download(self, **changes):
        return download.download_course_materials(self.args(**changes), get_backend=self.backend,
                                                  connect=self.connect, sync_selected=self.sync)

    def test_missing_site_asks_only_for_website_and_does_not_login(self):
        self.info['needs_setup'] = True
        result = self.run_download()
        self.assertEqual(result['state'], 'needs_site')
        self.assertEqual([c[0] for c in self.calls], ['info'])
        self.sync.assert_not_called()

    def test_first_site_sets_up_and_opens_browser_when_login_is_required(self):
        self.info['needs_setup'] = True
        self.discovery = {'state': 'needs_login', 'recover_with': 'login', 'exit_code': 2}
        result = self.run_download(site='https://school.example.invalid', course='RC101', destination='fixture-root')
        self.assertEqual([c[0] for c in self.calls], ['info', 'setup', 'courses', 'login'])
        self.assertEqual(self.calls[1][2]['site'], 'https://school.example.invalid')
        self.assertEqual(result['state'], 'awaiting_login')
        self.assertFalse(result['authenticated'])
        self.assertEqual(result['request']['course'], 'RC101')
        self.assertEqual(result['request']['destination'], 'fixture-root')
        self.assertEqual(result['request']['home'], '/dedicated/profile')
        self.sync.assert_not_called()

    def test_browser_login_success_refreshes_courses_once_and_downloads(self):
        self.discovery = [{'needs_login': True, 'exit_code': 2}, {'courses': COURSES[:1]}]
        self.login = {'state': 'done', 'authenticated': True}
        self.assertEqual(self.run_download()['state'], 'downloaded')
        self.assertEqual([c[0] for c in self.calls], ['info', 'courses', 'login', 'courses'])
        self.assertEqual(self.sync.call_args.args[2], '11')

    def test_network_and_access_errors_never_open_a_login_window(self):
        for state in ('connection_error', 'access_denied'):
            self.calls.clear()
            self.discovery = {'state': state, 'error': 'Fixture error', 'exit_code': 2}
            self.assertEqual(self.run_download()['state'], state)
            self.assertEqual([c[0] for c in self.calls], ['info', 'courses'])
        self.sync.assert_not_called()

    def test_missing_login_dependencies_are_preserved_without_retry(self):
        self.discovery = {'needs_login': True, 'exit_code': 2}
        self.login = {'state': 'dependency-missing', 'dependency_commands': [['python', '-m', 'pip']], 'exit_code': 2}
        result = self.run_download()
        self.assertEqual(result['dependency_commands'], self.login['dependency_commands'])
        self.assertEqual([c[0] for c in self.calls].count('login'), 1)
        self.sync.assert_not_called()

    def test_valid_saved_connection_does_not_need_browser_login_check(self):
        self.discovery = {'courses': COURSES[:1]}
        result = self.run_download()
        self.assertEqual(result['course_dir'], '/materials/11')
        self.assertEqual(result['course_count'], 1)
        self.assertEqual([c[0] for c in self.calls], ['info', 'courses'])

    def test_same_website_on_resume_does_not_repeat_setup(self):
        self.info['site'] = 'https://school.example.invalid'
        self.discovery = {'courses': COURSES[:1]}
        result = self.run_download(site='https://school.example.invalid/')
        self.assertEqual(result['state'], 'downloaded')
        self.assertEqual([c[0] for c in self.calls], ['info', 'courses'])

    def test_multiple_courses_require_a_selection_and_never_default_to_all(self):
        result = self.run_download()
        self.assertEqual((result['state'], result['course_count']), ('needs_course_selection', 2))
        self.sync.assert_not_called()

    def test_name_and_id_select_only_one_course(self):
        for query in ('Circuit Analysis', '22'):
            self.sync.reset_mock()
            result = self.run_download(course=query)
            self.assertEqual(result['state'], 'downloaded')
            self.assertEqual(result['course_count'], 1)
            self.sync.assert_called_once()

    def test_ambiguous_query_lists_candidates_without_download(self):
        self.discovery = {'courses': [dict(c, name='Shared course name') for c in COURSES]}
        result = self.run_download(course='Shared')
        self.assertEqual((result['state'], result['course_count']), ('needs_course_selection', 2))
        self.sync.assert_not_called()

    def test_explicit_all_courses_discovers_once_and_passes_the_same_index(self):
        result = self.run_download(all_courses=True)
        self.assertEqual((result['state'], result['course_count']), ('downloaded', 2))
        self.assertEqual([c[0] for c in self.calls].count('courses'), 1)
        self.assertTrue(all(call.args[3] is COURSES for call in self.sync.call_args_list))

    def test_destination_separates_colliding_names_and_reuses_stable_folders(self):
        with tempfile.TemporaryDirectory() as tmp:
            self.discovery = {'courses': [dict(COURSES[0], code='RC/101'), dict(COURSES[1], code='RC:101')]}
            first = self.run_download(all_courses=True, destination=tmp)
            targets = first['course_dirs']
            self.assertEqual(len(set(targets)), 2)
            self.assertTrue(all(Path(p).is_relative_to(Path(tmp).resolve()) for p in targets))
            Path(targets[0]).mkdir()
            marker = Path(targets[0]) / 'existing-course-source.txt'
            marker.write_text('retain this original', encoding='utf-8')
            self.assertEqual(targets, self.run_download(all_courses=True, destination=tmp)['course_dirs'])
            self.assertEqual(marker.read_text(encoding='utf-8'), 'retain this original')

    def test_one_incomplete_course_makes_the_all_course_result_partial(self):
        self.sync.side_effect = [{'complete': True, 'course_dir': '/one'},
                                 {'complete': False, 'course_dir': '/two', 'errors': ['Locked fixture']}]
        result = self.run_download(all_courses=True)
        self.assertEqual((result['state'], result['complete'], result['exit_code']), ('partial', False, 1))
        self.assertEqual(result['courses'][1]['errors'], ['Locked fixture'])

    def test_all_and_single_are_mutually_exclusive_before_using_any_connection(self):
        self.assertEqual(self.run_download(course='RC101', all_courses=True)['state'], 'invalid_request')
        self.backend.assert_not_called()


if __name__ == '__main__':
    unittest.main()
