"""Exercise real upstream functions using only offline transport fixtures."""
import argparse
import json
from pathlib import Path
import socket
import sys
import tempfile
from types import SimpleNamespace
import unittest
from unittest.mock import patch


def run(backend):
    tools = Path(backend).resolve() / 'tools'
    if not (tools / 'coach.py').is_file():
        raise ValueError('Backend must contain the pinned tools directory.')
    sys.path.insert(0, str(tools))
    import canvas_api
    import cc_courses
    import cc_session
    import coach
    import mdl_collect
    import moodle_api

    class Contracts(unittest.TestCase):
        def setUp(self):
            temporary = tempfile.TemporaryDirectory()
            self.addCleanup(temporary.cleanup)
            self.home = Path(temporary.name)
            self.host = 'https://school.example.invalid/moodle'

        def test_login_worker_dispatch_avoids_study_context(self):
            args = SimpleNamespace(home=str(self.home), worker=True, site=None,
                                   lms='moodle', host=self.host + '/')
            with patch.object(coach, 'Ctx', side_effect=AssertionError('Study context invoked')), \
                    patch.object(cc_session, 'worker', return_value=0) as worker:
                self.assertEqual(coach.cmd_login(args), (0, {}))
            worker.assert_called_once_with(str(self.home), self.host, lms='moodle')
            self.assertEqual(list(self.home.iterdir()), [])

        def test_start_login_launches_only_the_login_worker(self):
            with patch.object(cc_session, 'visible_desktop', return_value=True), \
                    patch.object(cc_session.subprocess, 'Popen') as popen:
                result = cc_session.start_login(str(self.home), self.host, wait=0, lms='moodle')
            command = popen.call_args.args[0]
            self.assertEqual(Path(command[2]).resolve(), (tools / 'coach.py').resolve())
            self.assertEqual(command[3:], ['login', '--worker', '--home', str(self.home),
                                           '--host', self.host, '--lms', 'moodle'])
            self.assertEqual(result['state'], 'waiting')
            self.assertFalse((self.home / 'state.json').exists())

        def test_saved_session_check_does_not_relaunch_browser(self):
            host = 'https://canvas.example.invalid'
            (self.home / 'login.json').write_text(json.dumps({'host': host, 'lms': 'canvas'}))
            with patch.object(cc_session.SessionCanvas, 'fetch', return_value=({}, b'{"id":42,"name":"Fixture"}')) as fetch, \
                    patch.object(cc_session, '_spawn', side_effect=AssertionError('Unexpected login window')):
                result = cc_session.check(str(self.home), host)
            self.assertEqual((result['state'], result['name']), ('ok', 'Fixture'))
            fetch.assert_called_once_with(host + '/api/v1/users/self')
            with patch.object(cc_session.SessionCanvas, 'fetch', side_effect=canvas_api.CanvasAuthError('Fixture expired')):
                self.assertEqual(cc_session.check(str(self.home), host)['state'], 'expired')

        def test_canvas_pagination_and_course_identification(self):
            api = canvas_api.Canvas('https://canvas.example.invalid', 'fixture-token')
            next_url = api.host + '/api/v1/courses?page=2'
            transport = [({'Link': '<' + next_url + '>; rel="next"'}, b'[{"id":1,"course_code":"2026_RC101_S1"}]'),
                         ({}, b'[{"id":2,"course_code":"31251_AUT2026"}]')]
            with patch.object(api, 'fetch', side_effect=transport) as fetch:
                courses = api.get('/api/v1/courses?per_page=1')
            self.assertEqual([cc_courses.course_code_of(c) for c in courses], ['RC101', '31251'])
            self.assertEqual(fetch.call_args_list[1].args[0], next_url)
            with patch.object(api, 'fetch', return_value=transport[0]):
                with self.assertRaises(canvas_api.CanvasPagingError):
                    api.get('/api/v1/courses?per_page=1', max_pages=1)

        def test_canvas_original_download_keeps_binary_inside_destination(self):
            api = canvas_api.Canvas('https://canvas.example.invalid', 'fixture-token')
            body = b'%PDF-1.7\nfixture bytes\n'
            metadata = {'id': 7, 'display_name': '../lecture.pdf', 'url': api.host + '/file-body', 'size': len(body)}
            with patch.object(api, 'fetch', side_effect=[({}, json.dumps(metadata).encode()), ({}, body)]):
                result = api.download(7, str(self.home), max_bytes=1024)
            saved = Path(result['saved']).resolve()
            self.assertTrue(saved.is_relative_to(self.home.resolve()))
            self.assertEqual(saved.read_bytes(), body)
            self.assertEqual(result['bytes'], len(body))

        def test_moodle_real_ajax_state_and_module_conversion(self):
            host, home = self.host, self.home
            structure = {'cm': [{'id': 5, 'module': 'resource', 'name': 'Lecture'},
                                {'id': 6, 'module': 'folder', 'name': 'Practice'},
                                {'id': 7, 'module': 'assign', 'name': 'Assignment'}],
                         'section': [{'id': 2, 'number': 1, 'title': 'Week 1', 'cmlist': [5, 6, 7]}]}
            class Transport:
                def __init__(self): self.calls = []
                def get(self, url, headers=None, follow=False):
                    self.calls.append(('GET', url))
                    if url == host + '/my/courses.php':
                        body = '<script>M.cfg={"sesskey":"fixture-key","userId":42};</script>'
                    elif url == host + '/mod/folder/view.php?id=6':
                        body = '<body id="page-mod-folder-view"><a href="' + host + '/pluginfile.php/9/mod_folder/content/0/practice.pdf"><span class="fp-filename">Practice.pdf</span></a></body>'
                    else: raise AssertionError('Unexpected GET ' + url)
                    return 200, {'content-type': 'text/html'}, body.encode(), url
                def post(self, url, body, headers=None):
                    request = json.loads(body)[0]
                    method, args = request['methodname'], request['args']
                    self.calls.append((method, args))
                    if method == mdl_collect.ENROLLED and args['classification'] == 'allincludinghidden':
                        payload = [{'error': True, 'exception': {'errorcode': 'invalidparameter'}}]
                    else:
                        if method == mdl_collect.ENROLLED:
                            if args['classification'] != 'all' or args['limit'] != 0: raise AssertionError(args)
                            data = {'courses': [{'id': 42, 'shortname': 'RC101', 'fullname': 'Circuit Analysis'}]}
                        elif method == mdl_collect.STATE:
                            if args != {'courseid': 42}: raise AssertionError(args)
                            data = json.dumps(structure)
                        else: raise AssertionError(method)
                        payload = [{'error': False, 'data': data}]
                    return 200, {'content-type': 'application/json'}, json.dumps(payload).encode(), url
            transport = Transport()
            api = moodle_api.MoodleClient(host, str(home), transport=transport, retries=0)
            courses, fallback = mdl_collect._enrolled_all(api)
            self.assertTrue(fallback)
            self.assertEqual(courses[0]['id'], 42)
            state = mdl_collect._state(api, '42')
            errors = []
            modules = mdl_collect._modules(api, lambda label, fn, **kwargs: fn(), errors,
                                          'RC101', state, host, {'5': 'Lecture.pdf'})
            items = modules[0]['items']
            self.assertEqual([x['type'] for x in items], ['File', 'File', 'Assignment'])
            self.assertEqual(items[1]['content_id'], host + '/pluginfile.php/9/mod_folder/content/0/practice.pdf')
            self.assertEqual(items[2]['html_url'], host + '/mod/assign/view.php?id=7')
            self.assertEqual(errors, [])
            with self.assertRaises(moodle_api.MoodleError):
                api.ajax('core_enrol_get_users_courses', {'userid': 42})

    with patch.object(socket.socket, 'connect', side_effect=AssertionError('Network forbidden in contract checks')), \
            patch.object(socket.socket, 'connect_ex', side_effect=AssertionError('Network forbidden in contract checks')), \
            patch.object(socket, 'getaddrinfo', side_effect=AssertionError('DNS forbidden in contract checks')), \
            patch.object(cc_session, '_sync_playwright', side_effect=AssertionError('Browser forbidden in contract checks')):
        result = unittest.TextTestRunner(verbosity=2).run(unittest.defaultTestLoader.loadTestsFromTestCase(Contracts))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend-dir', required=True)
    sys.exit(run(parser.parse_args().backend_dir))
