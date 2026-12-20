"""Read-only local dashboard built from workflow summaries, never raw CLI output."""
import datetime as dt
from collections import Counter
from html import escape
import json
from pathlib import Path
from urllib.parse import quote
from zoneinfo import ZoneInfo

from publish_view import display_status
from stability import recovery
from startup import inspect_project
from review_ui import assets, controls, metrics
from inspect_media import annotate_history


def e(value):
    return escape(str(value or '—'), quote=True)


def stamp(value):
    if not value:
        return '未记录'
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M')


GUIDE_URL = json.loads((Path(__file__).resolve().parents[1] / 'workflow.json').read_text(encoding='utf-8'))['paths']['user_guide']



def launch_panel(root, has_history, exceptions):
    info = inspect_project(root)
    fresh = not has_history and not info['pending'] and not info['damaged'] and info['plan_status'] == 'unset'
    if fresh:
        title = '开始第一次发布'
        detail = '用 Codex 桌面版或 WorkBuddy 打开包含本页的整个文件夹，在项目对话里发送「启动」。'
        path = '<ol><li>打开项目文件夹</li><li>发送「启动」，按提示授权</li><li>拖入视频或图片文件夹</li></ol>'
        actions = [('复制启动指令', '启动'), ('只体验，不发布', '请用演练模式带我体验发布流程，不上传、不提交、不保存业务设置。')]
    else:
        title = '欢迎回来'
        plan = {'check':'发布偏好需要核对', 'configured':'默认方案 · '+e(info['default']), 'unset':'未设置默认方案，仍可直接发布'}[info['plan_status']]
        detail = plan + '。把新素材拖进原项目对话，核对完整预览后再确认。'
        path = ''
        actions = [('发布新作品', '只处理这次拖入的新素材，先检查重复和历史记录，再给我完整预览，暂不提交。')]
        if info['pending']:
            path += f'<p>本地有 {len(info["pending"])} 次执行尚未完成，继续前请先核对原任务。</p>'
            actions.append(('继续上次任务', '请核对未完成的原任务和当前进度。有多次执行时先让我选择，不提交、不重发。'))
        if exceptions or info['damaged']:
            actions.append(('核对异常', '先核对失败、待核实和记录不全的原任务，列出处理建议，不重试或重发。'))
        actions.extend([('刷新发布结果', '更新发布结果，查询原批次并重建发布管理页，不重新提交。'),
                        ('检查环境与账号', '启动')])
    actions.append(('设置发布方案', '帮我设置默认发布方案。先展示已有设置和需要补充的选项，等我确认再保存。'))
    for label,prompt in [('预览素材','只检查我这次指定的素材，生成素材预览，不入库。'),('查看账号','只读查看带货账号和图文权限，生成账号选择页。'),('挑选商品','按我指定的账号查看商品候选，不添加橱窗。'),('音乐试听','查询我指定的账号和风格，生成音乐试听页，不收藏、不发布。'),('预览排期','核对本批账号的排期，用日历展示建议，不提交。')]:
        actions.append((label,prompt))
    buttons = ''.join(f'<button type="button" data-prompt="{e(prompt)}">{label}</button>' for label,prompt in actions)
    return f'''<section class="launch"><h2>{title}</h2><p>{detail}</p>{path}
<div>{buttons}</div><a href=".workflow/过程文件/模板体验.html">打开五项离线演示 ↗</a>
<p id="copy-status" role="status">按钮只复制指令。请在项目对话中发送，网页不会上传或发布。</p>
<textarea id="copy-text" rows="3" aria-label="待发送的指令" readonly hidden></textarea></section>'''


HOME_STYLE = """<style>
.launch{background:white;border:1px solid #dee5ec;border-radius:16px;padding:clamp(16px,3vw,28px);margin:18px 0;overflow-wrap:anywhere}
.launch h2{margin:0 0 8px}.launch ol,.launch div{display:flex;gap:10px;flex-wrap:wrap;margin:18px 0 12px;padding:0}
.launch li{list-style-position:inside;background:#f4f6fa;flex:1 1 215px;padding:12px;border-radius:10px}
.launch li::marker{color:#176d62;font-weight:bold}
.launch button{min-height:44px;padding:8px 16px;border-radius:10px}
.launch button:first-child{background:#176d62;color:white;border-color:#176d62}
.launch button:first-child:hover{background:#153c44}
.launch textarea{width:100%;font:inherit;border-radius:8px;padding:8px;border:1px solid #dee5ec}
#copy-status{font-size:13px;color:#556881}
</style>"""


def build(root):
    runs = root / '.workflow/任务'
    results, notices, names, scans = {}, [], {}, []
    for folder in sorted(runs.iterdir()) if runs.is_dir() else ():
        if not folder.is_dir() or folder.name.startswith('.') or folder.is_symlink():
            continue
        try:
            state = json.loads((folder/'执行状态.json').read_text(encoding='utf-8'))
            manifest = json.loads((folder/'素材清单.json').read_text(encoding='utf-8'))
            if not isinstance(manifest.get('items'), list) or not isinstance(state.get('items'), list):
                raise ValueError
            for item in manifest['items']:
                if item.get('sha256'):
                    names[item['sha256']] = ('图文 '+str(len(item['images']))+' 张 · '+Path(item['relative_path']).parent.name if item.get('images') else Path(item['source_path']).name)
            report_time = stamp(manifest.get('scanned_at') or state.get('created_at'))
            scans.append((report_time,folder,manifest))
            for i, item in enumerate(state['items']):
                if not isinstance(item, dict):
                    raise ValueError
                key = str(item['post_id']) if item.get('post_id') else (folder.name, i)
                when = stamp(item.get('queried_at'))
                if key not in results or (when!='未记录' and (results[key][0]=='未记录' or when>=results[key][0])):
                    results[key] = (when, folder.name, item)
            if not state['items'] and (state.get('cli',{}).get('batch_ids') or state.get('stage')=='submitting'):
                notices.append(folder.name + ' 缺少逐条结果，请先核对原批次。')
        except (OSError,ValueError,KeyError,AttributeError,TypeError):
            notices.append(folder.name+' 记录不完整，请先核实。')
    cards, counts = [], Counter()
    for when, run, row in sorted(results.values(),key=lambda r:r[0],reverse=True):
        status = display_status(row)
        counts[status] += 1
        account = row.get('creator_username')
        name = names.get(row.get('source_sha256'), '未关联素材')
        report = Path('输出')/run/'发布结果.md'
        link = f'<a href="{quote(report.as_posix())}">查看报告</a>' if (root/report).is_file() else ''
        tip = recovery(row)
        badge = 'warning' if status=='待核实' or '失败' in status else 'label'
        cards.append(f'''<article data-account="{e(account)}" data-day="{e(when[:10])}" data-flags="{status}"><div class="record">
<div><strong>{e(name)}</strong>@{e(account)}</div><div><span class="{badge}">{status}</span><p>{tip}</p></div>
<div>查询于 {e(when)}<br><small>任务 {e(row.get('post_id'))}</small></div>
<div>{e(run)}<br>{link}</div></div></article>''')
    library_panel = ''
    scan = '暂无素材检查记录'
    if scans:
        _, folder, manifest = max(scans, key=lambda scan:(scan[0] if scan[0]!='未记录' else '',scan[1].name))
        info = annotate_history(manifest,runs,current_scan=folder)['review_summary']
        scan = f'最近一次素材检查 · {e(folder.name)}'
        stats=manifest.get('intake')
        if stats:
            files=[]
            for item in manifest['items']:
                ref=item.get('library_relative')
                if not ref or item.get('duplicate_of'):
                    continue
                file=root/'素材库'/ref
                link='副本不可用'
                if file.is_file() and not file.is_symlink() and file.resolve().is_relative_to((root/'素材库').resolve()):
                    link=f'<a href="{quote(file.relative_to(root).as_posix())}">打开副本 ↗</a>'
                if item.get('images'):
                    links=[]
                    for i,im in enumerate(item['images'],1):
                        f=Path(im['source_path'])
                        if f.is_file() and f.resolve()==f and f.is_relative_to(root/'素材库'):
                            links.append(f'<a href="{quote(f.relative_to(root).as_posix())}">图 {i}</a>')
                    link='　'.join(links) if len(links)==len(item['images']) else '图文副本不完整'
                tag='历史拦截' if item.get('blocked_from_new_batch') else '已入库'
                files.append(f'<p>{e(item["relative_path"])}　·　{tag}　·　{link}</p>')
            library_panel=(f'<h2>最近入库</h2><p class="muted">{e(folder.name)}　·　导入时的本地记录，不代表平台成功</p>'
                           f'<p>新复制 {stats["copied"]}　·　复用 {stats["reused"]}　·　批内重复 {stats["duplicates"]}　·　历史拦截 {stats["history_blocked"]}</p>'
                           +'<details open><summary>查看素材库副本</summary>'+''.join(files)+'</details>')
        if notices or manifest['history_errors']:
            scan += ' · 历史不完整，暂停新增判断'
        else:
            scan += (f' · 新候选 {info["new_candidates"]} · 检查过未提交 {info["seen_unsubmitted"]}'
                     f' · 需核对历史 {info["history_review"]} · 异常或未验证 {info["unverified_or_bad"]}')
        for item in manifest['items']:
            if item.get('blocked_from_new_batch') or item.get('duplicate_of') or notices:
                continue
            tag = '素材异常' if item.get('inspection_status')!='metadata_readable' else ('检查过未提交' if item['history'] else '新候选')
            cards.append(f'<article data-account="" data-day="" data-flags="{tag}"><strong>{e(Path(item.get("source_path","")).name)}</strong><span>{tag} · 仅限上次检查范围</span></article>')
    audio=[]
    for song in sorted((root/'素材库/音乐').glob('*/*')):
        if song.is_file() and song.resolve()==song and not song.is_symlink():
            url=quote(song.relative_to(root).as_posix())
            audio.append(f'<p>{e(song.name)}　<audio controls preload="none" src="{url}"></audio>　<a href="{url}">打开音频</a></p>')
    if audio:
        library_panel+='<h2>本地音乐</h2><details><summary>试听 '+str(len(audio))+' 首 · 仅供视频混音</summary>'+''.join(audio)+'</details>'
    metric = metrics([('已记录任务',len(results)),('等待发布',counts['等待发布']),('处理中及预审通过',counts['处理中']+counts['预审通过']),
                      ('已发布',counts['已发布']),('失败',sum(n for k,n in counts.items() if '失败' in k)),('待核实',counts['待核实'])])
    head, script = assets()
    warnings = ''.join(f'<p class="warning">{e(n)}</p>' for n in notices)
    if counts['待核实']:
        warnings += '<p class="warning">有任务缺少可靠结果。请在对话中说“核对待核实的原任务”，查明前请勿重复提交。</p>'
    if results:
        actions=Counter(recovery(row) for _,_,row in results.values())
        warnings += '<details><summary>按处理方式汇总</summary>'+''.join(f'<p>{e(action)} · {count} 条</p>' for action,count in actions.items())+'</details>'
    generated = stamp(dt.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat())
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
{head}{HOME_STYLE}<title>发布管理 · 灵途工作流</title></head><body><main><header>灵途工作流　/　TikTok 视频与图文<a href="{escape(GUIDE_URL, quote=True)}">使用指南 ↗</a></header>
<h1>发布管理</h1>
{launch_panel(root, bool(scans or notices or results), bool(notices or counts['待核实'] or any('失败' in k for k in counts)))}
<p>本地快照 · 生成于 {generated}（北京时间）</p>
<p class="muted">仅汇总本目录的记录。刷新网页不会查询平台。要获取最新结果，请在对话中说“更新发布结果”。</p>
{metric}{warnings}{library_panel}<h2>作品与任务</h2><p>{scan}</p>
<p class="muted">素材按内容去重，任务按发布记录统计。日期筛选使用查询日期（北京时间）。</p>
{controls(False)}<div id="feed">{''.join(cards) or '<p>暂无逐条记录。将视频、图片或文件夹拖进对话，在对话里说“先检查素材”。</p>'}</div>
<footer>报告包含本地账号与任务信息，请勿公开分享。　<a href="https://app.ailingtu.com/video-center?tab=records">打开灵途发布记录 ↗</a></footer></main>{script}</body></html>'''


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    out = root/'发布管理.html'
    temp = out.with_suffix('.html.tmp')
    temp.write_text(build(root), encoding='utf-8')
    temp.replace(out)
    print(out)
