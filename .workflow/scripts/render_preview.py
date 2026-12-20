#!/usr/bin/env python3
"""Render real CLI preview/status JSON from stdin as an offline, read-only HTML view."""
import argparse
import datetime as dt
import html
import json
import os
from pathlib import Path
import sys
from urllib.parse import quote
from zoneinfo import ZoneInfo

from collections import Counter
from stability import slot_issues,review_digest
from gallery import page, thumbnail, product_image
from photos import same_media, media_key, item_key, matches
from publish_view import display_status, decode_batch, run_directory


def esc(value):
    return html.escape(str(value if value is not None else '未返回'), quote=True)


def local_media(value, output):
    if not value:
        return None
    path = Path(value).expanduser()
    if not path.is_absolute() or not path.is_file() or path.is_symlink():
        return None
    return quote(os.path.relpath(path, output.parent), safe='/')


def times(row):
    zone = row.get('timezone')
    value = row.get('scheduled_at')
    options = row.get('publish_options') or {}
    if options.get('publishImmediately'):
        return '立即发布 · ' + str(zone), '立即发布'
    try:
        local = dt.datetime.fromisoformat(value).replace(tzinfo=ZoneInfo(zone))
        offset = local.strftime('%z')
        local_text = f'{value} · {zone} · UTC{offset[:3]}:{offset[3:]}'
        return local_text, local.astimezone(ZoneInfo('Asia/Shanghai')).strftime('%Y-%m-%d %H:%M')
    except (ValueError, TypeError, KeyError):
        raise ValueError('条目缺少有效当地时间或IANA时区') from None


def fields(row):
    options = row.get('publish_options') or {}
    music = options.get('musicSoundInfo') or options.get('musicInfo') or {}
    music_text = (' / '.join(str(music[k]) for k in ('musicSoundName','musicSoundArtist','musicSoundId','title','author','id') if music.get(k))
                  if music else '未另加平台音乐；原视频可能自带音乐')
    photo=bool(row.get('image_files'))
    if photo and not music:
        music_text='未选择平台音乐'
    if music and not photo:
        music_text += '；音乐音量：' + str(music.get('musicSoundVolume', '平台默认（未返回）'))
        music_text += '；原声音量：' + str(music.get('videoOriginalSoundVolume', '平台默认（未返回）'))
    cover = options.get('coverFile')
    if not cover:
        stamp = options.get('coverTimestampMs')
        cover = f'视频 {stamp} 毫秒截帧' if stamp is not None else '平台默认（未返回）'
    if photo:
        cover='按图序展示，共 '+str(len(row['image_files']))+' 张'
    def boolean(name, yes, no):
        return yes if options.get(name) is True else no if options.get(name) is False else '平台默认（未返回）'
    product = (row.get('product_id') or '未匹配商品') if row.get('platform') == 'tiktok_shop' else '不挂商品'
    return [
        ('发布方式', {'tiktok_shop': 'TikTok Shop 带货', 'tiktok': '历史授权',
                    'tiktok_business': '不带货'}.get(row.get('platform'), row.get('platform'))),
        ('商品 / 购物车标题', f"{product} / {row.get('product_title') or '—'}"),
        ('音乐', music_text), ('封面', cover),
        ('AI标识', boolean('aigc', '开启', '关闭') if row.get('platform') != 'tiktok_shop'
         else boolean('isAiGenerated', '开启', '关闭')),
        ('品牌合作声明', boolean('brandContentToggle', '开启', '关闭')),
        ('自有品牌声明', boolean('brandOrganicToggle', '开启', '关闭')),
        ('仅广告展示', boolean('isAdsOnly', '开启', '关闭') if row.get('platform') == 'tiktok_business' else '不适用'),
        ('评论', boolean('disableComment', '关闭', '允许')),
        ('合拍', '不适用' if photo else boolean('disableDuet', '关闭', '允许')),
        ('拼接', '不适用' if photo else boolean('disableStitch', '关闭', '允许')),
        ('可见范围', options.get('privacyLevel','平台默认') if photo else '由账号设置决定' if row.get('platform') == 'tiktok_business' else '以平台为准'),
        ('预审', '不适用' if photo else boolean('preCheck', '开启', '关闭') if row.get('platform') == 'tiktok_shop' else '不适用'),
        ('地域', (options.get('locationInfo') or {}).get('locationName') or '未指定'),
        ('任务状态', display_status(row) if row.get('post_id') or row.get('refresh_error') else '未提交'),
        ('校验问题', '刷新失败，无法确认最新状态，请核对原任务' if row.get('refresh_error') else '；'.join(str(x) for x in row.get('errors', [])) or '本条未返回错误'),
    ]


def render(payload, output, run_id, changed=(), inventory=None):
    batch, rows = decode_batch(payload)
    data = payload['data']
    is_status = 'entries' in data or any(row.get('post_id') for row in rows)
    label = '已提交任务回看 · 不是新的发布确认' if is_status else '当前批次预览 · 等待对话确认'
    items = [(int(r.get('index', i)), r) for i, r in enumerate(rows, 1)]
    ids = {i for i, _ in items}
    if len(ids) != len(rows) or set(changed) - ids:
        raise ValueError('条目编号重复或修改编号不存在')
    records={item_key(x):x for x in (inventory or {}).get('items',[]) if x.get('source_path')}
    copies = Counter(media_key(r) for r in rows)
    occupied={str(r.get('creator_username') or '').strip().lower():[] for r in rows}
    clashes=slot_issues(rows,occupied,dt.datetime.now(dt.timezone.utc))
    alerts={n:clashes.get(i,[]) for i,(n,_) in enumerate(items)}
    cards, dates, accounts = [], set(), set()
    issues = conflicts = 0
    for number, row in sorted(items, key=lambda pair: (str(pair[1].get('creator_username')), str(pair[1].get('scheduled_at')), pair[0])):
        if data.get('refresh_error'):
            row = dict(row, refresh_error=True)
        local, beijing = times(row)
        account = row.get('creator_username') or '账号缺失'
        accounts.add(account)
        immediate = (row.get('publish_options') or {}).get('publishImmediately')
        day, hour = ('立即发布', '即时') if immediate else (local[:10], local[11:16])
        if not immediate:
            dates.add(day)
        source = row.get('video_file') or ''
        media = local_media(source, output)
        poster = local_media((row.get('publish_options') or {}).get('coverFile'), output)
        if media and not poster:
            stamp=(row.get('publish_options') or {}).get('coverTimestampMs') or 0
            poster=thumbnail(source, output, float(stamp)/1000) or (thumbnail(source,output) if stamp else None)
        poster_attr = f' poster="{esc(poster)}"' if poster else ''
        video = (f'<video controls playsinline preload="none" src="{esc(media)}"{poster_attr}></video>'
                 f'<a href="{esc(media)}">打开原视频</a>' if media else '<p class="warning">本地视频不可访问，请恢复原路径后查看。未验证播放。</p>')
        if row.get('image_files'):
            names=media_key(row)
            urls=[local_media(n,output) for n in names]
            media=all(urls)
            source=f'图文 {len(names)} 张 · '+Path(names[0]).name
            slides=[]
            for pos,(name,url) in enumerate(zip(names,urls),1):
                preview=thumbnail(name,output) if Path(name).suffix.lower()=='.heic' else url
                label=f'{pos} / {len(names)} · {Path(name).name}'
                image=f'<img loading="lazy" alt="{esc(label)}" src="{esc(preview)}">' if preview else '无法生成缩略图'
                slides.append(f'<a href="{esc(url)}" target="_blank" rel="noopener">{image}<span>{esc(label)}</span></a>' if url else '<span>图片缺失</span>')
            video='<div class="album" tabindex="0">'+''.join(slides)+'</div>'
            if len(names)>1:
                video+='<button class="prev" aria-label="上一张">‹</button><button class="next" aria-label="下一张">›</button>'
        shop = row.get('platform') == 'tiktok_shop'
        product = (row.get('product_title') or row.get('product_id') or '未匹配商品') if shop else '不带货'
        tags, problems = [], []
        if shop and not row.get('product_id'):
            problems.append('未匹配商品')
        if not media:
            problems.append('素材不可访问')
        if not is_status and row.get('platform') not in ('tiktok_business','tiktok_shop'):
            problems.append('请重新核对授权方式')
        if not row.get('creator_username') or row.get('errors') or row.get('valid') is False:
            problems.append('校验异常')
        if is_status and '同账号同一分钟' in alerts[number]:
            tags.append('同号同一时刻')
        if not is_status:
            problems.extend(alerts[number])
        if '同账号同一分钟' in alerts[number]:
            conflicts += 1
        if is_status:
            status = display_status(row)
            (problems if status in ('待核实','发布失败','预审失败','提交前失败') else tags).append(status)
        if copies[media_key(row)] > 1:
            tags.append('重复使用')
        if number in changed:
            tags.append('本次修改')
        if problems:
            issues += 1
            tags += problems + ['仅看异常']
        flags = '|'.join(tags)
        badges = ''.join(f'<mark>{esc(t)}</mark> ' for t in tags if t != '仅看异常')
        record=records.get(media_key(row),{})
        mix=record.get('mix')
        extra=[]
        if mix:
            extra.append(('本地配乐', f"{Path(mix['track']).name} · 从 {mix['offset']} 秒开始 · 原声 {mix['original_volume']}% · 音乐 {mix['music_volume']}%"))
        if record.get('images'):
            extra.append(('原图顺序',' → '.join(Path(im['original_path']).name for im in record['images'])))
        details = ''.join(f'<dt>{esc(k)}</dt><dd>{esc(v)}</dd>' for k, v in extra+fields(row))
        cards.append(f'''<article tabindex="-1" data-account="{esc(account)}" data-day="{esc(day)}" data-id="{number}" data-time="{esc(hour)}" data-error="{int(bool(problems))}" data-flags="{esc(flags)}">
<div class="media">{video}</div><div class="details">
<div class="index">第 {number} 条 · {esc(Path(source).name)}<br><b>@{esc(account)}</b></div>
<div><h3>{esc(local)}</h3><p class="muted">北京时间 {esc(beijing)}</p></div>
<div class="caption">{esc(row.get('title',''))}</div><div>{product_image(row,output)}{esc(product)}<p>{badges}</p></div>
<button class="open">查看作品</button><dl>{details}</dl>
<p class="muted post">原任务ID：{esc(row.get('post_id') or '尚未提交')}</p></div></article>''')
    generated = dt.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')
    invalid = data.get('dry_run_invalid') or data.get('invalid') or 0
    warning = ''
    if not is_status and (invalid or issues):
        label = '请先核对异常'
        warning = '<p class="warning">有未通过校验或需核对的条目，不可确认提交。请先在对话中处理。</p>'
    counts=[('任务',len(rows)),('账号',len(accounts)),('定时天数',len(dates)),('需核对',issues)]
    note='原批次只读回看，查询异常时请核对原任务。' if is_status else '请逐条核对，修改时告诉我编号。筛选不会改变提交范围。'
    footer=f'执行 {esc(run_id)} · 批次 {esc(batch)} · 生成于 {generated}<br>共 {len(copies)} 份素材，同号同一分钟 {conflicts} 条。已有排期和排除项见对话。'
    return page(cards,label,counts,note,footer,warning)


def write_preview(payload, output, run_id, changed=(), inventory=None):
    # Render first: malformed input must not invalidate an existing review.
    document = render(payload, output, run_id, changed, inventory)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        stamp = dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        old = output.with_name('发布预览_历史_' + stamp + '.html')
        previous = output.read_text(encoding='utf-8')
        previous = previous.replace('当前批次预览 · 等待对话确认', '历史预览 · 已失效')
        previous = previous.replace('<main>', '<main><p class="warning">历史快照，已被新页面替代；不可据此确认或提交。</p>', 1)
        old.write_text(previous, encoding='utf-8')
    temporary = output.with_suffix('.html.tmp')
    temporary.write_text(document, encoding='utf-8')
    temporary.replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--changed', type=int, nargs='+', default=[])
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    folder = run_directory(root, args.run)
    payload = json.load(sys.stdin)
    batch, rows = decode_batch(payload)
    state = json.loads((folder / '执行状态.json').read_text(encoding='utf-8'))
    if batch not in state.get('cli', {}).get('batch_ids', []):
        raise ValueError('CLI批次与执行记录不一致；先保存真实批次索引')
    inventory = json.loads((folder / '素材清单.json').read_text(encoding='utf-8'))
    paths = {item_key(item):item for item in inventory.get('items', [])}
    if any(media_key(row) not in paths or not same_media(paths[media_key(row)],row) for row in rows):
        raise ValueError('预览素材不在本次检查清单中，停止生成')
    output = root / '.workflow' / '过程文件' / args.run / '发布预览.html'
    signature=None
    if 'entries' not in payload['data'] and not any(r.get('post_id') for r in rows):
        signature,hashes=review_digest(batch,rows)
        if any(not matches(paths[media_key(r)],hashes) for r in rows):
            raise ValueError('素材已变更，请重新检查')
    write_preview(payload, output, args.run, args.changed, inventory)
    print(json.dumps({'ok': True, 'batch': batch, 'html': str(output), 'review_digest':signature}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
