#!/usr/bin/env python3
"""Build offline user HTML and Agent-readable Markdown from one guide content source."""
import html
import json
from pathlib import Path


def e(value):
    return html.escape(str(value), quote=True)


def build(root):
    workflow = json.loads((root / '.workflow/workflow.json').read_text(encoding='utf-8'))
    content = json.loads((root / '.workflow/配置/使用指南.json').read_text(encoding='utf-8'))
    assets = root / '.workflow/指南资源'
    css = (assets / '样式.css').read_text(encoding='utf-8')
    script = (assets / '交互.js').read_text(encoding='utf-8')
    brand = json.loads((assets / '品牌素材.json').read_text(encoding='utf-8'))
    version, updated = workflow['version'], workflow['updated_at']
    if len(content['scenarios']) != 4:
        raise ValueError('使用指南模板要求4个任务场景')
    for image in brand.values():
        if not image.startswith('data:image/png;base64,'):
            raise ValueError('品牌素材必须是离线PNG，不能加载远程脚本或图片')

    body = ['''<body><a class="skip" href="#start">跳到使用步骤</a>
<header class="header"><div class="wrap header-inner"><a class="brand" href="https://link2.cn" target="_blank" rel="noopener noreferrer">''',
            f'<img src="{e(brand["logo"])}" alt="灵途工作流标志" width="38" height="38"><strong>灵途工作流</strong><small>AI 工作流实战社区</small></a>',
            '<nav class="nav" aria-label="使用指南导航"><a href="#start">开始使用</a><a href="#scenarios">四种场景</a><a href="#delivery">获取结果</a><a href="#contact">联系交流 ↗</a></nav></div></header>',
            f'<main class="wrap"><section class="guide-intro" aria-labelledby="title"><div class="kicker"><span class="eyebrow">工作流使用指南</span><span class="version">V{e(version)}</span><span class="intro-agents">Codex / WorkBuddy</span></div><h1 id="title">{e(content["title"])}</h1><p>{e(content["subtitle"])}</p></section>',
            '<section class="onboarding" id="start" aria-labelledby="start-title"><div class="onboarding-head"><div><span class="eyebrow">START HERE</span><h2 id="start-title">第一次使用，按这三步来。</h2></div><span class="onboarding-badge">从打开目录到开始任务</span></div>',
            f'<div class="onboard-step"><div class="onboard-number">01</div><div class="step-body"><h3>在 Agent 中打开整个工作流目录</h3><p>{e(content["open_instruction"])}</p><p class="step-tip">打开包含 <code class="inline-code">AGENTS.md</code>、<code class="inline-code">{e(content["input_directory"])}</code>、<code class="inline-code">输出</code> 的整个文件夹。目录未成为当前工作区时，补充它的实际路径。</p></div><span class="step-side">同一个项目可在这里反复执行</span></div>',
            f'<div class="onboard-step featured-step"><div class="onboard-number">02</div><div class="step-body"><h3>拖入视频或文件夹，说明发布要求</h3><p>{e(content["setup_intro"])}</p><div class="startup-prompt"><div class="startup-prompt-head"><span>粘贴到 Agent 对话框</span><button type="button" class="copy startup-copy" data-copy="start-prompt">复制示例 ↗</button></div><pre id="start-prompt">{e(content["startup_prompt"])}</pre></div><div class="ready-note"><span class="ready-dot" aria-hidden="true"></span><span><b>下一步：</b>{e(content["readiness"])}</span></div><details class="setup-details"><summary>安装或授权遇到问题？</summary><p>{e(content["setup_note"])} <a href="https://lingtuzaowu.com/cli/install.md" target="_blank" rel="noopener noreferrer">查看官方安装指南 ↗</a></p></details></div></div>',
            f'<div class="onboard-step"><div class="onboard-number">03</div><div class="step-body"><h3>{e(content["task_start_title"])}</h3><p>{e(content["task_start_text"])}</p><div class="step-actions"><a href="#materials">查看素材怎么放 ↓</a><a href="#scenarios" class="scenario-cta">选择场景，复制任务指令 ↗</a></div></div></div></section>',
            f'<section class="section" id="materials" aria-labelledby="materials-title"><div class="section-head"><div><div class="eyebrow">素材准备</div><h2 id="materials-title">{e(content["materials_title"])}</h2></div><p>{e(content["materials_intro"])}</p></div><div class="materials"><div class="directory"><div class="directory-head"><span class="folder" aria-hidden="true"></span> 目录示例</div><pre>{e(content["directory_tree"])}</pre></div><div class="material-copy"><h3>{e(content["materials_heading"])}</h3><ul>',
            ''.join(f'<li>{e(text)}</li>' for text in content['materials_points']),
            f'</ul><div class="roles">{e(content["materials_note"])}</div></div></div></section>',
            f'<section class="section" id="scenarios" aria-labelledby="scenarios-title"><div class="section-head"><div><div class="eyebrow">选择任务场景</div><h2 id="scenarios-title">选一种场景，直接开口。</h2></div><p>{e(content["scenarios_intro"])}</p></div><div class="scenario-box"><div class="tabs" role="tablist" aria-label="任务场景">']
    for index, scene in enumerate(content['scenarios'], 1):
        num = f'{index:02d}'
        selected = 'true' if index == 1 else 'false'
        tab_index = '0' if index == 1 else '-1'
        body.append(f'<button type="button" role="tab" id="tab-{num}" aria-controls="panel-{num}" aria-selected="{selected}" tabindex="{tab_index}"><span>{num}</span>{e(scene["label"])}</button>')
    body.append('</div>')
    for index, scene in enumerate(content['scenarios'], 1):
        num = f'{index:02d}'
        hidden = '' if index == 1 else ' hidden'
        body.append(f'<section role="tabpanel" id="panel-{num}" aria-labelledby="tab-{num}"{hidden}><div class="panel-heading"><div><div class="eyebrow">场景 {num}</div><h3>{e(scene["title"])}</h3><p>{e(scene["description"])}</p></div><span class="small-tag">{e(scene["tag"])}</span></div><div class="prompt-head"><span>发给 Agent 的话</span><button class="copy" type="button" data-copy="prompt-{num}">复制指令 ↗</button></div><pre class="prompt" id="prompt-{num}">{e(scene["prompt"])}</pre><p class="caption">{e(scene["note"])}</p></section>')
    body.append('</div></section>')
    body.append(f'<section class="section" id="process" aria-labelledby="process-title"><div class="section-head"><div><div class="eyebrow">执行流程</div><h2 id="process-title">{e(content["process_title"])}</h2></div><p>{e(content["process_intro"])}</p></div><div class="steps">')
    for index, step in enumerate(content['process'], 1):
        body.append(f'<div class="step"><div class="step-number">{index:02d}</div><div><h3>{e(step["title"])}</h3><p>{e(step["text"])}</p></div></div>')
    body.append('</div></section>')
    body.append(f'<section class="section compact-delivery" id="delivery" aria-labelledby="delivery-title"><div class="section-head"><div><div class="eyebrow">结果与继续执行</div><h2 id="delivery-title">{e(content["delivery_title"])}</h2></div><p>{e(content["delivery_intro"])} <a href="发布管理.html">打开发布管理 ↗</a></p></div><div class="continue-options">')
    for option in content['continue_options']:
        body.append(f'<div><b>{e(option["title"])}</b><p>{e(option["text"])}</p></div>')
    body.append(f'</div><p class="delivery-note">{e(content["delivery_note"])}</p></section><section class="section" aria-labelledby="faq-title"><div class="eyebrow">使用前了解</div><h2 id="faq-title">几个常见问题。</h2><div class="faq">')
    for entry in content['faq']:
        body.append(f'<details><summary>{e(entry["question"])}</summary><p>{e(entry["answer"])}</p></details>')
    body.append(f'</div></section><section class="contact" id="contact" aria-labelledby="contact-title"><div><div class="eyebrow">BUILD WITH LINGTU</div><h2 id="contact-title">有问题，扫码联系。</h2><p>添加灵途工作流客服微信，备注「{e(content["contact_remark"])}」。</p><div class="contact-links"><a href="https://link2.cn" target="_blank" rel="noopener noreferrer">访问灵途工作流 ↗</a><a href="{e(brand["qr"])}" download="灵途工作流客服微信.png">保存二维码 ↓</a></div></div><figure class="qr"><img src="{e(brand["qr"])}" alt="灵途工作流客服微信二维码" width="858" height="862"><figcaption>微信扫码 · 备注「{e(content["contact_remark"])}」</figcaption></figure></section>')
    body.append(f'<footer class="footer"><div>灵途工作流 · AI 工作流实战社区<p class="status-note">V{e(version)} · 更新于 {e(updated)}。{e(content["status"])}</p></div><span>本地使用指南 · 可离线阅读</span></footer></main><div id="toast" class="toast" role="status" aria-live="polite" hidden></div>')
    document = f'<!DOCTYPE html>\n<html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta name="color-scheme" content="light"><title>{e(content["title"])}使用指南 · 灵途工作流</title><style>{css}</style></head>' + '\n'.join(body) + f'\n<script>{script}</script></body></html>'
    (root / '使用指南.html').write_text(document, encoding='utf-8')

    # Agent reads this small generated source instead of inlined base64 HTML.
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
    source.extend(['## 联系与当前状态', '客服微信二维码与灵途工作流标志沿用图文复刻指南的离线素材，见顶层HTML。备注「' + content['contact_remark'] + '」。', content['status'], '版本：' + version + '；更新于 ' + updated + '。'])
    (root / '.workflow/使用指南源稿.md').write_text('\n\n'.join(source) + '\n', encoding='utf-8')
    return root / '使用指南.html'


if __name__ == '__main__':
    print(build(Path(__file__).resolve().parents[2]))
