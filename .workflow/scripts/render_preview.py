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

from publish_view import decode_batch, run_directory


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
    music = options.get('musicInfo') or {}
    music_text = (' / '.join(str(music[k]) for k in ('title', 'author', 'id') if music.get(k))
                  if music else '未另加平台音乐；原视频可能自带音乐')
    if music:
        music_text += '；音乐音量：' + str(music.get('musicSoundVolume', '平台默认（未返回）'))
        music_text += '；原声音量：' + str(music.get('videoOriginalSoundVolume', '平台默认（未返回）'))
    cover = options.get('coverFile')
    if not cover:
        stamp = options.get('coverTimestampMs')
        cover = f'视频 {stamp} 毫秒截帧' if stamp is not None else '平台默认（未返回）'
    def boolean(name, yes, no):
        return yes if options.get(name) is True else no if options.get(name) is False else '平台默认（未返回）'
    return [
        ('发布方式', {'tiktok_shop': 'TikTok Shop 带货', 'tiktok': 'TikTok 普通版',
                    'tiktok_business': 'TikTok 高级版'}.get(row.get('platform'), row.get('platform'))),
        ('商品 / 购物车标题', f"{row.get('product_id') or '不挂商品'} / {row.get('product_title') or '—'}"),
        ('音乐', music_text), ('封面', cover),
        ('AI标识', boolean('aigc', '开启', '关闭') if row.get('platform') != 'tiktok_shop'
         else boolean('isAiGenerated', '开启', '关闭')),
        ('品牌合作声明', boolean('brandContentToggle', '开启', '关闭')),
        ('自有品牌声明', boolean('brandOrganicToggle', '开启', '关闭')),
        ('评论', boolean('disableComment', '关闭', '允许')),
        ('合拍', boolean('disableDuet', '关闭', '允许')),
        ('拼接', boolean('disableStitch', '关闭', '允许')),
        ('可见范围', options.get('privacyLevel') or '平台默认；CLI未返回具体值'),
        ('预审', boolean('preCheck', '开启', '关闭')),
        ('地域', (options.get('locationInfo') or {}).get('locationName') or '未指定'),
        ('任务状态', row.get('post_status') or row.get('status') or '未返回'),
        ('校验问题', '；'.join(str(x) for x in row.get('errors', [])) or '本条未返回错误'),
    ]


def render(payload, output, run_id):
    batch, rows = decode_batch(payload)
    rows = sorted(rows, key=lambda r: (str(r.get('creator_username')), str(r.get('scheduled_at')), int(r.get('index', 0))))
    data = payload['data']
    is_status = 'entries' in data or any(row.get('post_id') for row in rows)
    label = '已提交任务回看 · 不是新的发布确认' if is_status else '当前批次预览 · 等待对话确认'
    cards, group = [], None
    for number, row in enumerate(rows, 1):
        local, beijing = times(row)
        next_group = (row.get('creator_username'), str(row.get('scheduled_at', '立即发布'))[:10])
        if next_group != group:
            cards.append(f'<h2>{esc(next_group[0])} <span>{esc(next_group[1])}</span></h2>')
            group = next_group
        source = row.get('video_file', '')
        media = local_media(source, output)
        poster = local_media((row.get('publish_options') or {}).get('coverFile'), output)
        poster_attr = f' poster="{esc(poster)}"' if poster else ''
        video = (f'<video controls playsinline preload="metadata" src="{esc(media)}"{poster_attr}></video>'
                 f'<a href="{esc(media)}">打开原视频</a>' if media else '<p class="warning">本地视频不可访问，请恢复原路径后查看。未验证播放。</p>')
        details = ''.join(f'<dt>{esc(k)}</dt><dd>{esc(v)}</dd>' for k, v in fields(row))
        cards.append(f'''<article><div class="media">{video}</div><div class="details">
<div class="index">第 {esc(row.get('index', number))} 条 · {esc(Path(source).name)}</div>
<h3>{esc(local)}</h3><p class="muted">北京时间 {esc(beijing)}</p>
<div class="caption">{esc(row.get('title', ''))}</div><dl>{details}</dl>
<p class="muted">原任务ID：{esc(row.get('post_id') or '尚未提交')}</p></div></article>''')
    generated = dt.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')
    invalid = data.get('dry_run_invalid', 0)
    warning = f'<p class="warning">{esc(invalid)} 条未通过校验，不可确认提交。</p>' if invalid else ''
    return f'''<!doctype html><html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width,initial-scale=1">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; media-src 'self' file:; img-src 'self' file:; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'">
<title>发布预览 · {esc(run_id)}</title><style>
*{{box-sizing:border-box}}body{{margin:0;background:#f5f6fa;color:#192132;font:15px/1.65 system-ui,sans-serif}}main{{max-width:1120px;margin:auto;padding:32px 24px}}h1{{font-size:30px;margin:8px 0}}h2{{margin:32px 0 12px;font-size:21px}}h2 span{{color:#627086;font-size:16px;margin-left:12px}}h3{{font-size:18px;margin:10px 0}}.badge{{display:inline-block;background:#dfe9ff;color:#244b99;border-radius:20px;padding:5px 14px}}.muted,.index{{color:#627086;font-size:13px;overflow-wrap:anywhere}}.notice,.warning{{padding:14px 18px;background:#fff3d9;border-radius:12px}}article{{display:grid;grid-template-columns:260px 1fr;gap:26px;background:white;border:1px solid #e2e6ef;border-radius:18px;padding:22px;margin-bottom:20px;break-inside:avoid}}video{{display:block;width:100%;max-height:450px;background:#111;border-radius:12px}}.media a{{display:block;margin-top:8px;color:#2454a0}}.caption{{white-space:pre-wrap;overflow-wrap:anywhere;background:#f3f6fc;border-left:3px solid #668ce0;padding:15px;border-radius:4px;margin:16px 0}}dl{{display:grid;grid-template-columns:115px 1fr;gap:7px 12px}}dt{{color:#627086}}dd{{margin:0;overflow-wrap:anywhere}}footer{{font-size:13px;color:#627086;margin-top:30px}}@media(max-width:650px){{main{{padding:20px 14px}}article{{grid-template-columns:1fr;padding:16px}}.media{{max-width:300px;margin:auto;width:100%}}dl{{grid-template-columns:95px 1fr}}}}@media print{{video{{max-height:220px}}main{{padding:0}}}}
</style></head><body><main><div class="badge">{esc(label)}</div><h1>视频发布预览</h1>
<p>共 {len(rows)} 条任务 · 执行 {esc(run_id)}</p>
<p class="notice">此页面只展示CLI原批次，不会提交或修改任务。请逐条播放核对画面、口播与字幕；英文文案不会自动翻译原视频。修改请在对话中提出。确认以最新完整预览为准。</p>
{warning}{''.join(cards)}<footer>批次 {esc(batch)}<br>生成时间 {esc(generated)}<br>原素材位置保持不变。此页未验证完整解码或平台最终发布；未返回的设置均明确标注，不能视为已核实。排除、剩余与重复使用范围以同次对话及检查记录为准。</footer></main></body></html>'''


def write_preview(payload, output, run_id):
    # Render first: malformed input must not invalidate an existing review.
    document = render(payload, output, run_id)
    output.parent.mkdir(parents=True, exist_ok=True)
    if output.exists():
        stamp = dt.datetime.now().strftime('%Y%m%d_%H%M%S_%f')
        old = output.with_name('发布预览_历史_' + stamp + '.html')
        previous = output.read_text(encoding='utf-8')
        previous = previous.replace('<main>', '<main><p class="warning">历史快照，已被新页面替代；不可据此确认或提交。</p>', 1)
        old.write_text(previous, encoding='utf-8')
    temporary = output.with_suffix('.html.tmp')
    temporary.write_text(document, encoding='utf-8')
    temporary.replace(output)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[2]
    folder = run_directory(root, args.run)
    payload = json.load(sys.stdin)
    batch, rows = decode_batch(payload)
    state = json.loads((folder / '执行状态.json').read_text(encoding='utf-8'))
    if batch not in state.get('cli', {}).get('batch_ids', []):
        raise ValueError('CLI批次与执行记录不一致；先保存真实批次索引')
    inventory = json.loads((folder / '素材清单.json').read_text(encoding='utf-8'))
    paths = {item['source_path'] for item in inventory.get('items', [])}
    if any(row.get('video_file') not in paths for row in rows):
        raise ValueError('预览素材不在本次检查清单中，停止生成')
    output = root / '.workflow' / '过程文件' / args.run / '发布预览.html'
    write_preview(payload, output, args.run)
    print(json.dumps({'ok': True, 'batch': batch, 'html': str(output)}, ensure_ascii=False))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
