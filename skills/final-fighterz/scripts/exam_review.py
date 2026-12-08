"""Course download, review handoff and source checks for local agents."""
from __future__ import annotations

import argparse
from datetime import datetime
import hashlib
import importlib.util
import json
from pathlib import Path
import re
import secrets
import sys

from review_runtime import bootstrap, find_backend, lock_data, run_worker
from review_sources import build_inventory

MODES = {
    'knowledge': '知识点专攻：按主题讲清概念、公式条件与推导，结合 assignment 和例题逐步练习，适合有时间准备。',
    'rescue': '综合考前急救：先盘点所有材料，按证据选择课件、作业、例题及可用试卷，突出识别线索、解题步骤与易错点。',
    'custom': '自定义：以用户的具体要求决定组织方式、深度与范围。',
    'past-paper': '历年卷主导：按实际试卷题型组织，以题目和分步解答为主，每处知识点回链至课程文件的具体页或幻灯片。',
}


def write_json(path, value):
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(value, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')


def required_backend(args):
    found = find_backend(args.backend_dir)
    return found or Path(bootstrap()['backend_dir'])


def connect(backend, action, home=None, **extra):
    flags = ['--action', action]
    if home:
        flags += ['--home', str(home)]
    for key, value in extra.items():
        if value is not None:
            flags += ['--' + key.replace('_', '-'), str(value)]
    input_text = sys.stdin.read() if action == 'token-set' else None
    return run_worker('review_connect.py', backend, flags, input_text=input_text)


def doctor(args):
    backend = find_backend(args.backend_dir)
    result = {'python': sys.version.split()[0], 'python_executable': sys.executable,
              'backend_dir': str(backend) if backend else None, 'needs_bootstrap': backend is None,
              'optional_readers': {m: importlib.util.find_spec(m) is not None for m in ('pypdf', 'playwright')},
              'backend_license': lock_data()['license'], 'network_accessed': False}
    if backend:
        result['connection'] = connect(backend, 'info', args.home)
    return result


def sync(args):
    backend = required_backend(args)
    info = connect(backend, 'info', args.home)
    if info.get('error'):
        return info
    if info.get('needs_setup'):
        return {**info, 'exit_code': 2, 'next_action': '向用户要学校课程网站网址，然后 setup --site URL；不猜学校。'}
    courses = connect(backend, 'courses', info['home'])
    if courses.get('exit_code'):
        return courses
    return sync_selected(backend, info['home'], args.course, courses['courses'], args.output_dir)


def preview_selected(backend, home, query, courses, output_dir=None):
    flags = ['--home', str(home), '--course', str(query), '--courses-json',
             json.dumps(courses, ensure_ascii=False), '--preview-only']
    if output_dir:
        flags += ['--output-dir', str(Path(output_dir).expanduser().resolve())]
    return run_worker('review_backend.py', backend, flags, timeout=1800)


def sync_selected(backend, home, query, courses, output_dir=None, resource_scope=None):
    flags = ['--home', str(home), '--course', str(query),
             '--courses-json', json.dumps(courses, ensure_ascii=False)]
    if output_dir:
        flags += ['--output-dir', str(Path(output_dir).expanduser().resolve())]
    for scope in resource_scope or []:
        flags += ['--resource-scope', str(scope)]
    result = run_worker('review_backend.py', backend, flags, timeout=1800)
    # Save acquisition gaps alongside the source root so later preparation cannot
    # mistake an incomplete download for the whole course. No credentials saved.
    if result.get('course_dir'):
        write_json(Path(result['course_dir']) / '.exam-review' / 'acquisition.json', result)
    return result


def next_output(root, course, mode, fmt, date):
    safe = re.sub(r'[\\/:*?"<>|\r\n\t]', '-', course).strip('. ') or 'course'
    folder = root / '产出' / '考试复习'
    stem = f'{safe}-{mode}-{date}'
    path, number = folder / f'{stem}.{fmt}', 2
    while path.exists():
        path = folder / f'{stem}-{number:02d}.{fmt}'
        number += 1
    return path


def prepare(args):
    if args.mode == 'custom' and not (args.request or '').strip():
        raise ValueError('自定义模式需要 --request 写明用户的要求。')
    inventory = build_inventory(Path(args.course_dir))
    root = Path(inventory['course_dir'])
    if not inventory['sources']:
        skipped = [s['path'] for s in inventory.get('skipped_files', [])]
        detail = '；未自动支持的文件：' + ', '.join(skipped) if skipped else ''
        raise ValueError('课程目录中没有可自动识别的资料；先下载或使用可用读取器/可读副本' + detail)
    excluded = set(args.exclude_source or [])
    unknown = excluded - {s['path'] for s in inventory['sources']}
    if unknown:
        raise ValueError('排除路径不在盘点结果中：' + ', '.join(sorted(unknown)))
    selected, canonical = [], {}
    for source in inventory['sources']:
        if source['path'] in excluded:
            continue
        key = source['sha256'] or source['id']
        if key in canonical:
            source['duplicate_of'] = canonical[key]
        else:
            canonical[key] = source['id']
            source.pop('duplicate_of', None)
            selected.append(source)
    if not selected:
        raise ValueError('所选范围没有独立资料，无法准备复习。')
    run = root / '.exam-review' / 'runs' / (datetime.now().strftime('%Y%m%d-%H%M%S') + '-' + secrets.token_hex(3))
    run.mkdir(parents=True)
    source_dir = run / 'sources'
    source_dir.mkdir()
    selected_ids = {s['id'] for s in selected}
    for source in inventory['sources']:
        units = source['text_units']
        if source['id'] in selected_ids:
            text_path = source_dir / (source['id'] + '.txt')
            lines = [f"SOURCE {source['id']} | {source['path']} | classification is a hint only"]
            for unit in units:
                label = next((f'{k} {unit[k]}' for k in ('page', 'slide', 'paragraph', 'line') if k in unit), 'unit')
                lines.append(f'\n--- {label} ---\n' + unit['text'])
            text_path.write_text('\n'.join(lines) + '\n', encoding='utf-8')
            source['text_file'] = str(text_path)
        source['text_units'] = [{k: v for k, v in unit.items() if k != 'text'} for unit in units]
    acquisition_path = root / '.exam-review' / 'acquisition.json'
    acquisition = json.loads(acquisition_path.read_text(encoding='utf-8')) if acquisition_path.is_file() else None
    date = args.date or datetime.now().astimezone().date().isoformat()
    datetime.strptime(date, '%Y-%m-%d')
    output = next_output(root, args.course or root.name, args.mode, args.format, date)
    gaps = [s['path'] for s in selected if s['extraction']['status'] != 'extracted']
    manifest = {**inventory, 'mode': args.mode, 'request': args.request, 'language': args.language,
                'output_format': args.format, 'output_path': str(output), 'selected_source_ids': sorted(selected_ids),
                'excluded_sources': sorted(excluded), 'acquisition': acquisition,
                'reader_gaps': gaps, 'generated_at': datetime.now().astimezone().isoformat()}
    write_json(run / 'manifest.json', manifest)
    rows = ['| ID | 文件 | 暂定类型 | 提取状态 |', '|---|---|---|---|']
    for source in selected:
        rows.append(f"| {source['id']} | {source['path'].replace('|', '/')} | {source['kind_hint']} | {source['extraction']['status']} |")
    instructions = '\n'.join([
        '# Agent 复习任务说明', '', MODES[args.mode], '',
        f'用户要求：{args.request or "按所选模式覆盖课程资料中可核实的相关内容。"}',
        f'语言：{args.language}；格式：{args.format}；建议输出：{output}', '',
        '此说明和 manifest 是中间文件，不能作为期末复习成品交付。',
        '逐一核实文件的真实类型、课程范围与所选资料；text_file 为按位置索引的文字，不证明图片、公式已正确读取。',
        '读取所选资料后生成完整复习文档。中文模式保留英文原题并给中文解释；双语模式英文在前逐段对应。',
        '知识解释只依据本地课程资料；区分原文、推导和自编练习。不要把作业要求当作已提供标准答案。',
        '引用使用 [src-ID:p1]（PDF物理页）、[src-ID:s1]（PPT幻灯片）、[src-ID:para1] 或 [src-ID:l1]。',
        '每个关键解释/代表题均带来源；历年卷解法中的知识点还要回链课件。原文件名和原始位置在来源表中列明。',
        '数学使用标准 LaTeX。渲染或人工核验公式、图表；工具检查不能证明题解正确。',
        '若有下载缺口或不可读资料，先尝试可用读取器；仍无法核实则告知确切文件/位置，等待补源或用户明确缩小范围。',
        '没有用户允许，不生成或交付含未解决缺口的局部复习。不得预测考试概率、虚构年份、分值或知识点。',
        '只在用户要求时加入模拟题。保持课程原件不变，输出不得覆盖已有文档。', '',
        '## 本次来源', '', *rows, '',
        f'读取器缺口：{json.dumps(gaps, ensure_ascii=False)}',
        f'未自动读取的文件：{json.dumps(inventory.get("skipped_files", []), ensure_ascii=False)}；核实其相关性，不能声称已经覆盖。',
        f'获取状态：{"未进行网站同步，仅本地资料" if acquisition is None else "见 manifest.acquisition，核对 complete/errors/warnings"}',
        f'明确排除：{json.dumps(sorted(excluded), ensure_ascii=False)}', '',
        '完整索引及 text_file 路径见同目录 manifest.json。',
    ])
    (run / 'brief.md').write_text(instructions + '\n', encoding='utf-8')
    return {'manifest': str(run / 'manifest.json'), 'brief': str(run / 'brief.md'), 'output_path': str(output),
            'selected_sources': len(selected), 'duplicates_omitted': sum(bool(s.get('duplicate_of')) for s in inventory['sources']),
            'reader_gaps': gaps, 'document_generated': False, 'next_action': 'Agent 读取 brief 和来源，解决缺口后撰写并核验文档。'}


CITATION = re.compile(r'\[(src-[0-9a-f]{16}):(para|p|s|l)([1-9]\d*)\]')


def check_document(manifest_path, document_path):
    manifest = json.loads(Path(manifest_path).read_text(encoding='utf-8'))
    text = Path(document_path).read_text(encoding='utf-8')
    root = Path(manifest['course_dir']).resolve()
    sources = {s['id']: s for s in manifest['sources']}
    selected = set(manifest['selected_source_ids'])
    errors = []
    matches = list(CITATION.finditer(text))
    if not matches:
        errors.append('没有找到可定位来源引用。')
    for match in matches:
        sid, kind, number = match.groups()
        source = sources.get(sid)
        if not source or sid not in selected:
            errors.append('引用了未选中的来源：' + sid)
            continue
        key = {'p': 'page', 's': 'slide', 'para': 'paragraph', 'l': 'line'}[kind]
        locations = {unit[key] for unit in source.get('text_units', []) if key in unit}
        if not locations and source.get('extraction', {}).get('status') != 'extracted':
            errors.append('来源缺少可校验的位置索引，请重新盘点或人工核验并披露检查限制：' + sid)
        elif int(number) not in locations:
            errors.append('引用位置不在盘点结果中：' + match.group(0))
    for sid in selected:
        source = sources[sid]
        path = (root / source['path']).resolve()
        if not path.is_relative_to(root) or not path.is_file():
            errors.append('来源文件不存在或路径越界：' + source['path'])
        elif hashlib.sha256(path.read_bytes()).hexdigest() != source['sha256']:
            errors.append('来源文件在盘点后发生变化：' + source['path'])
    prose = re.sub(r'```.*?```|~~~.*?~~~', '', text, flags=re.S)
    math = re.sub(r'\\\$', '', prose)
    if len(re.findall(r'(?<!\$)\$\$(?!\$)', math)) % 2:
        errors.append('显示公式 $$ 分隔符数量为奇数。')
    math = math.replace('$$', '')
    if math.count('$') % 2:
        errors.append('行内公式 $ 分隔符数量为奇数。')
    return {'passed': not errors, 'citation_count': len(matches), 'errors': sorted(set(errors)),
            'limitations': '仅检查引用位置、来源版本及基础分隔符；须另行核验题解、知识覆盖和实际渲染。',
            'exit_code': 1 if errors else 0}


def parser():
    root = argparse.ArgumentParser(description=__doc__)
    commands = root.add_subparsers(dest='command', required=True)
    def connection_options(command):
        command.add_argument('--backend-dir')
        command.add_argument('--home')
    connection_options(commands.add_parser('doctor', help='Read-only environment check'))
    boot = commands.add_parser('bootstrap', help='Cache the pinned download adapter')
    boot.add_argument('--archive', help='Offline archive; SHA256 must match backend.lock.json')
    setup_parser = commands.add_parser('setup', help='Connect a course website without other study features')
    connection_options(setup_parser)
    setup_parser.add_argument('--site', required=True)
    setup_parser.add_argument('--platform', choices=['canvas', 'moodle'])
    setup_parser.add_argument('--root')
    backend = commands.add_parser('backend', help='Download-only connection actions')
    connection_options(backend)
    backend.add_argument('action', choices=['info', 'login', 'login-check', 'courses', 'token-set'])
    sync_parser = commands.add_parser('sync', help='Download one uniquely matched course')
    connection_options(sync_parser)
    sync_parser.add_argument('--course', required=True)
    sync_parser.add_argument('--output-dir')
    download_parser = commands.add_parser('download', help='Connect, authenticate, select courses and download materials')
    connection_options(download_parser)
    download_parser.add_argument('--site', help='School course website; only required for a missing connection')
    selection = download_parser.add_mutually_exclusive_group()
    selection.add_argument('--course', help='Course name, code or ID')
    selection.add_argument('--all-courses', action='store_true', help='Download all discovered courses only when requested')
    download_parser.add_argument('--destination', help='Materials root; each selected course gets a separate folder')
    download_parser.add_argument('--resource-scope', action='append',
                                 choices=['documents', 'slides', 'assignments', 'recordings', 'other', 'all'],
                                 help='Choose resource categories after a preview; repeat for multiple categories')
    inv = commands.add_parser('inventory', help='Read-only local course inventory')
    inv.add_argument('--course-dir', required=True)
    inv.add_argument('--out')
    prep = commands.add_parser('prepare', help='Create source index and agent handoff, not a finished review')
    prep.add_argument('--course-dir', required=True)
    prep.add_argument('--course')
    prep.add_argument('--mode', required=True, choices=list(MODES))
    prep.add_argument('--request')
    prep.add_argument('--format', choices=['md', 'docx', 'pdf'], default='md')
    prep.add_argument('--language', choices=['zh', 'en', 'bilingual'], default='zh')
    prep.add_argument('--exclude-source', action='append', help='Only after user explicitly narrows the scope')
    prep.add_argument('--date', help='Output date YYYY-MM-DD; defaults to local calendar date')
    check = commands.add_parser('check', help='Check Markdown source references and basic formulas')
    check.add_argument('--manifest', required=True)
    check.add_argument('--document', required=True)
    return root


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    args = parser().parse_args(argv)
    try:
        if args.command == 'doctor':
            result = doctor(args)
        elif args.command == 'bootstrap':
            result = bootstrap(args.archive)
        elif args.command == 'setup':
            result = connect(required_backend(args), 'setup', args.home, site=args.site, platform=args.platform, root=args.root)
        elif args.command == 'backend':
            result = connect(required_backend(args), args.action, args.home)
        elif args.command == 'sync':
            result = sync(args)
        elif args.command == 'download':
            from review_download import download_course_materials
            result = download_course_materials(args, get_backend=required_backend, connect=connect,
                                               sync_selected=sync_selected, preview_selected=preview_selected)
        elif args.command == 'inventory':
            inventory = build_inventory(Path(args.course_dir))
            if args.out:
                write_json(args.out, inventory)
                result = {'inventory': str(Path(args.out).resolve()), 'counts': inventory['counts'], 'warnings': inventory['warnings']}
            else:
                # Keep a large course's extracted text out of the chat context.
                # prepare writes indexed per-source text; --out retains full JSON.
                result = {**inventory, 'sources': [
                    {**source, 'text_units': [{k: v for k, v in unit.items() if k != 'text'}
                                              for unit in source['text_units']]}
                    for source in inventory['sources']]}
        elif args.command == 'prepare':
            result = prepare(args)
        else:
            result = check_document(args.manifest, args.document)
    except Exception as exc:
        safe = str(exc) if isinstance(exc, (ValueError, FileNotFoundError)) else '操作未完成；请检查路径、网络与依赖。'
        result = {'error': safe, 'error_type': type(exc).__name__, 'exit_code': 2}
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return int(result.get('exit_code', 0))


if __name__ == '__main__':
    sys.exit(main())
