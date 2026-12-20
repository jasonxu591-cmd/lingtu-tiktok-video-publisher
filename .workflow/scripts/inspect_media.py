#!/usr/bin/env python3
"""Read-only inventory. This does not validate TikTok eligibility or publish."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
import math
import re
import shutil
import subprocess
import sys
from pathlib import Path


VIDEO_EXTENSIONS = {'.mp4', '.mov', '.m4v', '.webm', '.mkv', '.avi', '.mpeg', '.mpg', '.ts'}


def natural_key(path):
    return [(1, int(x)) if x.isdigit() else (0, x.casefold())
            for x in re.split(r'(\d+)', str(path))]


def annotate_history(result, runs, current_scan=None, exclude_run=None):
    """Conservative local index; the CLI remains the authority for submission."""
    by_hash, history_errors, mixes = {}, [], set()
    for folder in sorted(runs.iterdir()) if runs.is_dir() else []:
        if not folder.is_dir() or folder.name.startswith('.') or folder==exclude_run:
            continue
        state_path=folder/'执行状态.json'
        try:
            state = json.loads(state_path.read_text(encoding='utf-8'))
            manifest = state_path.with_name('素材清单.json')
            inventory = json.loads(manifest.read_text(encoding='utf-8'))
            if not isinstance(state.get('items'),list) or not isinstance(inventory.get('items'),list):
                raise ValueError('缺少历史索引')
            indexed = set()
            for row in state.get('items', []):
                digest = row.get('source_sha256')
                if not digest:
                    continue
                indexed.add(digest)
                submission, platform = row.get('submission_status'), row.get('platform_status')
                if submission == 'unknown':
                    classification = 'unknown_submission'
                elif row.get('post_id') or submission == 'submitted':
                    classification = 'published' if not row.get('refresh_error') and platform in ('SUCCESS', 'COMPLETED') else 'submitted'
                elif submission == 'failed_before_submission':
                    classification = 'failed_before_submission'
                else:
                    classification = 'unresolved_history'
                by_hash.setdefault(digest, []).append({
                    'run_id': state.get('run_id') or state_path.parent.name,
                    'classification': classification, 'batch_id': row.get('batch_id'),
                    'post_id': row.get('post_id'), 'platform_status': platform})
            # Missing per-item records during interrupted submit must not appear new.
            stage = state.get('stage')
            confirmed = state.get('confirmation', {}).get('confirmed')
            batches = state.get('cli', {}).get('batch_ids', [])
            unresolved = bool(confirmed or stage in ('submitting', 'submitted_pending_status', 'awaiting_platform'))
            classification = 'unresolved_history' if unresolved else 'preview_only' if batches else 'inspection_only'
            if state_path.parent == current_scan and classification == 'inspection_only':
                continue
            for item in inventory.get('items', []):
                digest = item.get('sha256')
                if item.get('mix'):
                    mixes.add((item['mix']['original_sha256'],digest))
                if digest and digest not in indexed:
                    by_hash.setdefault(digest, []).append({
                        'run_id': state.get('run_id') or state_path.parent.name,
                        'classification': classification, 'batch_id': batches[0] if len(batches) == 1 else None,
                        'post_id': None, 'platform_status': None})
        except (OSError, ValueError, AttributeError, TypeError, KeyError):
            history_errors.append({'path': str(state_path), 'error': 'history_unreadable'})
    # A published mix also blocks reuse of its source video.
    for original,digest in mixes:
        if original!=digest:
            by_hash.setdefault(original,[]).extend(by_hash.get(digest,[]))
    blocked = 0
    for item in result['items']:
        history = by_hash.get(item.get('sha256'), [])
        if item.get('mix'):
            history=history+by_hash.get(item['mix']['original_sha256'],[])
        blockers = [r for r in history if r['classification'] in
                    ('published', 'submitted', 'unknown_submission', 'unresolved_history','failed_before_submission')]
        item['history'] = history
        item['blocked_from_new_batch'] = bool(blockers or history_errors)
        item['history_status'] = ('requires_cli_review' if blockers or history_errors else
                                  'seen_not_submitted' if history else 'not_found_in_local_history')
        blocked += int(item['blocked_from_new_batch'])
    readable = [i for i in result['items'] if i.get('inspection_status') == 'metadata_readable'
                and not i.get('duplicate_of')]
    result['review_summary'] = {
        'new_candidates': sum(not i['blocked_from_new_batch'] and not i['history'] for i in readable),
        'seen_unsubmitted': sum(i['history_status'] == 'seen_not_submitted' for i in readable),
        'history_review': sum(i['blocked_from_new_batch'] for i in readable),
        'unverified_or_bad': sum(i.get('inspection_status') != 'metadata_readable' for i in result['items'])}
    result['history_blocked_count'] = blocked
    result['history_errors'] = history_errors
    result['history_note'] = ('本地记录仅为索引；已提交、状态未知或历史损坏的素材不得另建批次重发。'
                              '本地无记录不证明未发布；跨设备或CLI状态缺失时需先核对原CLI记录。')
    return result


def inspect(folder, ffprobe, workers=3, selected=None):
    items, skipped, errors = [], [], []
    seen = {}

    def walk(directory):
        try:
            children = sorted(directory.iterdir(), key=natural_key)
        except OSError as exc:
            errors.append({'path': str(directory), 'error': type(exc).__name__})
            return
        for path in children:
            if path.is_symlink():
                skipped.append({'path': str(path), 'reason': 'symlink'})
            elif path.name.startswith('.'):
                skipped.append({'path': str(path), 'reason': 'hidden'})
            elif path.is_dir():
                yield from walk(path)
            elif path.suffix.lower() in VIDEO_EXTENSIONS:
                yield path
            else:
                skipped.append({'path': str(path), 'reason': 'not_video_candidate'})

    def probe(path):
        item = {'source_path': str(path), 'relative_path': relative[path],
                'sha256': None, 'size_bytes': None, 'duplicate_of': None,
                'inspection_status': 'unverified', 'duration_sec': None,
                'width': None, 'height': None, 'codec': None, 'errors': []}
        try:
            before = path.stat()
            digest = hashlib.sha256()
            with path.open('rb') as stream:
                for chunk in iter(lambda: stream.read(1024 * 1024), b''):
                    digest.update(chunk)
            item['sha256'] = digest.hexdigest()
            item['size_bytes'] = before.st_size
            if not before.st_size:
                raise ValueError('empty_file')
            if ffprobe:
                result = subprocess.run(
                    [ffprobe, '-v', 'error', '-show_entries',
                     'format=duration:stream=codec_type,codec_name,width,height,duration',
                     '-of', 'json', str(path)], capture_output=True, text=True,
                    timeout=60, check=True)
                data = json.loads(result.stdout)
                video = next((s for s in data.get('streams', [])
                              if s.get('codec_type') == 'video'), None)
                if not video:
                    raise ValueError('no_video_stream')
                duration = float(data.get('format', {}).get('duration') or video.get('duration') or 0)
                width, height = int(video.get('width') or 0), int(video.get('height') or 0)
                if not math.isfinite(duration) or duration <= 0 or width <= 0 or height <= 0:
                    raise ValueError('invalid_duration_or_dimensions')
                item.update(duration_sec=duration, width=width, height=height,
                            codec=video.get('codec_name'), inspection_status='metadata_readable')
            else:
                item['errors'].append('ffprobe_missing')
            after = path.stat()
            if (before.st_size, before.st_mtime_ns) != (after.st_size, after.st_mtime_ns):
                raise ValueError('file_changed_during_inspection')
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            item['inspection_status'] = 'unreadable'
            # Do not persist ffprobe stderr or arbitrary file contents in logs.
            item['errors'].append(str(exc) if type(exc) is ValueError else type(exc).__name__)
        return item

    relative = {}
    for source in (selected if selected is not None else [folder]):
        if source.is_symlink() or source.name.startswith('.'):
            skipped.append({'path':str(source),'reason':'hidden_or_symlink'})
            continue
        if source.is_dir():
            candidates=sorted(walk(source),key=natural_key)
        elif source.is_file() and source.suffix.lower() in VIDEO_EXTENSIONS:
            candidates=[source]
        else:
            skipped.append({'path':str(source),'reason':'not_video_candidate'})
            continue
        for path in candidates:
            if not path.is_file():
                skipped.append({'path':str(path),'reason':'not_regular_file'})
                continue
            if path in relative:
                skipped.append({'path':str(path),'reason':'overlap'})
                continue
            base=source.parent if selected is not None else folder
            relative[path]=str(path.relative_to(base))
    paths = list(relative)
    # Bound concurrent probes and outstanding work. Preserve the first path in natural order.
    with ThreadPoolExecutor(max_workers=max(1,min(4,workers))) as pool:
        for start in range(0,len(paths),64):
            for item in pool.map(probe,paths[start:start+64]):
                if item['sha256'] and item['inspection_status'] != 'unreadable':
                    item['duplicate_of'] = seen.get(item['sha256'])
                    seen.setdefault(item['sha256'], item['source_path'])
                items.append(item)
    return {'schema_version': '0.1.0', 'source_directory': str(folder) if folder else None,
            'ffprobe_available': bool(ffprobe), 'candidate_count': len(items),
            'unique_readable_count': sum(i['inspection_status'] == 'metadata_readable'
                                         and i['duplicate_of'] is None for i in items),
            'duplicate_count': sum(i['duplicate_of'] is not None for i in items),
            'items': items, 'skipped': skipped, 'scan_errors': errors,
            'note': '仅检查文件指纹与媒体元数据；不保证完整解码或平台可发布，不上传、不排期、不创建发布任务。'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('folder', help='User-specified video directory')
    parser.add_argument('--history-root', type=Path,
                        default=Path(__file__).resolve().parents[1] / '任务',
                        help='Read-only workflow history index; never a CLI state directory')
    parser.add_argument('--workers', type=int, choices=range(1,5), default=3)
    args = parser.parse_args()
    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        print(json.dumps({'error': 'directory_not_found', 'path': str(folder)}, ensure_ascii=False))
        return 2
    result = annotate_history(inspect(folder, shutil.which('ffprobe'),args.workers), args.history_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
