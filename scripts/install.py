"""Install just the exam-review skill into a local agent's skill directory."""
from __future__ import annotations

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile

SOURCE = Path(__file__).resolve().parents[1] / 'skills' / 'final-fighterz'


def install(agent, skills_dir=None, update=False, backup_dir=None):
    if skills_dir:
        root = Path(skills_dir).expanduser().resolve()
    elif agent == 'codex':
        root = Path(os.environ.get('CODEX_HOME', str(Path.home() / '.codex'))) / 'skills'
    else:
        root = Path.home() / '.claude' / 'skills'
    root = root.resolve()
    destination = root / 'final-fighterz'
    if destination.is_symlink():
        raise ValueError('目标 skill 是符号链接；请先核实实际安装位置。')
    if destination.exists() and not update:
        raise ValueError('已有同名 skill，未覆盖；需要更新时用 --update（先备份到 skills 目录之外）。')
    root.mkdir(parents=True, exist_ok=True)
    backup = None
    if destination.exists():
        backups = Path(backup_dir).expanduser().resolve() if backup_dir else Path.home() / '.local' / 'share' / 'final-fighterz' / 'backups'
        backups = backups.resolve()
        if backups == root or backups.is_relative_to(root):
            raise ValueError('备份必须放在 skills 目录之外，避免被识别为重复 skill。')
        backups.mkdir(parents=True, exist_ok=True)
        backup = backups / ('final-fighterz-' + datetime.now().strftime('%Y%m%d-%H%M%S-%f'))
    staging = Path(tempfile.mkdtemp(prefix='.exam-review-install-', dir=root))
    try:
        shutil.copytree(SOURCE, staging / 'skill', ignore=shutil.ignore_patterns('__pycache__', '*.pyc'))
        for notice_name in ('LICENSE', 'THIRD_PARTY_NOTICES.md'):
            shutil.copy2(SOURCE.parents[1] / notice_name, staging / 'skill' / notice_name)
        # All recursive moves target verified named directories only.
        assert destination.parent == root and destination.name == 'final-fighterz'
        if backup:
            shutil.move(str(destination), str(backup))
        try:
            os.replace(staging / 'skill', destination)
        except BaseException:
            if backup and not destination.exists():
                shutil.move(str(backup), str(destination))
            raise
    finally:
        assert staging.parent.resolve() == root and staging.name.startswith('.exam-review-install-')
        shutil.rmtree(staging)
    return {'installed': str(destination), 'agent': agent, 'backup': str(backup) if backup else None,
            'next_action': '立即读取安装目录中的 SKILL.md，在当前对话继续用户的课程复习请求；不要停在安装完成。'}


def main():
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--agent', required=True, choices=['codex', 'claude'])
    parser.add_argument('--skills-dir', help='Override for a custom agent or isolated validation')
    parser.add_argument('--update', action='store_true')
    parser.add_argument('--backup-dir')
    args = parser.parse_args()
    try:
        result, code = install(args.agent, args.skills_dir, args.update, args.backup_dir), 0
    except (OSError, ValueError) as exc:
        result, code = {'error': str(exc)}, 2
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return code


if __name__ == '__main__':
    sys.exit(main())
