#!/usr/bin/env python3
"""Read-only inventory. This does not validate TikTok eligibility or publish."""
import argparse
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


def annotate_history(result, runs):
    """Conservative local index; the CLI remains the authority for submission."""
    by_hash, history_errors = {}, []
    for state_path in sorted(runs.glob('*/执行状态.json')):
        try:
            state = json.loads(state_path.read_text(encoding='utf-8'))
            manifest = state_path.with_name('素材清单.json')
            inventory = json.loads(manifest.read_text(encoding='utf-8')) if manifest.exists() else {}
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
                    classification = 'published' if platform in ('SUCCESS', 'COMPLETED') else 'submitted'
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
            for item in inventory.get('items', []):
                digest = item.get('sha256')
                if digest and digest not in indexed:
                    by_hash.setdefault(digest, []).append({
                        'run_id': state.get('run_id') or state_path.parent.name,
                        'classification': classification, 'batch_id': batches[0] if len(batches) == 1 else None,
                        'post_id': None, 'platform_status': None})
        except (OSError, ValueError, AttributeError, TypeError):
            history_errors.append({'path': str(state_path), 'error': 'history_unreadable'})
    blocked = 0
    for item in result['items']:
        history = by_hash.get(item.get('sha256'), [])
        blockers = [r for r in history if r['classification'] in
                    ('published', 'submitted', 'unknown_submission', 'unresolved_history')]
        item['history'] = history
        item['blocked_from_new_batch'] = bool(blockers or history_errors)
        item['history_status'] = ('requires_cli_review' if blockers or history_errors else
                                  'seen_not_submitted' if history else 'not_found_in_local_history')
        blocked += int(item['blocked_from_new_batch'])
    result['history_blocked_count'] = blocked
    result['history_errors'] = history_errors
    result['history_note'] = ('本地记录仅为索引；已提交、状态未知或历史损坏的素材不得另建批次重发。'
                              '本地无记录不证明未发布；跨设备或CLI状态缺失时需先核对原CLI记录。')
    return result


def inspect(folder, ffprobe):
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

    for path in sorted(walk(folder), key=natural_key):
        item = {'source_path': str(path), 'relative_path': str(path.relative_to(folder)),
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
            previous = seen.get(item['sha256'])
            item['duplicate_of'] = previous
            if previous is None:
                seen[item['sha256']] = str(path)
        except (OSError, ValueError, subprocess.SubprocessError) as exc:
            item['inspection_status'] = 'unreadable'
            # Do not persist ffprobe stderr or arbitrary file contents in logs.
            item['errors'].append(str(exc) if type(exc) is ValueError else type(exc).__name__)
        items.append(item)
    return {'schema_version': '0.1.0', 'source_directory': str(folder),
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
    args = parser.parse_args()
    folder = Path(args.folder).expanduser().resolve()
    if not folder.is_dir():
        print(json.dumps({'error': 'directory_not_found', 'path': str(folder)}, ensure_ascii=False))
        return 2
    result = annotate_history(inspect(folder, shutil.which('ffprobe')), args.history_root)
    print(json.dumps(result, ensure_ascii=False, indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())
