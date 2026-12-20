#!/usr/bin/env python3
"""Refresh an existing CLI batch and copy only SUCCESS/COMPLETED media for archiving.

Default is read-only planning; --copy makes local archive copies. Originals and CLI state stay intact.
"""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from zoneinfo import ZoneInfo

from photos import same_media, item_key,media_key,matches
from intake import copy_verified
from publish_view import decode_batch, run_directory, sha256


def archive_entries(root, folder, payload, copy=False):
    batch, rows = decode_batch(payload)
    state_path = folder / '执行状态.json'
    state = json.loads(state_path.read_text(encoding='utf-8'))
    if batch not in state.get('cli', {}).get('batch_ids', []):
        raise ValueError('批次与执行记录不一致')
    if 'entries' not in payload['data']:
        raise ValueError('必须使用CLI原批次status --refresh结果，不能使用预览')
    local_items = {item.get('post_id'): item for item in state.get('items', []) if item.get('post_id')}
    inventory = json.loads((folder / '素材清单.json').read_text(encoding='utf-8'))['items']
    sources = {item.get('sha256'): item for item in inventory}
    results = []
    for row in rows:
        post_id = row.get('post_id')
        if row.get('refresh_error') or payload['data'].get('refresh_error'):
            results.append({'post_id': post_id, 'action': 'skip_refresh_error'})
            continue
        if row.get('post_status') not in ('SUCCESS', 'COMPLETED'):
            results.append({'post_id': post_id, 'action': 'skip_not_published', 'platform_status': row.get('post_status')})
            continue
        item = local_items.get(post_id)
        if not item or item.get('batch_id') != batch:
            raise ValueError('成功任务缺少原素材与批次索引，停止归档')
        if not isinstance(post_id, str) or not re.fullmatch(r'[A-Za-z0-9_-]{1,160}', post_id):
            raise ValueError('任务ID无法安全用于归档文件名')
        account = row.get('creator_username', '')
        if not re.fullmatch(r'[A-Za-z0-9_][A-Za-z0-9_.-]{0,100}', account) or account != item.get('creator_username'):
            raise ValueError('账号不匹配或无法安全作为目录名')
        source = sources.get(item.get('source_sha256'))
        if not source or not same_media(source,row):
            raise ValueError('CLI原素材路径与检查记录不一致')
        originals=[Path(n) for n in media_key(row)]
        if any(p.is_symlink() or not p.is_file() for p in originals) or not matches(source,{str(p):sha256(p) for p in originals}):
            raise ValueError('原素材缺失或指纹变化，停止归档')
        original=originals[0]
        if (row.get('publish_options') or {}).get('publishImmediately'):
            raise ValueError('立即发布的当地日期需核对实际发布时间，本工具仅支持定时任务归档')
        local = dt.datetime.fromisoformat(row['scheduled_at'])
        if local.tzinfo is not None:
            raise ValueError('scheduled_at应为CLI当地时间')
        ZoneInfo(row['timezone'])  # Require a valid publishing timezone.
        base=root/'已发布'/account/local.strftime('%Y-%m-%d')
        stem=local.strftime('%H%M')+'_'+post_id+'_'+source['sha256'][:8]
        photo=bool(row.get('image_files'))
        target=base/stem if photo else base/(stem+original.suffix.lower())
        outputs=[target/(f'{i:02d}'+p.suffix.lower()) for i,p in enumerate(originals,1)] if photo else [target]
        digests=[x['sha256'] for x in source['images']] if photo else [source['sha256']]
        for out,digest in zip(outputs,digests):
            if out.is_symlink() or any(p.is_symlink() for p in out.parents if p==root or root in p.parents):
                raise ValueError('归档路径含符号链接，停止归档')
            if out.exists() and sha256(out)!=digest:
                raise ValueError('归档目标已存在且内容不同，禁止覆盖')
        action='already_archived' if all(o.exists() for o in outputs) else 'would_copy'
        if copy and action=='would_copy':
            for src,out,digest in zip(originals,outputs,digests):
                copy_verified(src,root.resolve()/out.relative_to(root),digest)
            action='copied'
        if copy:
            item['archive'] = {'path': str(target), 'original_path': str(original),
                               'sha256': source['sha256'], 'post_id': post_id,
                               'publishing_timezone': row['timezone'],
                               'date_basis': 'scheduled_local_date',
                               'platform_status': row['post_status'],
                               'recorded_at': dt.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat()}
            if photo:
                item['archive']['original_paths']=list(media_key(row))
            # Persist each successful local copy; do not overwrite business status from partial data.
            state_path.write_text(json.dumps(state, ensure_ascii=False, indent=2) + '\n', encoding='utf-8')
        results.append({'post_id': post_id, 'action': action, 'archive_path': str(target)})
    return {'batch': batch, 'mode': 'copy' if copy else 'read-only', 'results': results}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True)
    parser.add_argument('--cli', required=True, type=Path, help='Absolute installed CLI path from setup tool')
    parser.add_argument('--copy', action='store_true', help='Create verified local copies for platform-success entries')
    args = parser.parse_args()
    if not args.cli.is_absolute() or not args.cli.is_file():
        raise ValueError('请提供setup工具返回的已安装CLI绝对路径')
    root = Path(__file__).resolve().parents[2]
    folder = run_directory(root, args.run)
    state = json.loads((folder / '执行状态.json').read_text(encoding='utf-8'))
    batches = state.get('cli', {}).get('batch_ids', [])
    if len(batches) != 1:
        raise ValueError('仅支持有唯一原批次的执行；其他情况需按原任务核对')
    response = subprocess.run([str(args.cli), 'publish', 'status', '--batch', batches[0], '--refresh', '--json'],
                              capture_output=True, text=True, timeout=90, check=False)
    if response.returncode:
        raise ValueError('CLI刷新失败，未归档；保留原记录并查询原因')
    result = archive_entries(root, folder, json.loads(response.stdout), args.copy)
    print(json.dumps(result, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    try:
        main()
    except (ValueError, OSError, KeyError, subprocess.SubprocessError) as exc:
        print(json.dumps({'ok': False, 'error': str(exc)}, ensure_ascii=False), file=sys.stderr)
        sys.exit(2)
