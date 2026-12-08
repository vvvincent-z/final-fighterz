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


def download_course_materials(args, *, get_backend, connect, sync_selected, preview_selected=None):
    """One bounded attempt: setup, discover, optionally open login, then sync.

    Authentication is checked by reading courses, so valid token connections
    never need a browser check. Waiting for the user always returns immediately.
    """
    query = getattr(args, 'course', None)
    all_courses = bool(getattr(args, 'all_courses', False))
    destination = getattr(args, 'destination', None)
    resource_scope = getattr(args, 'resource_scope', None)
    request = {'course': query, 'all_courses': all_courses,
               'destination': str(destination) if destination is not None else None,
               'resource_scope': list(resource_scope) if resource_scope else None}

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
    previews = []
    if preview_selected is not None:
        for course in selected:
            try:
                preview = preview_selected(backend, home, str(course['id']), courses,
                                           output_dir=targets.get(str(course['id'])))
            except Exception as exc:
                return pending({'state': 'resource_preview_failed', 'exit_code': 2,
                                'course': course, 'error': type(exc).__name__, 'home': home})
            previews.append(preview)
        failed_previews = [p for p in previews if p.get('exit_code') or p.get('errors') or p.get('error')]
        if failed_previews:
            return pending({'state': 'resource_preview_incomplete', 'exit_code': 2, 'home': home,
                            'resource_previews': previews,
                            'message': '资源清单读取不完整，尚未开始下载。'})
        total_items = sum(int(p.get('total_items') or 0) for p in previews)
        if total_items == 0:
            return pending({'state': 'no_materials_found', 'exit_code': 2, 'home': home,
                            'resource_previews': previews,
                            'message': '没有发现可下载的课程资料，尚未开始下载。'})
        counts = Counter()
        assignment_count = 0
        not_directly_downloadable = Counter()
        unavailable_examples = {}
        for preview in previews:
            for name, summary in (preview.get('categories') or {}).items():
                if isinstance(summary, dict):
                    counts[name] += int(summary.get('count') or 0)
                    not_directly_downloadable[name] += int(summary.get('not_directly_downloadable_count') or 0)
                    unavailable_examples.setdefault(name, [])
                    for example in summary.get('not_directly_downloadable_examples') or []:
                        if len(unavailable_examples[name]) < 5 and example not in unavailable_examples[name]:
                            unavailable_examples[name].append(example)
            assignment_count += int((preview.get('assignment_materials') or {}).get('count') or 0)
        category_summary = dict(counts)
        category_summary['assignments'] = assignment_count  # A subset of documents, not an additive total.
        unavailable_total = sum(not_directly_downloadable.values())
        selection_required = (counts['recordings'] > 0 or counts['other'] > 0
                              or unavailable_total > 0 or total_items > 30)
        if not resource_scope and selection_required:
            return pending({'state': 'needs_material_selection', 'exit_code': 1, 'home': home,
                            'resource_previews': previews, 'discovered_categories': category_summary,
                            'not_directly_downloadable': dict(not_directly_downloadable),
                            'not_directly_downloadable_examples': unavailable_examples,
                            'default_resource_scope': ['documents'],
                            'message': '课程资源较多或包含录像/其他文件。请先选择下载类别；默认仅下载全部文档。'})
        if resource_scope is None:
            resource_scope = ['documents']
            request['resource_scope'] = list(resource_scope)
    results = []
    for course in selected:
        try:
            kwargs = {'output_dir': targets.get(str(course['id']))}
            if preview_selected is not None:
                kwargs['resource_scope'] = resource_scope or ['documents']
            result = sync_selected(backend, home, str(course['id']), courses, **kwargs)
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
    if resource_scope is not None:
        summary['resource_scope'] = list(resource_scope)
    if previews:
        summary['resource_previews'] = previews
    if destination:
        summary['destination_root'] = str(Path(destination).expanduser().resolve())
    return summary
