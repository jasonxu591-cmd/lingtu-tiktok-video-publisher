"""Read-only submission checks. No network, credentials or publish commands."""
import argparse
from collections import Counter,defaultdict
import datetime as dt
import hashlib
import json
from pathlib import Path
import sys
from zoneinfo import ZoneInfo
from inspect_media import annotate_history
from publish_view import decode_batch,display_status,run_directory,sha256

UTC=dt.timezone.utc


def minute(row):
    zone=ZoneInfo(row['timezone'])
    if (row.get('publish_options') or {}).get('publishImmediately') is True:
        return None
    local=dt.datetime.fromisoformat(row['scheduled_at'])
    if local.tzinfo is None:
        local=local.replace(tzinfo=zone)
        if local.utcoffset()!=local.replace(fold=1).utcoffset():
            raise ValueError('夏令时歧义')
    elif local.utcoffset()!=local.astimezone(zone).utcoffset():
        raise ValueError('时区与偏移不符')
    return int(local.timestamp()//60)


def slot_issues(rows,existing,now,margin=300):
    groups=defaultdict(list)
    issues=defaultdict(set)
    for i,row in enumerate(rows):
        account=(row.get('creator_username') or '').strip().lower()
        try:
            m=minute(row)
        except (KeyError,TypeError,ValueError,OverflowError):
            issues[i].add('时间或时区无效')
            continue
        if not account:
            issues[i].add('缺少账号')
        if m is not None:
            groups[account,m].append(i)
            if m*60 < now.timestamp()+max(300,margin):
                issues[i].add('上传余量不足')
        if account not in existing or not isinstance(existing[account],list):
            issues[i].add('已有排期未查全')
    occupied=set()
    for account,values in existing.items():
        if not isinstance(values,list):
            continue
        for value in values:
            instant=dt.datetime.fromisoformat(value.replace('Z','+00:00'))
            if instant.tzinfo is None:
                raise ValueError('已有排期缺少偏移')
            occupied.add((account,int(instant.timestamp()//60)))
    for key,indices in groups.items():
        for i in indices:
            if len(indices)>1:
                issues[i].add('同账号同一分钟')
            if key in occupied:
                issues[i].add('与已有排期冲突')
    return {i:sorted(v) for i,v in issues.items()}


def review_digest(batch,rows):
    # Preserve all business fields. Exclude only transient dry-run diagnostics.
    cache={}
    def content(name):
        if name not in cache:
            p=Path(name)
            if not p.is_absolute() or not p.is_file() or p.is_symlink():
                raise ValueError('源文件或封面不可用')
            cache[name]=sha256(p)
        return cache[name]
    h=hashlib.sha256(batch.encode())
    for row in rows:
        stable={k:v for k,v in row.items() if k not in ('errors','warnings','valid','status')}
        cover=(row.get('publish_options') or {}).get('coverFile')
        fields=[stable,content(row['video_file']),content(cover) if cover else None]
        h.update(json.dumps(fields,sort_keys=True,ensure_ascii=False,separators=(',',':')).encode())
    return h.hexdigest(),cache


def recovery(row):
    state=display_status(row)
    if state=='提交前失败' and not row.get('post_id') and not row.get('refresh_error'):
        return '仅原批次核实后可重试'
    if state in ('发布失败','预审失败'):
        return '查失败原因，处理原任务'
    if state=='待核实':
        return '暂停重发，核对原任务'
    if state=='未尝试':
        return '核对原批次剩余项'
    if state=='已取消':
        return '已取消，不自动恢复'
    if state=='已发布':
        return '已完成，不重复提交'
    return '已提交，只查进度'


def preflight(folder,payload,checks,now):
    batch,rows=decode_batch(payload)
    state=json.loads((folder/'执行状态.json').read_text(encoding='utf-8'))
    manifest=json.loads((folder/'素材清单.json').read_text(encoding='utf-8'))
    confirmation=state.get('confirmation') or {}
    data=payload['data']
    errors=[]
    if ('entries' in data or data.get('invalid') or data.get('dry_run_invalid') or
        any(r.get('errors') or r.get('valid') is False or r.get('post_id') for r in rows)):
        errors.append('预览无效或已提交')
    if (batch not in state['cli']['batch_ids'] or confirmation.get('confirmed') is not True
        or confirmation.get('batch_id')!=batch or confirmation.get('invalidated_at')
        or not confirmation.get('confirmed_at') or not confirmation.get('preview_displayed_at')):
        errors.append('缺少当前批次完整确认')
    if (state.get('stage') in ('submitting','submitted_pending_status','awaiting_platform')
        or state.get('status')=='completed' or state.get('items') or
        any(state.get('submission_counts',{}).get(k) for k in ('submitted','unknown','failed_before_submission'))):
        errors.append('已进入提交或恢复阶段，先查原批次')
    digest,cache=review_digest(batch,rows)
    if digest!=confirmation.get('review_digest'):
        errors.append('预览或素材已变更，重新确认')
    inventory={x['source_path']:x for x in manifest['items']}
    history=annotate_history(manifest,folder.parent,exclude_run=folder)
    if history['history_errors']:
        errors.append('历史索引不完整')
    issues=slot_issues(rows,checks.get('occupied',{}),now,checks.get('margin_seconds',300))
    for i,row in enumerate(rows):
        reasons=issues.get(i,[])
        item=inventory.get(row['video_file'])
        if not item or item.get('inspection_status')!='metadata_readable' or item.get('sha256')!=cache[row['video_file']]:
            reasons.append('素材与检查清单不符')
        elif item['blocked_from_new_batch']:
            reasons.append('命中历史，禁止换批重发')
        if row.get('platform') not in ('tiktok_business','tiktok_shop'):
            reasons.append('发布方式无效')
        if row.get('platform')=='tiktok_shop' and (not row.get('product_id') or checks.get('products_verified') is not True):
            reasons.append('商品尚未核实')
        if reasons:
            errors.append('第 '+str(row.get('index',i+1))+' 条 · '+'、'.join(reasons))
    for k,msg in [('accounts_verified','账号及权限'),('quota_verified','额度'),('settings_verified','配置'),('scope_verified','分配与重复使用范围')]:
        if checks.get(k) is not True:
            errors.append(msg+'尚未核实')
    return dict(ok=not errors,total=len(rows),issues=errors)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--run',required=True)
    args=parser.parse_args()
    folder=run_directory(Path(__file__).resolve().parents[2],args.run)
    request=json.load(sys.stdin)
    result=preflight(folder,request['preview'],request['checks'],dt.datetime.now(UTC))
    print(json.dumps(result,ensure_ascii=False))
    return 0 if result['ok'] else 2


if __name__=='__main__':
    try:
        sys.exit(main())
    except (ValueError,KeyError,TypeError,AttributeError,OSError,OverflowError):
        sys.exit('预检数据缺失或文件不可读，停止提交')
