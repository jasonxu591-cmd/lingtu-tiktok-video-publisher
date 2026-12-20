"""Build from a reviewed public template with no runtime state."""
import argparse
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from zipfile import ZipFile, ZIP_DEFLATED

import dashboard
from panel_demo import demo

ROOT = Path(__file__).resolve().parents[2]
FILES = """
.gitignore
.workflow/Agent规则.md
.workflow/CHANGELOG.md
.workflow/scripts/archive_published.py
.workflow/scripts/assist.py
.workflow/scripts/build_guide.py
.workflow/scripts/content_review.html
.workflow/scripts/content_review.js
.workflow/scripts/content_review.py
.workflow/scripts/dashboard.py
.workflow/scripts/gallery.css
.workflow/scripts/gallery.py
.workflow/scripts/inspect_media.py
.workflow/scripts/intake.py
.workflow/scripts/package_release.py
.workflow/scripts/planning.py
.workflow/scripts/panels.py
.workflow/scripts/panels.js
.workflow/scripts/panels.css
.workflow/scripts/panels.html
.workflow/scripts/panel_demo.py
.workflow/scripts/brief.py
.workflow/tests/test_panels.py
.workflow/scripts/photos.py
.workflow/scripts/music.py
.workflow/scripts/publish_view.py
.workflow/scripts/read_subtitles.swift
.workflow/scripts/rehearsal.py
.workflow/scripts/render_preview.py
.workflow/scripts/review.css
.workflow/scripts/review.js
.workflow/scripts/review_ui.py
.workflow/scripts/stability.py
.workflow/scripts/startup.py
.workflow/tests/test_content_review.py
.workflow/tests/test_experience.py
.workflow/tests/test_gallery.py
.workflow/tests/test_intake.py
.workflow/tests/test_planning.py
.workflow/tests/test_photos_music.py
.workflow/tests/test_release.py
.workflow/tests/test_stability.py
.workflow/tests/test_workflow_tools.py
.workflow/workflow.json
.workflow/任务/.gitkeep
.workflow/使用指南源稿.md
.workflow/对话示例.md
.workflow/工作流说明.md
.workflow/本地工具说明.md
.workflow/模板维护指南.md
.workflow/记录模板/任务说明.md
.workflow/记录模板/执行报告.md
.workflow/记录模板/执行状态.json
.workflow/记录模板/素材清单.json
.workflow/输出与过程隔离.md
.workflow/过程文件/.gitkeep
.workflow/配置/使用指南.json
.workflow/配置/默认偏好.json
.workflow/验收记录.md
AGENTS.md
README.en.md
README.md
docs/images/dashboard-preview.png
docs/images/wechat-qr.png
参考/.gitkeep
待发布/.gitkeep
输出/.gitkeep
""".split()


def package(output):
    meta = json.loads((ROOT / '.workflow/workflow.json').read_text(encoding='utf-8'))
    if any(run.get('run_id') for run in meta['compatibility']['verified_agent_execution']):
        raise ValueError('请使用移除真实执行编号后的公开模板')
    if (ROOT / '.workflow/本次任务.md').exists() or (ROOT / '.workflow/配置/我的发布偏好.json').exists():
        raise ValueError('请使用不含个人设置和任务的公开模板')
    name = f"{meta['name']}_灵途工作流_V{meta['version']}"
    with TemporaryDirectory() as folder:
        page = dashboard.build(Path(folder))
    if '暂无逐条记录' not in page or f'href="{meta["paths"]["user_guide"]}"' not in page:
        raise ValueError('空白管理页或指南链接异常')
    for entry in FILES:
        path = ROOT / entry
        if not path.is_file() or path.resolve() != path:
            raise ValueError(entry)
    output.mkdir(parents=True, exist_ok=True)
    archive = output / f"lingtu-tiktok-video-publisher-V{meta['version']}.zip"
    with ZipFile(archive, 'x', ZIP_DEFLATED) as z:
        for entry in FILES:
            if entry.endswith('/.gitkeep'):
                z.writestr(name + '/' + entry, b'')
            else:
                z.write(ROOT / entry, name + '/' + entry)
        z.writestr(name + '/发布管理.html', page)
        z.writestr(name + '/.workflow/过程文件/模板体验.html',demo())
    return archive


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--output', type=Path, required=True)
    print(package(parser.parse_args().output))
