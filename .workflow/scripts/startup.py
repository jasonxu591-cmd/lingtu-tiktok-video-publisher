"""Read-only local checks for the startup conversation. Never contact a platform."""
import json
from pathlib import Path
import shutil
import sys

from assist import preferences


def inspect_project(root):
    plans = root / '.workflow/配置/我的发布偏好.json'
    default = None
    try:
        overview = preferences(plans, 'overview')
        default = overview['default']
        if default is not None:
            preferences(plans, 'resolve')
        plan_status = 'configured' if default else 'unset'
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        plan_status, default = 'check', None

    runs = root / '.workflow/任务'
    pending, damaged = [], []
    for folder in sorted(runs.iterdir()) if runs.is_dir() else ():
        if folder.name.startswith('.') or not folder.is_dir() or folder.is_symlink():
            continue
        try:
            state = json.loads((folder/'执行状态.json').read_text(encoding='utf-8'))
            if state['status'] not in ('planned','running','waiting_user','partial','failed','completed'):
                raise ValueError
            if state['status'] != 'completed' or state.get('stage') == 'submitting':
                pending.append(folder.name)
        except (OSError, ValueError, KeyError, TypeError):
            damaged.append(folder.name)
    return dict(python_ok=sys.version_info >= (3,9), ffprobe=bool(shutil.which('ffprobe')),
                ffmpeg=bool(shutil.which('ffmpeg')), plan_status=plan_status, default=default,
                pending=pending, damaged=damaged)


if __name__ == '__main__':
    print(json.dumps(inspect_project(Path(__file__).resolve().parents[2]), ensure_ascii=False))
