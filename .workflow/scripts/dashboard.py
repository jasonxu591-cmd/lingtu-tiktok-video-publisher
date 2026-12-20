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
from review_ui import assets, controls, metrics
from inspect_media import annotate_history


def e(value):
    return escape(str(value or '—'), quote=True)


def stamp(value):
    if not value:
        return '未记录'
    return dt.datetime.fromisoformat(value.replace('Z', '+00:00')).astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M')


GUIDE_URL = json.loads((Path(__file__).resolve().parents[1] / 'workflow.json').read_text(encoding='utf-8'))['paths']['user_guide']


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
                    names[item['sha256']] = Path(item['source_path']).name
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
{head}<title>发布管理 · 灵途工作流</title></head><body><main><header>灵途工作流　/　TikTok 视频<a href="{escape(GUIDE_URL, quote=True)}">使用指南 ↗</a></header>
<h1>发布管理</h1><p>本地快照 · 生成于 {generated}（北京时间）</p>
<p class="muted">仅汇总本目录的记录。刷新网页不会查询平台。要获取最新结果，请在对话中说“更新发布结果”。</p>
{metric}{warnings}{library_panel}<h2>视频与任务</h2><p>{scan}</p>
<p class="muted">素材按内容去重，任务按发布记录统计。日期筛选使用查询日期（北京时间）。</p>
{controls(False)}<div id="feed">{''.join(cards) or '<p>暂无逐条记录。将视频或文件夹拖进对话，在对话里说“先检查素材”。</p>'}</div>
<footer>报告包含本地账号与任务信息，请勿公开分享。　<a href="https://app.ailingtu.com/video-center?tab=records">打开灵途发布记录 ↗</a></footer></main>{script}</body></html>'''


if __name__ == '__main__':
    root = Path(__file__).resolve().parents[2]
    out = root/'发布管理.html'
    temp = out.with_suffix('.html.tmp')
    temp.write_text(build(root), encoding='utf-8')
    temp.replace(out)
    print(out)
