"""Build the internal Agent guide from workflow configuration."""
import json
from pathlib import Path


def build(root):
    workflow = json.loads((root / '.workflow/workflow.json').read_text(encoding='utf-8'))
    content = json.loads((root / '.workflow/配置/使用指南.json').read_text(encoding='utf-8'))
    version, updated = workflow['version'], workflow['updated_at']
    guide_url = workflow['paths']['user_guide']
    source = [f'# {content["title"]} · V{version}',
              '> 本文件由 .workflow/scripts/build_guide.py 生成；修改 .workflow/配置/使用指南.json 后重新生成，勿单独编辑。',
              content['subtitle'], '## 1. 开启工作流', content['open_instruction'], content['setup_intro'],
              '```text\n' + content['startup_prompt'] + '\n```', content['readiness'], content['setup_note'],
              '## 2. 拖入素材', content['task_start_text'], content['materials_intro'],
              '```text\n' + content['directory_tree'] + '\n```', *content['materials_points'], content['materials_note'],
              '## 3. 选择任务场景', content['scenarios_intro']]
    for scene in content['scenarios']:
        source.extend(['### ' + scene['label'], scene['description'], '```text\n' + scene['prompt'] + '\n```', scene['note']])
    source.extend(['## 4. 执行流程', content['process_intro']])
    source.extend(f'{i}. {step["title"]}：{step["text"]}' for i, step in enumerate(content['process'], 1))
    source.extend(['## 5. 结果与继续执行', content['delivery_intro']])
    source.extend('- ' + option['title'] + '：' + option['text'] for option in content['continue_options'])
    source.extend([content['delivery_note'], '## 常见问题'])
    source.extend('### ' + entry['question'] + '\n\n' + entry['answer'] for entry in content['faq'])
    source.extend(['## 联系与当前状态', '[查看在线使用指南](' + guide_url + ')。备注「' + content['contact_remark'] + '」。', content['status'], '版本：' + version + '；更新于 ' + updated + '。'])
    (root / '.workflow/使用指南源稿.md').write_text('\n\n'.join(source) + '\n', encoding='utf-8')
    return root / '.workflow/使用指南源稿.md'


if __name__ == '__main__':
    print(build(Path(__file__).resolve().parents[2]))
