"""Shared presentation for CLI reviews and display-only archived HTML."""
import hashlib
from html import escape
from pathlib import Path
import shutil
import subprocess
from urllib.parse import quote

from review_ui import assets,controls


def thumbnail(source, output, seconds=0):
    path=Path(source)
    if not path.is_absolute() or not path.is_file() or path.is_symlink() or not shutil.which('ffmpeg'):
        return None
    try:
        info=path.stat()
        key=hashlib.sha256(f'{path}:{info.st_size}:{info.st_mtime_ns}:{seconds}'.encode()).hexdigest()[:24]
        folder=output.parent/'浏览缩略图'
        if folder.is_symlink():
            return None
        folder.mkdir(parents=True,exist_ok=True)
        target=folder/(key+'.jpg')
        if not target.exists():
            frame=subprocess.run(['ffmpeg','-nostdin','-v','error','-protocol_whitelist','file,pipe',
                '-ss',str(seconds),'-i',str(path),'-frames:v','1','-vf','scale=min(540\\,iw):-2',
                '-q:v','3','-f','image2pipe','-vcodec','mjpeg','pipe:1'],
                capture_output=True,check=True,timeout=15).stdout
            if not frame.startswith(b'\xff\xd8'):
                return None
            with target.open('xb') as stream:
                stream.write(frame)
        if target.is_file() and not target.is_symlink():
            return quote(str(target.relative_to(output.parent).as_posix()),safe='/')
    except (OSError,subprocess.SubprocessError):
        pass
    return None


def product_image(row, output):
    # Only locally supplied references explicitly indexed by account and product.
    if row.get('platform')!='tiktok_shop' or not row.get('product_id'):
        return ''
    account=str(row.get('creator_username',''))
    pid=str(row['product_id'])
    import re,os
    if not re.fullmatch(r'[\w][\w.-]*',account) or not re.fullmatch(r'[\w-]+',pid):
        return ''
    root=Path(__file__).resolve().parents[2]/'参考'/'商品图'
    for ext in ('.jpg','.jpeg','.png','.webp'):
        f=root/account/(pid+ext)
        if f.is_file() and not f.is_symlink() and not f.parent.is_symlink() and not root.is_symlink():
            url=quote(os.path.relpath(f,output.parent.resolve()).replace(os.sep,'/'),safe='/')
            return f'<img class="product" alt="商品参考图" loading="lazy" src="{url}">'
    return '<small>暂无商品图</small>'


def page(cards, label, counts, note, footer, warning='', historical=False):
    head,script=assets()
    title='发布预览'
    summary=''.join(f'<div><b>{value}</b><span>{escape(key)}</span></div>' for key,value in counts)
    size=' pair' if len(cards)<=2 else ''
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">{head}<title>{title} · 灵途工作流</title></head>
<body class="studio"><main><header><div><i class="logo"></i>灵途工作流 <span class="slash">/</span> TikTok 视频与图文</div><span class="read">{escape(label)}</span></header>
<section class="intro"><div><h1>{title}</h1><p>{escape(note)}</p></div><div class="totals">{summary}</div></section>
{warning}<details id="issues" hidden><summary></summary><div id="reasons"></div></details>
{controls()}<div id="feed" class="cards{size}">{''.join(cards)}</div>
<footer>{footer}<br>浏览缩略图只用于识别视频，不会更改发布封面。日历按发布当地日期排列。英文文案不会自动翻译口播或字幕。</footer></main>{script}</body></html>'''
