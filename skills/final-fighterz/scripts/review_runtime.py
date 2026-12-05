"""Locate or bootstrap the download adapter. Never install the upstream skill."""
from __future__ import annotations

import hashlib
import io
import json
import os
from pathlib import Path, PurePosixPath
import shutil
import subprocess
import sys
import tempfile
import urllib.request
import zipfile

SKILL_DIR = Path(__file__).resolve().parents[1]
BACKEND_MODULES = ('canvas_api.py', 'cc_config.py', 'cc_session.py', 'cc_host.py',
                   'cc_courses.py', 'cc_paths.py', 'moodle_api.py', 'mdl_collect.py', 'coach.py')


def lock_data():
    return json.loads((SKILL_DIR / 'backend.lock.json').read_text(encoding='utf-8'))


def cache_root():
    return Path(os.environ.get('EXAM_REVIEW_CACHE', str(Path.home() / '.cache' / 'final-fighterz'))).expanduser()


def backend_candidates(explicit=None):
    if explicit:
        return [Path(explicit).expanduser()]
    if os.environ.get('EXAM_REVIEW_BACKEND'):
        return [Path(os.environ['EXAM_REVIEW_BACKEND']).expanduser()]
    # Reuse account configuration separately from executable code. A user's
    # installed CourseBridge dependencies may expose different session interfaces.
    return [cache_root() / lock_data()['revision']]


def backend_ready(root):
    return (root / 'LICENSE').is_file() and all((root / 'tools' / name).is_file() for name in BACKEND_MODULES)


def find_backend(explicit=None):
    for candidate in backend_candidates(explicit):
        if backend_ready(candidate):
            return candidate.resolve()
    if explicit or os.environ.get('EXAM_REVIEW_BACKEND'):
        raise ValueError('指定的下载适配器缺少必要模块或许可证；未回退到其他版本。')
    return None


def extract_verified_archive(data, target, expected):
    """Verify before extraction; reject traversal, symlinks and decompression bombs."""
    if hashlib.sha256(data).hexdigest() != expected:
        raise ValueError('下载适配器 SHA256 不匹配，未解压或运行。')
    target = Path(target)
    with zipfile.ZipFile(io.BytesIO(data)) as archive:
        entries = archive.infolist()
        if len(entries) > 10000 or sum(e.file_size for e in entries) > 100 * 1024 * 1024:
            raise ValueError('适配器压缩包超出大小限制。')
        roots = set()
        for entry in entries:
            parts = PurePosixPath(entry.filename).parts
            if not parts or entry.filename.startswith('/') or '\\' in entry.filename or '..' in parts or ':' in entry.filename:
                raise ValueError('适配器压缩包包含不安全路径。')
            if (entry.external_attr >> 16) & 0o170000 == 0o120000:
                raise ValueError('适配器压缩包包含符号链接。')
            roots.add(parts[0])
        if len(roots) != 1:
            raise ValueError('适配器压缩包根目录异常。')
        archive.extractall(target)
        root = target / next(iter(roots))
        if not backend_ready(root):
            raise ValueError('适配器压缩包缺少下载模块或许可证。')
        return root


def bootstrap(archive_path=None):
    lock = lock_data()
    cache = cache_root()
    destination = cache / lock['revision']
    if destination.is_dir() and backend_ready(destination):
        return {'backend_dir': str(destination.resolve()), 'already_present': True, 'revision': lock['revision']}
    if destination.exists():
        raise ValueError('下载适配器缓存不完整；请保留现场并换用 EXAM_REVIEW_CACHE 指定的新目录重试。')
    cache.mkdir(parents=True, exist_ok=True)
    if archive_path:
        data = Path(archive_path).read_bytes()
    else:
        req = urllib.request.Request(lock['url'], headers={'User-Agent': 'final-fighterz/0.2.1'})
        with urllib.request.urlopen(req, timeout=30) as response:
            data = response.read(20 * 1024 * 1024 + 1)
        if len(data) > 20 * 1024 * 1024:
            raise ValueError('适配器下载超过 20 MiB。')
    with tempfile.TemporaryDirectory(prefix='bootstrap-', dir=cache) as scratch:
        root = extract_verified_archive(data, scratch, lock['sha256'])
        # Cache code as a dependency, outside every skill discovery directory.
        # Keep its original LICENSE/notices; no upstream entrypoint is registered.
        if not destination.exists():
            shutil.move(str(root), str(destination))
    return {'backend_dir': str(destination.resolve()), 'revision': lock['revision'],
            'license': lock['license'], 'notice': lock['notice'], 'registered_upstream_skill': False}


def decode_result(stdout):
    """Accept a final JSON object even when an older adapter logs before it."""
    decoder = json.JSONDecoder()
    for i, char in enumerate(stdout):
        if char != '{':
            continue
        try:
            obj, end = decoder.raw_decode(stdout[i:])
            if isinstance(obj, dict) and not stdout[i + end:].strip():
                return obj
        except ValueError:
            pass
    raise ValueError('下载适配器未返回 JSON；请检查版本和解释器，不能把它当作同步成功。')


def run_worker(script, backend, args, *, input_text=None, timeout=120):
    env = dict(os.environ, PYTHONUTF8='1', PYTHONIOENCODING='utf-8')
    command = [sys.executable, str(SKILL_DIR / 'scripts' / script), '--backend-dir', str(backend), *args]
    result = subprocess.run(command, input=input_text, capture_output=True, text=True, encoding='utf-8',
                            errors='replace', env=env, timeout=timeout, shell=False)
    try:
        obj = decode_result(result.stdout)
    except ValueError:
        # Raw stderr may contain URLs/cookies from external modules; do not echo it.
        raise ValueError('下载适配器执行失败，未返回有效结果。可运行 doctor 检查依赖。') from None
    obj['exit_code'] = result.returncode or int(obj.get('exit_code', 0))
    return obj
