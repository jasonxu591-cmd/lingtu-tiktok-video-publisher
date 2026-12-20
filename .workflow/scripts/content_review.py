"""Local evidence collection and advisory display only. No publishing integration."""
import argparse
import html
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
from urllib.parse import quote
from publish_view import sha256,run_directory

ROOT=Path(__file__).resolve().parents[2]


def extract(args):
    return subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',*args],
                          check=True,capture_output=True,timeout=120).stdout


def observations(files):
    swift=Path(__file__).with_name('read_subtitles.swift')
    if sys.platform=='darwin' and shutil.which('swift'):
        try:
            result=subprocess.run(['swift',str(swift),*map(str,files)],capture_output=True,
                                  check=True,timeout=120,text=True)
            lines=[json.loads(line) for line in result.stdout.splitlines()]
            if len(lines)==len(files):
                return lines
        except (ValueError,subprocess.SubprocessError,OSError):
            pass
    return [None]*len(files)


def distance(a,b):
    if not a or len(a)!=len(b):
        return None
    return sum(abs(x-y) for x,y in zip(a,b))/len(a)


def analyze(path,folder):
    if not path.is_file() or path.is_symlink():
        raise ValueError('只接受已检查的本地视频')
    fingerprint=sha256(path)
    meta=json.loads(subprocess.check_output(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
        '-show_entries','format=duration:stream=codec_type,width,height','-of','json',str(path)],timeout=30))
    duration=float(meta['format']['duration'])
    stream=next(x for x in meta['streams'] if x['codec_type']=='video')
    audio=any(x['codec_type']=='audio' for x in meta['streams'])
    times=sorted(set(round(duration*(i+0.5)/min(12,max(1,round(duration))),3)
                     for i in range(min(12,max(1,round(duration))))))
    frames=[]
    for sec in times:
        dest=folder/(fingerprint[:16]+'_'+str(round(sec*1000))+'.jpg')
        if dest.is_symlink():
            raise ValueError('拒绝写入符号链接')
        if not dest.exists():
            data=extract(['-ss',str(sec),'-i',str(path),'-frames:v','1','-vf','scale=min(640\\,iw):-2',
                          '-q:v','2','-f','image2pipe','-vcodec','mjpeg','pipe:1'])
            if not data:
                continue
            with dest.open('xb') as f:
                f.write(data)
        frames.append((sec,dest))
    if not frames:
        raise ValueError('无可用画面')
    texts=[None]*len(frames)
    if sha256(path)!=fingerprint:
        raise ValueError('分析时素材已变化')
    return dict(file=path.name,sha256=fingerprint,seconds=duration,audio=audio,width=stream['width'],
                height=stream['height'],samples=[dict(second=t,image=f.name,ocr=o)
                for (t,f),o in zip(frames,texts)])


def compare(scans,folder):
    # Aligned frame differences are a review cue only. Never used for deduplication.
    seen=[]
    for scan in scans:
        pixels=[]
        for sample in scan['samples']:
            pixels.append(extract(['-i',str(folder/sample['image']),'-vf','scale=16:16,format=gray',
                                   '-frames:v','1','-f','rawvideo','pipe:1']))
        scan['similar']=[]
        for other,frames in seen:
            if abs(other['seconds']-scan['seconds'])>0.5 or len(frames)!=len(pixels):
                continue
            diffs=[distance(a,b) for a,b in zip(frames,pixels)]
            close=sum(d is not None and d<=18 for d in diffs)
            if close>=max(3,len(frames)*0.7):
                for src,dst in ((scan,other),(other,scan)):
                    src['similar'].append(dict(file=dst['file'],close=close,total=len(frames)))
        seen.append((scan,pixels))


def e(value):
    return html.escape(str(value),quote=True)


def link(path,folder):
    return quote(Path(os.path.relpath(path,folder)).as_posix(),safe='/')


def render(scans,files,folder,data):
    from base64 import b64encode
    from hashlib import sha256 as digest
    import re
    cards=[]
    for idx,(scan,path) in enumerate(zip(scans,files),1):
        if path.is_symlink() or sha256(path)!=scan['sha256'] or path.name!=scan['file']:
            raise ValueError('素材已变更，请重新分析')
        note=data['notes'][scan['sha256']]
        samples=scan['samples']
        picks=[]
        for n in note['covers']:
            sample=samples[n]
            key=sample['image']
            if not re.fullmatch(r'[a-f0-9]{16}_\d+\.jpg',key) or not key.startswith(scan['sha256'][:16]) or (folder/key).is_symlink() or not (folder/key).is_file():
                raise ValueError('缩略图无效')
            t=float(sample['second'])
            label='推荐' if not picks else '备选'
            picks.append(f'<button data-at="{t}"><img loading="lazy" alt="{label}画面" src="{key}">{label} · {t:.2f} 秒</button>')
        poster=samples[note['covers'][0]]['image']
        url=e(link(path,folder))
        sections=[]
        for title,k in [('审看建议','advice'),('画面与商品线索','visual'),('口播与字幕','speech'),('声音处理','sound')]:
            sections.append(f'<h3>{title}</h3><p>{e(note[k])}</p>')
        listen=float(note['listen'])
        if not 0<=listen<scan['seconds']:
            raise ValueError('试听位置无效')
        css='warn' if note.get('hold') else ''
        cards.append(f'''<article class="{css}"><div class="row"><h2><span class="num">{idx:02}</span>{e(path.name)}</h2><mark>{e(note['status'])}</mark></div>
<div class="content"><div><video preload="metadata" controls playsinline poster="{poster}" src="{url}"></video>
<div class="bar">{scan['seconds']:.1f} 秒 · {int(scan['width'])} × {int(scan['height'])}<a href="{url}">打开原片 ↗</a></div></div>
<section>{''.join(sections)}<div class="picks"><button class="listen" data-at="{listen}">▶ 从 {listen:g} 秒听原声</button></div><output></output></section></div>
<div class="caption"><div class="row" style="margin:0"><b>{e(note['angle'])} · 文案草稿</b><button class="copy">复制文案</button></div><p>{e(note['caption'])}</p></div>
<details><summary>封面建议 · {samples[note['covers'][0]]['second']:.2f} 秒　查看候选画面</summary>
<div class="cover">{''.join(picks)}</div><p>{e(note['cover_reason'])}</p><small>点击候选图定位原片，不会修改视频或发布设置。</small></details>
<details><summary>分段核听与字幕依据</summary>
{''.join(f'<h3>{e(t)}</h3><p>{e(txt)}</p>' for t,txt in note['evidence'])}</details></article>''')
    body=f'''<header><b>灵途工作流</b><span>TikTok 视频　/　只读分析</span></header>
<div class="head"><div><h1>发布前内容分析</h1><p class="muted">{e(data['summary'])}</p></div><span class="tag">仅本地预览 · 未上传</span></div>
<div class="plan"><b>本批建议</b><p>{e(data['plan'])}</p></div>
<div class="grid">{''.join(cards)}</div><footer>{e(data['scope'])}<br>英文文案不会翻译口播或字幕。封面仅作建议，页面不能提交任务。</footer>'''
    js=Path(__file__).with_suffix('.js').read_text(encoding='utf-8').strip()
    template=Path(__file__).with_suffix('.html').read_text(encoding='utf-8')
    return template.replace('__HASH__',b64encode(digest(js.encode()).digest()).decode()).replace('__JS__',js).replace('__BODY__',body)


def main():
    p=argparse.ArgumentParser(description=__doc__)
    p.add_argument('--run',required=True)
    p.add_argument('--review',action='store_true',help='render agent findings from stdin')
    p.add_argument('videos',type=Path,nargs='+')
    args=p.parse_args()
    run_directory(ROOT,args.run)
    folder=ROOT/'.workflow/过程文件'/args.run/'V0.4_内容分析'
    folder.mkdir(parents=True,exist_ok=True)
    if not folder.resolve().is_relative_to((ROOT/'.workflow/过程文件').resolve()):
        raise ValueError('工作目录无效')
    files=[f.absolute() for f in args.videos]
    if not args.review:
        scans=[analyze(f,folder) for f in files]
        samples=[x for scan in scans for x in scan['samples']]
        for i in range(0,len(samples),48):
            chunk=samples[i:i+48]
            for x,text in zip(chunk,observations([folder / y['image'] for y in chunk])):
                x['ocr']=text
        compare(scans,folder)
        print(json.dumps(scans,ensure_ascii=False))
        return
    data=json.load(sys.stdin)
    scans=data['scans']
    if len(scans)!=len(files) or len(data['notes'])!=len(files):
        raise ValueError('缺少逐条分析')
    page=render(scans,files,folder,data)
    out=folder/'AI内容预览.html'
    if out.exists():
        import datetime
        out=folder/('AI内容预览_'+datetime.datetime.now().strftime('%Y%m%d_%H%M%S_%f')+'.html')
    with out.open('x',encoding='utf-8') as f:
        f.write(page)
    print(out)


if __name__=='__main__':
    main()
