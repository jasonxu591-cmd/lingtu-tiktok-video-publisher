import shutil
import sys
import tempfile
import unittest
from pathlib import Path

WORKFLOW = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(WORKFLOW / 'scripts'))
import build_guide
import dashboard


class GuideTests(unittest.TestCase):
    def test_online_dashboard_link(self):
        with tempfile.TemporaryDirectory() as folder:
            page = dashboard.build(Path(folder))
            self.assertIn('href="https://link2.cn/t/tiktok-video-publish-workflow#guide"', page)
            self.assertIn('暂无逐条记录', page)

    def test_only_internal_guide_is_generated(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ['workflow.json', '配置/使用指南.json']:
                dest = root / '.workflow' / name
                dest.parent.mkdir(parents=True, exist_ok=True)
                shutil.copyfile(WORKFLOW / name, dest)
            result = build_guide.build(root)
            self.assertEqual(result, root / '.workflow/使用指南源稿.md')
            self.assertIn(dashboard.GUIDE_URL, result.read_text(encoding='utf-8'))
            self.assertEqual(list(root.glob('*.html')), [])

    def test_launch_states(self):
        from startup import inspect_project
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            self.assertIn('复制启动指令', dashboard.build(root))
            self.assertEqual(list(root.iterdir()), [])
            run = root / '.workflow/任务/sample'
            run.mkdir(parents=True)
            state = run/'执行状态.json'
            state.write_text('{"status":"partial","items":[]}', encoding='utf-8')
            (run/'素材清单.json').write_text('{"items":[]}', encoding='utf-8')
            self.assertEqual(inspect_project(root)['pending'], ['sample'])
            self.assertIn('继续上次任务', dashboard.build(root))
            state.write_text('{"status":"completed","items":[]}', encoding='utf-8')
            self.assertNotIn('继续上次任务', dashboard.build(root))
            state.write_text('{', encoding='utf-8')
            self.assertIn('核对异常', dashboard.build(root))
            self.assertEqual(inspect_project(root)['damaged'], ['sample'])
