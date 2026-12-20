"""Read the relevant sections only. No changes to the originals or CLI state."""
import argparse
from collections import Counter
import json
from pathlib import Path
import re
import sys

from publish_view import decode_batch,display_status

ROOT=Path(__file__).resolve().parents[2]
# Workflow numbered sections, then local-tool headings.
TOPICS={
    'start':('0',[]),
    'media':('0.1 1',['V0.6','V0.8']),
    'photo':('0.2',['V0.7']),
    'music':('0.2',['V0.7','V0.8']),
    'accounts':('0.1 2',['V0.8']),
    'products':('3',['V0.8']),
    'schedule':('4',['默认方案、账号组和三种排期','V0.8']),
    'settings':('5',[]),
    'preview':('6',['HTML预览','V0.3']),
    'publish':('6 7 8 9 10',['V0.5','成功归档']),
    'recover':('7 8 9 10',['V0.5','成功归档']),
    'analysis':('1.1',['V0.4']),
    'plans':('0',['默认方案、账号组和三种排期']),
    'rehearse':('0.1 1',['V0.5','V0.8']),
    'dashboard':('10',[]),
}


def guide(topics,root=ROOT):
    wanted=set()
    tools=set()
    for t in topics:
        nums,heads=TOPICS[t]
        wanted.update(nums.split())
        tools.update(heads)
    parts=[]
    for name,keys in [('工作流说明.md',wanted),('本地工具说明.md',tools)]:
        if not keys:
            continue
        source=(root/'.workflow'/name).read_text()
        for block in re.split(r'(?m)(?=^## )',source):
            if not block.startswith('## '):
                continue
            key=block.splitlines()[0][3:].split()[0].rstrip('.')
            if key in keys:
                parts.append(block.rstrip())
                keys.remove(key)
        if keys:
            raise ValueError('章节已变动，需读取原文：'+name)
    return '\n\n'.join(parts)


def status(payload):
    batch,rows=decode_batch(payload)
    if 'entries' not in payload['data']:
        raise ValueError('需提供原批次状态，不能使用预览')
    failed=bool(payload['data'].get('refresh_error'))
    counts=Counter()
    issues=[]
    for i,row in enumerate(rows,1):
        state=display_status(dict(row,refresh_error=True) if failed else row)
        counts[state]+=1
        if state in ('待核实','提交前失败','发布失败','预审失败','未尝试') or row.get('errors'):
            issues.append(row.get('index',i))
    return dict(batch=batch,count=len(rows),states=counts,attention=len(issues),first=issues[:10])


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('topics',nargs='+',choices=[*TOPICS,'status'])
    args=parser.parse_args()
    if args.topics==['status']:
        print(json.dumps(status(json.load(sys.stdin)),ensure_ascii=False))
    else:
        if 'status' in args.topics:
            parser.error('status 单独使用')
        print(guide(args.topics))
