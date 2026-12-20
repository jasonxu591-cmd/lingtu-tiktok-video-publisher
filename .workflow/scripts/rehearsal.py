"""Offline stability exercise. No publish commands, task arrays or online state."""
import argparse
import datetime as dt
import html
import json
from pathlib import Path
import shutil
import sys
import time
from zoneinfo import ZoneInfo
from photos import albums,item_key,matches as verified
from inspect_media import inspect,annotate_history
from stability import slot_issues,recovery
from publish_view import run_directory,sha256

ROOT=Path(__file__).resolve().parents[2]


def scenarios():
    now=dt.datetime(2030,1,1,tzinfo=dt.timezone.utc)
    a=dict(creator_username='a',timezone='America/New_York',scheduled_at='2030-01-03 11:00')
    b=dict(creator_username='b',timezone='Asia/Shanghai',scheduled_at='2030-01-04 00:00')
    shared=dict(b,creator_username='a')
    clean={'a':[],'b':[]}
    cases=[
        ('不同账号同时发布',[a,b],clean,{}),
        ('同账号跨时区撞期',[a,shared],clean,{0:['同账号同一分钟'],1:['同账号同一分钟']}),
        ('一个账号已有排期',[a,b],dict(clean,a=['2030-01-03T16:00:00Z']),{0:['与已有排期冲突']}),
        ('已有排期查询不全',[a,b],{'a':[]},{1:['已有排期未查全']}),
        ('离定时发布只剩两分钟',[dict(a,timezone='UTC',scheduled_at='2030-01-01 00:02')],clean,{0:['上传余量不足']})]
    for name,rows,active,expected in cases:
        actual=slot_issues(rows,active,now)
        result='排期无冲突' if not actual else '、'.join(sorted({r for issues in actual.values() for r in issues}))
        yield name,result,actual==expected
    for name,row,expected in [
        ('已有任务，另一条上传失败',dict(submission_status='failed_before_submission'),'仅原批次核实后可重试'),
        ('请求断线，没有任务号',dict(submission_status='unknown'),'暂停重发，核对原任务'),
        ('已提交，等待平台',dict(post_id='test',platform_status='WAITING_SUBMIT'),'已提交，只查进度'),
        ('平台返回失败',dict(post_id='test',platform_status='FAILED'),'查失败原因，处理原任务'),
        ('曾显示成功，刷新失败',dict(post_id='test',platform_status='SUCCESS',refresh_error=True),'暂停重发，核对原任务')]:
        action=recovery(row)
        yield name,action,action==expected


def build(folder,runs,photo=False):
    start=time.monotonic()
    source=albums([folder]) if photo else inspect(folder,shutil.which('ffprobe'))
    result=annotate_history(source,runs)
    cards=[]
    matches=0
    for item in result['items']:
        file=Path(item['source_path'])
        try:
            same=item['inspection_status']=='metadata_readable' and verified(item,{
                n:sha256(n) for n in item_key(item) if not Path(n).is_symlink()})
        except (OSError,KeyError):
            same=False
        matches+=int(same)
        status=('文件需复核' if not same else '历史记录不完整' if result['history_errors'] else
                '历史防重拦截' if item['blocked_from_new_batch'] else '重复副本' if item['duplicate_of'] else '待核对发布设置')
        if photo:
            info=str(len(item['originals']))+' 张 · '+(' → '.join(Path(n).name for n in item['originals']) if same else '、'.join(item['errors']))
        else:
            info=f"{item['duration_sec']} 秒 · {item['width']} × {item['height']}" if same else '无法确认文件一致'
        cards.append(f'''<div class="file"><b>{html.escape(item['relative_path'])}</b><span>{info}</span>
        <span>{'两次指纹一致' if same else '未通过复核'}</span><strong>{status}</strong></div>''')
    duration=time.monotonic()-start
    cases=list(scenarios())
    n=sum(ok for _,_,ok in cases)
    rows=''.join(f'<div class="case"><span>{name}</span><b>{action}</b><em>{"通过" if ok else "不符合预期"}</em></div>' for name,action,ok in cases)
    now=dt.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M')
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none';style-src 'unsafe-inline'">
<title>批量发布演练 · 灵途工作流</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f4f6f8;color:#172c39;font:15px/1.55 system-ui,sans-serif}}main{{max-width:1050px;margin:auto;padding:28px}}
header,h2,.metrics{{display:flex;justify-content:space-between;align-items:center;gap:12px;flex-wrap:wrap}}
header{{color:#16665b;font-weight:600}}h1{{margin:22px 0 4px;font-size:30px}}h2{{font-size:18px;margin:24px 0 10px}}small,p,footer{{color:#5e7380;font-size:14px;font-weight:400}}p{{margin:4px 0 16px}}
.metrics{{background:#123e3d;border-radius:15px;padding:17px 26px;color:#d1e8e5}}.metrics div{{flex:1}}.metrics b{{font-size:27px;color:white;display:block}}
section{{border:1px solid #e0e6e9;border-radius:14px;background:white;overflow:hidden}}
.file,.case{{display:grid;gap:12px;align-items:center;padding:12px 18px;border-bottom:1px solid #eff1f2;overflow-wrap:anywhere}}.file{{grid-template-columns:1fr 1.2fr 1fr 1fr}}.case{{grid-template-columns:1fr 1.2fr auto}}
em,strong{{justify-self:end;padding:3px 10px;border-radius:6px;font-size:13px;font-style:normal}}strong{{color:#934c11;background:#fff0db}}em{{background:#e2f5ec;color:#16665b}}footer{{margin-top:16px}}summary{{cursor:pointer;padding:14px 18px;color:#16665b;font-weight:600}}
@media(max-width:670px){{main{{padding:14px}}.file,.case{{grid-template-columns:1fr 1fr;font-size:13px}}.case em{{grid-column:2}}.metrics div{{flex:1 1 40%}}}}
</style></head><body><main><header>灵途工作流　/　TikTok {'图文' if photo else '视频'}<small>{now} · 北京时间</small></header>
<h1>批量发布演练</h1><p>仅检查本地文件与执行记录。没有上传、创建任务或发布。</p>
<div class="metrics"><div>候选{'图文' if photo else '视频'}<b>{len(cards)}</b></div><div>两次指纹一致<b>{matches}</b></div><div>历史拦截<b>{result['history_blocked_count']}</b></div><div>本次提交<b>0</b></div></div>
<h2>原片实测<small>扫描与复核 {duration:.2f} 秒 · 读取异常 {len(result['scan_errors'])}</small></h2>
<section>{''.join(cards) or '没有候选视频'}</section>
<footer>历史拦截只说明不能直接新建任务，不代表平台已发布。未查询线上授权、额度或排期。</footer>
<h2>模拟场景<small>{n} / {len(cases)} 项符合预期 · 不计入真实任务</small></h2>
<section><details open><summary>排期冲突与部分失败处理</summary>{rows}</details></section>
<footer>部分失败时保留已提交项。只有明确发生在提交前的失败才可在核实后重试。状态未知时停止重发。</footer>
</main></body></html>''',dict(files=len(cards),verified=matches,blocked=result['history_blocked_count'],simulations=n,total=len(cases),seconds=round(duration,3))


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--photo',action='store_true')
    parser.add_argument('--run',required=True)
    parser.add_argument('folder',type=Path)
    args=parser.parse_args()
    run=run_directory(ROOT,args.run)
    if not args.folder.is_dir():
        sys.exit('目录不存在')
    page,stats=build(args.folder.resolve(),run.parent,args.photo)
    dest=ROOT/'.workflow/过程文件'/args.run/('V0.7_图文演练' if args.photo else 'V0.5_发布演练')
    dest.mkdir(parents=True,exist_ok=True)
    output=dest/'批量发布演练.html'
    if output.exists():
        output=dest/('批量发布演练_'+str(time.time_ns())+'.html')
    with output.open('x',encoding='utf-8') as stream:
        stream.write(page)
    print(json.dumps(stats,ensure_ascii=False),output)
