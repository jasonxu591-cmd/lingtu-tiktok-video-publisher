#!/usr/bin/env python3
"""Shared read-only decoding of actual CLI preview/status output. No publish requests."""
import hashlib
from pathlib import Path


def decode_batch(payload):
    if payload.get('ok') is not True:
        raise ValueError('CLI未返回ok=true，不能生成预览或归档')
    data = payload.get('data', {})
    batch = data.get('batch')
    rows = data.get('rows', data.get('entries'))
    if not isinstance(batch, str) or not batch or not isinstance(rows, list) or not rows:
        raise ValueError('缺少真实batch或完整条目，不能用本地摘要重建')
    if any(not isinstance(row, dict) for row in rows):
        raise ValueError('无效条目')
    if data.get('total') is not None and data['total'] != len(rows):
        raise ValueError('CLI返回条目不完整，不能以部分预览确认整批')
    return batch, rows


def run_directory(root, run_id):
    if not run_id or Path(run_id).name != run_id or run_id in ('.', '..'):
        raise ValueError('无效执行编号')
    folder = root / '.workflow' / '任务' / run_id
    if not folder.is_dir():
        raise ValueError('执行记录不存在')
    return folder


def sha256(path):
    digest = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b''):
            digest.update(chunk)
    return digest.hexdigest()
