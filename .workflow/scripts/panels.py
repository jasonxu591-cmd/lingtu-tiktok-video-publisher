"""Fixed, display-only views. No CLI calls, requests, posting parameters or credentials."""
import argparse
import base64
import datetime as dt
import hashlib
from html import escape
import json
import os
from pathlib import Path
import re
import sys
from urllib.parse import quote, urlsplit
from zoneinfo import ZoneInfo

from gallery import thumbnail
from intake import collect
from inspect_media import annotate_history
from publish_view import run_directory

HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[1]
TITLES = dict(media='素材预览', accounts='账号选择', products='商品选择', music='音乐试听', schedule='排期日历')
PREFIX = dict(media='M', accounts='A', products='P', music='T', schedule='S')
NOTES = dict(media='按清单编号浏览原片和图序。历史拦截及异常项不可直接新发。',
             accounts='按授权、地区或账号名筛选。多账号可平均分配或每号发全部。',
             products='核对账号、商品编号与规格。图片缺失时请按商品信息核实。',
             music='点击播放试听。切换歌曲会暂停上一首，选曲不修改收藏。',
             schedule='按账号和当地日期查看建议。仅供核对，未提交排期。')


def text(value):
    s=str(value or '').strip()
    if re.search(r'(?i)https?://|bearer\s|x-amz-|[?&](token|sig|signature)=',s):
        return '已隐藏链接或敏感字段'
    return s[:250]


def safe_remote(raw, audio=False):
    if isinstance(raw,dict):
        raw=raw.get('urlList') or raw.get('url')
    if isinstance(raw,list):
        return next((url for u in raw if (url:=safe_remote(u,audio))), '')
    if not isinstance(raw,str) or not re.fullmatch(r'https://[a-zA-Z0-9.-]+/[A-Za-z0-9._~/-]+',raw):
        return ''
    parsed=urlsplit(raw)
    host=parsed.hostname or ''
    if not host.endswith(('.tiktokcdn-us.com','.tiktokcdn.com','.tiktok.com','.tiktokcdn-eu.com','.ibytedtos.com','.byteimg.com')):
        return ''
    if audio and not parsed.path.startswith(('/obj/','/music/')):
        return ''
    if re.search(r'(?i)(token|signature|expires|auth)[=_/-]',parsed.path):
        return ''
    return raw


def local(path,out):
    p=Path(path)
    if not p.is_absolute() or p.resolve()!=p or not p.is_file():
        return ''
    return quote(os.path.relpath(p,out.parent).replace(os.sep,'/'),safe='/')


def unpack(data):
    if not isinstance(data,dict):
        raise ValueError('缺少查询结果')
    for _ in range(3):
        if data.get('ok') is False or data.get('code') not in (None,0,'0',200,'200') or data.get('error'):
            raise ValueError('查询未成功，不使用旧数据')
        if not isinstance(data.get('data'),dict):
            break
        data=data['data']
    return data


def card(title,group,detail='',status='',blocked=False,**extra):
    return dict(title=text(title),group=text(group),detail=text(detail),status=text(status),blocked=blocked,**extra)


def media_cards(data,out):
    for item in data['items']:
        photo=item.get('media_type')=='photo'
        paths=[v['source_path'] for v in item.get('images',[])] if photo else [item['source_path']]
        links=[local(n,out) for n in paths]
        title=item.get('relative_path') or Path(item['source_path']).name
        status=('历史拦截' if item.get('blocked_from_new_batch') else '重复副本' if item.get('duplicate_of')
                else '读取异常' if not links or not all(links) or item.get('inspection_status')!='metadata_readable'
                else '可核对')
        detail=(str(len(links))+' 张 · '+ ' → '.join(Path(x).name for x in item.get('originals',[])) if photo
                else f"{item.get('duration_sec') or '—'} 秒 · {item.get('width') or '—'} × {item.get('height') or '—'}")
        if item.get('errors'):
            detail='、'.join(map(str,item['errors']))
        if photo:
            images=[thumbnail(n,out) if Path(n).suffix.lower()=='.heic' and u else u for n,u in zip(paths,links)]
            yield card(title,'图文',detail,status,status!='可核对',ref=item.get('sha256'),images=images,links=links)
        else:
            yield card(title,'视频',detail,status,status!='可核对',ref=item.get('sha256'),video=links[0])


def rows(kind,data,account='',photo=False,platform='tiktok_shop'):
    data=unpack(data)
    if kind=='schedule':
        if not isinstance(data.get('accounts'),dict):
            raise ValueError('需要 arrange 的完整建议')
        for name,values in data['accounts'].items():
            if len(values['numbers'])!=len(values['times']):
                raise ValueError('排期编号与时间不符')
            for number,iso in zip(values['numbers'],values['times']):
                stamp=dt.datetime.fromisoformat(iso)
                if not stamp.tzinfo:
                    raise ValueError('排期缺少时区偏移')
                yield card(stamp.strftime('%Y-%m-%d %H:%M')+f' · 素材 #{number}',name,
                           'UTC'+iso[-6:]+' · 北京 '+stamp.astimezone(ZoneInfo('Asia/Shanghai')).strftime('%m-%d %H:%M'),
                           '建议',day=stamp.date().isoformat())
            for n in values['remaining']:
                yield card(f'素材 #{n}',name,'范围内没有空位','未排',True)
        for n,why in data.get('review',[]):
            yield card(f'素材 #{n}','待核对',why,'待核对',True)
        return
    keys={'accounts':['creators'],'products':['products','list'],'music':['music','list']}[kind]
    records=next((data[k] for k in keys if isinstance(data.get(k),list)),None)
    if records is None:
        raise ValueError('未识别返回结构，请检查当前 CLI schema')
    if kind!='accounts' and not account:
        raise ValueError('需要标明查询账号')
    for r in records:
        if kind=='accounts':
            name=r.get('username')
            if not name:
                raise ValueError('账号缺少用户名')
            valid=r.get('valid') is True
            paused='暂停' in str(r.get('tagNames',[])) or r.get('paused') is True
            allowed=r.get('canPublishPhoto') is True
            shop=platform=='tiktok_shop'
            status=('授权未核实' if not valid else '暂停' if paused else '缺图文权限' if shop and photo and not allowed else '授权有效')
            region=r.get('selectionRegion') or r.get('oauthRegion') or '地区未返回'
            yield card('@'+name,region,('带货 · '+('图文可用' if allowed else '图文权限未核实')) if shop else '不带货 · Business',
                       status,status!='授权有效',ref=name)
        elif kind=='products':
            pid=str(r.get('id') or r.get('productId') or '')
            price=r.get('price') or {}
            price=' '.join(str(price.get(k,'')) for k in ('currency','amount')).strip() if isinstance(price,dict) else str(price)
            image=safe_remote(r.get('images') or r.get('imageUrl'))
            title=r.get('title') or r.get('productName')
            ok=bool(pid and title)
            yield card(title or '商品名缺失',account,' · '.join(filter(None,[price,text(r.get('spec') or r.get('skuName')),pid])),
                       '候选' if ok else '资料不全',not ok,images=[image] if image else [],ref=pid)
        else:
            ident=r.get('musicSoundId') if platform=='tiktok_business' else r.get('id') or r.get('musicId')
            title=r.get('title') or r.get('musicSoundName')
            url=safe_remote(r.get('playUrl') or r.get('previewUrl'),True)
            seconds=str(r.get('duration') or r.get('durationSec') or '')
            duration=f'{int(seconds)//60}:{int(seconds)%60:02}' if seconds.isdigit() and len(seconds)<8 else '时长未知'
            yield card(title or '歌名缺失',account,text(r.get('author') or r.get('musicSoundArtist') or '作者未知')+' · '+duration,
                       '缺少曲目编号' if not ident else '可试听' if url else '无安全试听链接',
                       not (ident and title),audio=url,ref=str(ident or ''))


def markup(kind,c,i):
    code=PREFIX[kind]+str(i)
    e=escape
    parts=[]
    if c.get('video'):
        parts.append(f'<video controls playsinline preload="none" src="{e(c["video"])}"></video>')
    if c.get('audio'):
        u=e(c['audio'])
        parts.append(f'<audio controls preload="none" src="{u}"></audio><a href="{u}" target="_blank" rel="noreferrer">打开试听 ↗</a>')
    if c.get('images'):
        pics=[]
        for j,url in enumerate(c['images']):
            link=c.get('links',c['images'])[j]
            img=f'<img loading="lazy" src="{e(url)}" alt="第 {j+1} 张">' if url else '预览不可用'
            if link and link.startswith('data:'):
                pics.append('<span>'+img+'</span>')
                continue
            pics.append(f'<a href="{e(link)}" target="_blank" rel="noreferrer">{img}</a>' if link else '<span>文件不可访问</span>')
        parts.append('<div class="slides">'+''.join(pics)+'</div>')
        if len(pics)>1:
            parts.append(f'<div class="arrows"><button data-step="-1">上一张</button><small>1 / {len(pics)}</small><button data-step="1">下一张</button></div>')
    action='' if c['blocked'] or kind=='schedule' else '<button class="pick" aria-pressed="false">选择</button>'
    status='warn' if c['blocked'] else 'good'
    return f'''<article data-code="{code}" data-group="{e(c['group'])}" data-day="{e(c.get('day',''))}" data-state="{e(c['status'])}">
<div class="row"><small>{code} · {e(c['group'])}</small><span class="{status}">{e(c['status'])}</span></div>
<h3>{e(c['title'])}</h3><p>{e(c['detail'])}</p>{''.join(parts)}{action}</article>'''


def panel(kind,cards,more=False):
    cards=list(cards)
    identity=[(x['group'],x.get('ref'),x['title'],x['status'],x['detail']) for x in cards]
    token=hashlib.sha256(json.dumps([kind,identity],ensure_ascii=False).encode()).hexdigest()[:10]
    notes=NOTES[kind]+(' 当前仅部分结果，请继续查完。' if more else '')
    controls=''
    if kind=='accounts':
        controls='<select class="distribution" aria-label="分配方式"><option value="">分配方式未指定</option><option>平均分配</option><option>每号发全部</option></select>'
    if kind=='schedule':
        cards.sort(key=lambda x:(x.get('day','9999'),x['title'],x['group']))
        controls='<div class="days"></div>'
    tools='' if kind=='schedule' else '<aside><output>尚未选择</output><button class="reset">清空</button><button class="copy">复制选择</button></aside>'
    body=''.join(markup(kind,c,i) for i,c in enumerate(cards,1))
    section=f'''<section data-kind="{kind}" data-key="{token}"><h2>{TITLES[kind]} <small>共 {len(cards)} 项</small></h2>
<p>{notes}</p><div class="tools"><input type="search" placeholder="搜索名称、编号或关键词" aria-label="搜索"><select class="group" aria-label="分组"><option value="">全部分组</option></select><select class="state" aria-label="状态"><option value="">全部状态</option></select>{controls}</div>
<div class="cards">{body}</div><div class="pager"><button class="back">上一页</button><small></small><button class="forward">下一页</button></div>{tools}</section>'''
    return section,dict(view=kind,ref=token,count=len(cards),blocked=sum(x['blocked'] for x in cards),partial=more)


def document(sections,demo=False):
    template=(HERE/'panels.html').read_text()
    style=(HERE/'panels.css').read_text()
    script=(HERE/'panels.js').read_text()
    digest=base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    nav=''.join(f'<button>{TITLES[k]}</button>' for k,_ in sections) if len(sections)>1 else ''
    return (template.replace('@@STYLE@@',style).replace('@@HASH@@',digest).replace('@@SCRIPT@@',script)
            .replace('@@NAV@@',nav).replace('@@MODE@@','演示数据 · 不会发布' if demo else '只读候选 · 不会发布')
            .replace('@@TIME@@',dt.datetime.now(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M 北京时间'))
            .replace('@@BODY@@',''.join(v for _,v in sections)))


def save(root,folder,name,html):
    base=root/'.workflow/过程文件'/folder
    if base.resolve()!=base:
        raise ValueError('过程目录不可用')
    base.mkdir(parents=True,exist_ok=True)
    dest=base/(name+'_'+dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.html')
    with dest.open('x',encoding='utf-8') as f:
        f.write(html)
    return dest


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('kind',choices=[*TITLES,'demo'])
    p.add_argument('--run')
    p.add_argument('--account',default='')
    p.add_argument('--photo',action='store_true')
    p.add_argument('--platform',choices=['tiktok_business','tiktok_shop'],default='tiktok_shop')
    p.add_argument('--paths',nargs='+')
    p.add_argument('--choose',help='重新查询后用页面摘要和原编号核对，例如 abc1234567:T2,T4')
    args=p.parse_args()
    folder=run_directory(ROOT,args.run).name if args.run else '临时查看'
    kind=args.kind
    if kind=='demo':
        from panel_demo import demo
        from intake import atomic_write
        out=ROOT/'.workflow/过程文件/模板体验.html'
        if out.resolve()!=out:
            raise ValueError('目录异常')
        out.parent.mkdir(parents=True,exist_ok=True)
        atomic_write(out,demo())
        print(json.dumps({'html':str(out)},ensure_ascii=False))
        return
    more=False
    if kind=='media':
        if args.paths:
            data=collect(ROOT,args.paths,photo=args.photo)
        elif args.run:
            run=run_directory(ROOT,args.run)
            data=json.loads((run/'素材清单.json').read_text())
            annotate_history(data,run.parent,current_scan=run)
        else:
            raise ValueError('请指定本次路径或执行编号')
        cards=list(media_cards(data,ROOT/'.workflow/过程文件'/folder/'page.html'))
    else:
        payload=json.load(sys.stdin)
        pages=payload if isinstance(payload,list) else [dict(account=args.account,response=payload)]
        cards=[]
        if not pages:
            raise ValueError('未识别返回结构')
        for page in pages:
            data=unpack(page['response'])
            records=list(rows(kind,data,page.get('account',args.account),args.photo,args.platform))
            cards.extend(records)
            total=data.get('totalCount',data.get('total'))
            more=more or bool(data.get('hasMore') or data.get('nextPageToken') or (total is not None and int(total)>len(records)))
    section,result=panel(kind,cards,more)
    if kind=='music':
        result['playable_links']=sum(bool(c.get('audio')) for c in cards)
    if args.choose:
        ref,_,codes=args.choose.strip().partition(':')
        codes=codes.split()[0] if codes.strip() else ''
        if ref!=result['ref'] or kind=='schedule':
            raise ValueError('候选或顺序已变，请重新查看')
        chosen=[]
        for code in codes.split(','):
            if len(code)>10 or not re.fullmatch(PREFIX[kind]+'[1-9][0-9]*',code) or int(code[1:])>len(cards):
                raise ValueError('编号越界')
            c=cards[int(code[1:])-1]
            if c['blocked']:
                raise ValueError('选择包含不可用项')
            chosen.append({k:text(c.get(k)) for k in ('title','group','ref')})
        result['selected']=chosen
    else:
        dest=save(ROOT,folder,TITLES[kind],document([(kind,section)]))
        result['html']=str(dest)
    if kind=='schedule':
        result['accounts']=len({c['group'] for c in cards if not c['blocked']})
        dates=sorted(c['day'] for c in cards if c.get('day'))
        result['dates']=[dates[0],dates[-1]] if dates else []
    if kind=='media':
        result.update(skipped=len(data.get('skipped',[])),errors=len(data.get('scan_errors',[])))
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,OSError,AttributeError,TypeError,IndexError) as exc:
        sys.exit('未生成候选，请检查输入、返回结构、编号或目录。'+(str(exc) if type(exc) is ValueError and str(exc).startswith(('候选','编号','选择包含','请指定','需要','查询未','未识别')) else ''))
