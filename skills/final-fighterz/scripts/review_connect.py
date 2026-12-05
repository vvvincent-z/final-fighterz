"""Download-only connection setup. No deadlines, plans, inbox or LMS writes."""
from __future__ import annotations

import argparse
import contextlib
import io
import importlib.util
import json
import os
from pathlib import Path
import re
import sys
import urllib.error
from urllib.parse import urlsplit


class LoginRequired(ValueError):
    """The current school's profile needs authentication, not reconfiguration."""


def choose_home(override=None):
    if override:
        return Path(override).expanduser().resolve()
    own = Path.home() / '.config' / 'final-fighterz' / 'profile'
    if (own / 'config.json').is_file():
        return own
    from cc_paths import home_dir
    existing = Path(home_dir())
    return existing if (existing / 'config.json').is_file() else own


def read_config(home):
    path = home / 'config.json'
    return json.loads(path.read_text(encoding='utf-8')) if path.is_file() else {}


def save_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('w', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    if os.name != 'nt':
        path.chmod(0o600)


def isolate_token(home, config):
    if not config.get('exam_review_profile'):
        return
    import cc_token
    def token():
        path = home / 'canvas-token'
        if not path.is_file():
            raise LoginRequired('当前学校尚未登录：请运行 backend login；Canvas token 也可作为用户主动选择的替代方式。')
        binding = home / 'token-host.json'
        if not binding.is_file() or json.loads(binding.read_text(encoding='utf-8')).get('host') != config.get('canvas_host'):
            raise LoginRequired('token 与当前学校网址不匹配，请为当前学校重新登录或保存 token。')
        return path.read_text(encoding='utf-8').strip()
    cc_token.token = token


def connection_info(home, config):
    return {'home': str(home), 'needs_setup': not bool(config), 'site': config.get('canvas_host'),
            'platform': config.get('lms', 'canvas') if config else None,
            'reusing_coursebridge_profile': bool(config and not config.get('exam_review_profile')),
            'courses': [{k: c.get(k) for k in ('id', 'code', 'name')} for c in config.get('courses', [])]}


class DownloadContext:
    """Only credentials and material paths; no study-state migration or scans."""

    def __init__(self, home, config):
        self.home = str(Path(home).resolve())
        self.raw_cfg = config
        self.cfg = dict(config)
        self.is_v1 = False
        self._api = None

    def course_dir(self, code):
        name = next((c.get('name') or '' for c in self.cfg.get('courses', []) if c['code'] == code), '')
        label = name if code.casefold() in name.casefold() else f'{code} {name}'
        label = re.sub(r'[\\/:*?"<>|\r\n\t]+', ' ', label)
        label = re.sub(r'\s+', ' ', label).strip().rstrip('. ')[:80] or 'course'
        root = Path(self.cfg.get('root') or Path.home() / 'FinalFighterz').expanduser()
        return str(root / label)

    def materials_dir(self, code):
        return str(Path(self.course_dir(code)) / '课件')

    @property
    def api(self):
        if self._api is None:
            import cc_session
            host = self.cfg.get('canvas_host')
            if not host:
                raise ValueError('缺少学校网址，请先运行 setup。')
            platform = self.cfg.get('lms', 'canvas')
            if platform == 'moodle':
                if not cc_session.has_login(self.home):
                    raise LoginRequired('请先运行 backend login 登录 Moodle。')
                import moodle_api
                self._api = moodle_api.MoodleClient(host, self.home)
            elif platform == 'canvas':
                if cc_session.has_login(self.home):
                    self._api = cc_session.SessionCanvas(host, self.home)
                else:
                    import canvas_api
                    import cc_token
                    isolate_token(Path(self.home), self.cfg)
                    self._api = canvas_api.Canvas(host, cc_token.token())
            else:
                raise ValueError('当前平台没有下载适配器。')
        return self._api


def make_context(home):
    home = choose_home(home)
    config = read_config(home)
    if config.get('exam_review_profile'):
        return DownloadContext(home, config)
    # Existing upstream profiles keep their established layout and auth.
    from cc_config import Ctx
    return Ctx(str(home), quiet=True)


def setup(home, args):
    site = args.site.strip()
    parsed = urlsplit(site)
    if parsed.scheme != 'https' or not parsed.hostname or parsed.username or parsed.password:
        raise ValueError('请提供学校课程网站的 HTTPS 网址（不带账号密码）。')
    from cc_host import detect_lms
    kind, base = detect_lms(site)
    if args.platform:
        if kind and kind != args.platform:
            raise ValueError('网址探测结果与指定平台不一致，请核对学校网址。')
        kind = args.platform
    if kind not in ('canvas', 'moodle'):
        return {'error': '当前网站未识别为 Canvas 或 Moodle。请核对网址；其他平台需要新增下载适配器。',
                'supported': ['canvas', 'moodle'], 'exit_code': 2}
    # Moodle may be hosted under a subdirectory. Preserve the detected base.
    base = (base or (site.rstrip('/') if kind == 'moodle' else f'https://{parsed.netloc}')).rstrip('/')
    current = read_config(home)
    if current:
        if current.get('canvas_host', '').rstrip('/') != base:
            raise ValueError('当前档案属于另一学校；请用 --home 指定新的档案目录，不覆盖已有登录。')
        return connection_info(home, current)
    if args.root:
        materials_root = Path(args.root).expanduser().resolve()
    else:
        from cc_paths import desktop_dir
        materials_root = Path(desktop_dir()) / 'FinalFighterz'
    config = {'schema_version': 3, 'exam_review_profile': True, 'lms': kind, 'canvas_host': base,
              'courses': [], 'course_tz': 'UTC', 'user_tz': 'auto',
              'root': str(materials_root),
              'materials': {'auto_download': False, 'max_mb': 100}}
    save_json(home / 'config.json', config)
    return connection_info(home, config)


def list_courses(home, config):
    from cc_courses import course_code_of
    isolate_token(home, config)
    ctx = make_context(home)
    api = ctx.api
    try:
        if config.get('lms') == 'moodle':
            from mdl_collect import _enrolled_all
            raw, fell_back = _enrolled_all(api)
            courses = [{'id': c['id'], 'code': c.get('shortname') or f"C{c['id']}",
                        'name': c.get('fullname') or c.get('shortname')} for c in raw]
        else:
            raw = api.get('/api/v1/courses?enrollment_state=active&include[]=term&per_page=100')
            if not isinstance(raw, list):
                raise ValueError('课程列表响应异常，未更新档案。')
            courses = [{'id': c['id'], 'code': course_code_of(c), 'name': c.get('name')} for c in raw if c.get('id')]
        # Keep conflicting codes distinct; matching by a name/code must stay unambiguous.
        counts = {}
        for course in courses:
            counts[course['code'].casefold()] = counts.get(course['code'].casefold(), 0) + 1
        for course in courses:
            if counts[course['code'].casefold()] > 1:
                course['code'] = f"{course['code']}-{course['id']}"
        if not config.get('exam_review_profile'):
            # Preserve folder names and codes in an existing downloader profile.
            known = {str(c.get('id')): c for c in config.get('courses', [])}
            for course in courses:
                old = known.get(str(course['id']))
                if old:
                    course.update({k: old[k] for k in ('code', 'name') if old.get(k)})
        if config.get('exam_review_profile'):
            config['courses'] = courses
            save_json(home / 'config.json', config)
        return {'home': str(home), 'courses': courses, 'profile_updated': bool(config.get('exam_review_profile')),
                'warnings': ['Moodle课程列表采用兼容回退，覆盖需核实。'] if config.get('lms') == 'moodle' and fell_back else []}
    except urllib.error.HTTPError as exc:
        # Session clients already translate genuine login failures. Preserve an
        # unclassified 401 instead of overriding their more precise decision.
        exc.final_fighterz_session_based = type(api).__name__ in ('SessionCanvas', 'MoodleClient')
        raise
    finally:
        close = getattr(api, 'close', None)
        if close:
            close()


def login_dependencies(home, config):
    return {'state': 'dependency-missing', 'home': str(home), 'host': config['canvas_host'],
            'authenticated': False, 'awaiting_user': False,
            'error': '浏览器登录缺少 Playwright；由助手补齐登录依赖后重试。', 'exit_code': 2,
            'next_action': '补齐 dependency_commands 中的登录依赖，然后运行 backend login。',
            'dependency_commands': [[sys.executable, '-m', 'pip', 'install', 'playwright', 'tzdata'],
                                    [sys.executable, '-m', 'playwright', 'install', 'chromium']]}


def login_reply(raw, home, config):
    """Translate session states without forwarding upstream-only commands/secrets."""
    if not isinstance(raw, dict):
        raise ValueError('登录适配器未返回状态结果，请运行 backend login-check 核实。')
    state = str(raw.get('state') or 'unknown')
    authenticated = state in ('ok', 'done')
    waiting = state in ('waiting', 'starting')
    if authenticated:
        message = '登录已确认，可以读取课程列表。'
        action = 'backend courses'
    elif waiting:
        message = '登录尚未完成，请在弹出的窗口中完成登录；完成后运行 backend login-check。'
        action = '等待用户完成登录后运行 backend login-check。'
    elif state == 'none':
        message, action = '当前档案尚未登录。', 'backend login'
    elif state == 'expired':
        message, action = '保存的登录已失效，需要重新登录。', 'backend login'
    elif state == 'no_window':
        message = '当前环境未能显示登录窗口，尚未登录。'
        action = '按宿主正式权限机制，在可见桌面运行同一 backend login 并保留 --home；不要改用其他浏览器保存会话。'
    elif state in ('closed', 'timeout'):
        message, action = '登录窗口已关闭或等待超时，登录尚未完成。', 'backend login'
    elif state == 'failed':
        message = '登录未完成，请检查登录窗口和浏览器依赖。'
        action = '检查当前档案 logs/login.log 中的失败原因，修复后运行 backend login。'
    else:
        message = '登录返回了未识别的状态，尚未确认登录有效。'
        action = 'backend login-check'
    result = {'state': state, 'home': str(home), 'host': config['canvas_host'],
              'platform': config.get('lms', 'canvas'), 'authenticated': authenticated,
              'awaiting_user': waiting, 'message': message, 'next_action': action,
              'exit_code': 0 if authenticated else 1 if waiting else 2}
    if authenticated and isinstance(raw.get('name'), str):
        result['name'] = raw['name']
    return result


def execute(args):
    home = choose_home(args.home)
    if args.action == 'setup':
        return setup(home, args)
    config = read_config(home)
    if args.action == 'info':
        return connection_info(home, config)
    if not config:
        raise ValueError('还未连接学校：请先运行 setup --site 学校课程网站网址。')
    if args.action == 'courses':
        return list_courses(home, config)
    if args.action in ('login', 'login-check'):
        if args.action == 'login' and importlib.util.find_spec('playwright') is None:
            return login_dependencies(home, config)
        import cc_session
        if args.action == 'login-check':
            try:
                raw = cc_session.check(str(home), config['canvas_host'])
            except Exception:
                if importlib.util.find_spec('playwright') is None:
                    return login_dependencies(home, config)
                raise
        else:
            raw = cc_session.start_login(str(home), config['canvas_host'], wait=0, lms=config.get('lms', 'canvas'))
        return login_reply(raw, home, config)
    if args.action == 'token-set':
        if config.get('lms', 'canvas') != 'canvas':
            raise ValueError('Moodle 使用登录窗口，不使用 Canvas token。')
        if not config.get('exam_review_profile'):
            raise ValueError('复用的 CourseBridge 档案保持只读；要保存独立 token，请用 --home 创建本项目专用档案。')
        import cc_token
        import canvas_api
        token = cc_token.pick_token(cc_token.read_stdin())
        if not token:
            raise ValueError('标准输入中未收到唯一 token，未保存。')
        # Verify only against the school already recorded by setup.
        canvas_api.Canvas(config['canvas_host'], token).get('/api/v1/users/self/profile')
        token_path = home / 'canvas-token'
        save_json(home / 'token-host.json', {'host': config['canvas_host']})
        with token_path.open('w', encoding='utf-8') as stream:
            stream.write(token + '\n')
        if os.name != 'nt':
            token_path.chmod(0o600)
        return {'saved': True, 'home': str(home), 'site': config['canvas_host']}
    raise ValueError('未知连接动作。')


def failure_reply(exc):
    """Classify recovery without returning exception text containing auth data."""
    status = exc.code if isinstance(exc, urllib.error.HTTPError) else None
    result = {'error_type': type(exc).__name__, 'exit_code': 2}
    if status is not None:
        result['http_status'] = status
    if isinstance(exc, LoginRequired) or type(exc).__name__ == 'CanvasAuthError' or (status == 401 and not getattr(exc, 'final_fighterz_session_based', False)):
        return {**result, 'state': 'needs_login', 'recover_with': 'login',
                'error': '当前学校连接尚未登录或登录已失效，请使用网页登录。', 'next_action': 'backend login'}
    if status in (403, 404):
        return {**result, 'state': 'access_denied', 'error': '学校拒绝访问当前课程资源或资源不存在，请核对访问权限。'}
    if type(exc).__name__ == 'LoginUnavailable':
        return {**result, 'state': 'browser_unavailable', 'error': '专用登录浏览器未能启动，请检查可见窗口和浏览器依赖。',
                'next_action': '保留当前档案，解决浏览器启动问题后运行 backend login。'}
    if status == 429 or (status is not None and status >= 500) or isinstance(exc, (urllib.error.URLError, TimeoutError, ConnectionError)):
        return {**result, 'state': 'connection_error', 'error': '学校网站暂时无法连接或服务返回错误；保留现有登录后重试。'}
    message = str(exc) if isinstance(exc, ValueError) else '连接未完成：请核对平台和下载适配器依赖；学校资料尚未同步。'
    return {**result, 'state': 'connection_error', 'error': message}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--backend-dir', required=True)
    parser.add_argument('--home')
    parser.add_argument('--action', choices=['info', 'setup', 'login', 'login-check', 'courses', 'token-set'], required=True)
    parser.add_argument('--site')
    parser.add_argument('--platform', choices=['canvas', 'moodle'])
    parser.add_argument('--root')
    args = parser.parse_args()
    sys.path.insert(0, str(Path(args.backend_dir) / 'tools'))
    try:
        with contextlib.redirect_stdout(io.StringIO()):
            result = execute(args)
        code = int(result.get('exit_code', 0))
    except Exception as exc:
        result, code = failure_reply(exc), 2
    print(json.dumps(result, ensure_ascii=False, indent=2, default=str))
    return code


if __name__ == '__main__':
    sys.exit(main())
