"""Connect and download course materials through the existing adapter only."""
from __future__ import annotations

from collections import Counter
from pathlib import Path
import re

from review_backend import CourseSelectionError, select_course


def _failed(result):
    return bool(result.get('error') or result.get('exit_code'))


def _needs_login(result):
    return bool(result.get('needs_login') or result.get('state') == 'needs_login'
                or result.get('recover_with') == 'login')


def _folder_name(code):
    name = re.sub(r'[^\w.\-]+', '-', str(code), flags=re.UNICODE).strip('.-')[:70] or 'course'
    if name.split('.')[0].upper() in {'CON', 'PRN', 'AUX', 'NUL', *(f'COM{i}' for i in range(1, 10)),
                                    *(f'LPT{i}' for i in range(1, 10))}:
        name = 'course-' + name
    return name


def _destinations(destination, courses):
    if not destination:
        return {}
    root = Path(destination).expanduser().resolve()
    bases = [_folder_name(c['code']) for c in courses]
    counts = Counter(name.casefold() for name in bases)
    result, used = {}, set()
    for course, base in zip(courses, bases):
        name = base + '-' + _folder_name(course['id']) if counts[base.casefold()] > 1 else base
        while name.casefold() in used:
            name += '-' + _folder_name(course['id'])
        used.add(name.casefold())
        path = (root / name).resolve()
        if not path.is_relative_to(root):
            raise ValueError('课程下载路径超出指定资料目录。')
        result[str(course['id'])] = str(path)
    return result


def download_course_materials(args, *, get_backend, connect, sync_selected):
    """One bounded attempt: setup, discover, optionally open login, then sync.

    Authentication is checked by reading courses, so valid token connections
    never need a browser check. Waiting for the user always returns immediately.
    """
    query = getattr(args, 'course', None)
    all_courses = bool(getattr(args, 'all_courses', False))
    destination = getattr(args, 'destination', None)
    request = {'course': query, 'all_courses': all_courses,
               'destination': str(destination) if destination is not None else None}

    def pending(result):
        return {**result, 'request': dict(request)}

    if query and all_courses:
        return pending({'state': 'invalid_request', 'exit_code': 2,
                        'error': '请选择指定课程或全部课程中的一种。'})
    backend = get_backend(args)
    info = connect(backend, 'info', getattr(args, 'home', None))
    if _failed(info):
        return pending(info)
    home = info.get('home') or getattr(args, 'home', None)
    request['home'] = home
    site = getattr(args, 'site', None)
    if info.get('needs_setup') and not site:
        return pending({'state': 'needs_site', 'exit_code': 2, 'home': home,
                        'message': '请提供你平时进入课程或交作业的网站网址。'})
    same_site = bool(site and info.get('site') and str(site).rstrip('/') == str(info['site']).rstrip('/'))
    if info.get('needs_setup') or (site and not same_site):
        info = connect(backend, 'setup', home, site=site, root=destination)
        if _failed(info):
            return pending(info)
        home = info.get('home') or home
        request['home'] = home
    discovery = connect(backend, 'courses', home)
    if _needs_login(discovery):
        login = connect(backend, 'login', home)
        if not login.get('authenticated') and login.get('state') not in ('ok', 'done'):
            if login.get('awaiting_user') or login.get('state') in ('waiting', 'starting'):
                return pending({**login, 'state': 'awaiting_login', 'login_state': login.get('state'),
                                'home': home, 'authenticated': False, 'awaiting_user': True, 'exit_code': 1,
                                'next_action': '等待用户完成网页登录；确认后按 request 继续本次下载。'})
            return pending(login)  # Preserve dependency commands and the user's pending request.
        discovery = connect(backend, 'courses', home)
    if _failed(discovery) or _needs_login(discovery):
        return pending(discovery)
    courses = discovery.get('courses')
    if not isinstance(courses, list) or any(not isinstance(c, dict) or c.get('id') is None
                                           or not c.get('code') for c in courses):
        return pending({'state': 'invalid_courses', 'exit_code': 2, 'error': '课程列表格式异常，未开始下载。'})
    if not courses:
        return pending({'state': 'no_courses', 'course_count': 0, 'courses': [], 'exit_code': 2,
                        'message': '当前连接没有可访问课程，请核对登录账户和课程访问权限。'})
    if not all_courses and not query and len(courses) > 1:
        return pending({'state': 'needs_course_selection', 'courses': courses, 'course_count': len(courses),
                        'home': home, 'exit_code': 1, 'message': '请选择要下载的课程，或明确选择全部课程。'})
    try:
        selected = courses if all_courses else [select_course(courses, query)] if query else courses
    except CourseSelectionError as exc:
        return pending({'state': 'needs_course_selection', 'courses': exc.candidates,
                        'course_count': len(exc.candidates), 'home': home, 'exit_code': 2,
                        'message': '课程名称不唯一或未找到，请从列表选择课程代码或编号。'})
    targets = _destinations(destination, courses)
    results = []
    for course in selected:
        try:
            result = sync_selected(backend, home, str(course['id']), courses,
                                   output_dir=targets.get(str(course['id'])))
        except Exception as exc:
            result = {'course': course, 'complete': False, 'exit_code': 2,
                      'errors': ['下载未完成：' + type(exc).__name__]}
        results.append(result)
    complete = all(r.get('complete') and not r.get('exit_code') for r in results)
    summary = dict(results[0]) if len(results) == 1 else {}
    summary.update({'state': 'downloaded' if complete else 'partial', 'complete': complete,
                    'course_count': len(results), 'courses': results,
                    'course_dirs': [r['course_dir'] for r in results if r.get('course_dir')],
                    'home': home, 'request': dict(request), 'exit_code': 0 if complete else 1})
    if destination:
        summary['destination_root'] = str(Path(destination).expanduser().resolve())
    return summary
