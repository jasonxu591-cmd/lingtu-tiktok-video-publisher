"""Local-only suggestions. No CLI calls or durable posting parameters."""
from collections import Counter,defaultdict
from pathlib import PurePosixPath
import re
from assist import slots,validate


def select(data):
    """Stable preview IDs; never interpret an invalid range as the entire batch."""
    available=data['ids']
    if len(set(available))!=len(available):
        raise ValueError('编号重复')
    chosen=set()
    for part in re.split('[,，、]',data['range']):
        match=re.fullmatch(r'\s*第?\s*#?(\d+)\s*(?:条?\s*(?:-|–|—|到|至|~)\s*第?\s*#?(\d+))?\s*条?\s*',part)
        if not match:
            raise ValueError('范围无效')
        start=int(match[1])
        end=int(match[2] or start)
        if start>end or end-start>=len(available):
            raise ValueError('范围越界')
        chosen.update(range(start,end+1))
    if not chosen.issubset(available):
        raise ValueError('包含不存在的编号')
    return [i for i in available if i in chosen]


def folders(path):
    names=set()
    products=set()
    for part in PurePosixPath(path.replace('\\','/')).parts[:-1]:
        if part.startswith('@'):
            names.add(part[1:].lower())
        pid=re.fullmatch(r'(?:商品ID|PID)[ _-]?(\d+)',part,re.I)
        if pid:
            products.add(pid[1])
        elif part.isdigit() and len(part)>=8:
            products.add(part)
    return names,products


def arrange(d):
    p=dict(d['settings'])
    p.pop('group',None)
    validate(p)
    accounts=[a.lower() for a in p.get('accounts',[])]
    if not accounts or (len(accounts)>1 and 'distribution' not in p) or not p.get('platform'):
        raise ValueError('请补齐账号、分配方式和带货选择')
    auth={a.lower() for a in d['verified_accounts']}
    if not set(accounts)<=auth:
        raise ValueError('账号缺失、暂停或未授权，不能自动改发其他账号')
    occupied={k.lower():v for k,v in d['occupied'].items()}
    if d.get('checked') is not True or any(not isinstance(occupied.get(a),list) for a in accounts):
        raise ValueError('已有排期未查全')
    if p.get('existing')=='append' and d.get('tail_checked') is not True:
        raise ValueError('尚未查全每个账号最后一条活动排期')
    fixed,loose,review=[],[],[]
    counts=Counter()
    seen=set()
    items=d['items']
    for index,item in enumerate(items,1):
        if item.get('blocked_from_new_batch') is not False or item.get('inspection_status')!='metadata_readable' or not item.get('library_relative'):
            review.append([index,'历史、入库或文件状态需核实'])
            continue
        key=item['sha256']
        if not key or key in seen or item.get('duplicate_of'):
            review.append([index,'重复来源，核对复用意图'])
            continue
        seen.add(key)
        names,pids=folders(item['relative_path'])
        if len(names)>1 or names-set(accounts) or (names and len(accounts)>1 and p.get('distribution')=='all'):
            review.append([index,'目录账号与分组或分发方式冲突'])
            continue
        if len(pids)>1 or (pids and p['platform']!='tiktok_shop'):
            review.append([index,'商品目录与发布要求冲突'])
            continue
        pid=next(iter(pids),None)
        if not names and p.get('distribution')!='all':
            loose.append((index,pid))
        else:
            for a in accounts:
                if not names or a in names:
                    fixed.append((index,a,pid))
                    counts[a]+=1
    for index,pid in loose:
        a=min(accounts,key=lambda k:counts[k])
        counts[a]+=1
        fixed.append((index,a,pid))
    assignments=defaultdict(list)
    for index,a,pid in sorted(fixed):
        if p['platform']=='tiktok_shop':
            verified=d.get('verified_products',{}).get(a,{})
            product=verified.get(str(index))
            if not product or (pid and str(product)!=pid):
                review.append([index,'请核对 @'+a+' 商品 '+(pid or '未指定')])
                continue
        assignments[a].append(index)
    by_account={}
    for a,indices in assignments.items():
        req={k:p[k] for k in ('timezone','times','per_day','existing')}
        result=slots(dict(req,occupied=occupied[a],checked=True,tail_checked=d.get("tail_checked"),count=len(indices),
                          start=d['start'],end=d['end'],earliest=d['earliest']))
        times=result['suggestions']
        by_account[a]=dict(numbers=indices[:len(times)],times=times,remaining=indices[len(times):])
    return dict(accounts=by_account,review=review,total=sum(len(x['numbers']) for x in by_account.values()),
                remaining=sum(len(x['remaining']) for x in by_account.values()))
