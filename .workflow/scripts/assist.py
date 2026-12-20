"""Local preference storage and in-memory suggestions. No publishing commands."""
import argparse
import datetime as dt
import json
from pathlib import Path
import re
import sys
from zoneinfo import ZoneInfo


def validate(p):
    choices = {'platform': ('tiktok_business','tiktok_shop'), 'distribution':('all','distribute'),
               'music':('original','recommend','none','favorites','local'), 'cover':('first','recommend'),
               'existing':('fill','skip_day','append'), 'product':('recommend',)}
    allowed = set(choices) | {'accounts','group','timezone','times','language','per_day'}
    if not isinstance(p,dict) or not p or set(p)-allowed:
        raise ValueError('只保存可复用偏好')
    for k,v in p.items():
        if k in choices and v not in choices[k]:
            raise ValueError(k)
    if 'timezone' in p:
        ZoneInfo(p['timezone'])
    if 'language' in p and not re.fullmatch(r'[\w -]{1,32}',p['language']):
        raise ValueError('language')
    if 'group' in p:
        name_ok(p['group'])
        if 'accounts' in p:
            raise ValueError('账号组和逐个账号不能同时保存')
    a = p.get('accounts',[])
    if not isinstance(a,list) or any(not re.fullmatch(r'[A-Za-z0-9_.-]{1,64}',x) for x in a) or len(set(x.casefold() for x in a))!=len(a):
        raise ValueError('accounts')
    times = p.get('times',[])
    if not isinstance(times,list) or any(not re.fullmatch(r'(?:[01]\d|2[0-3]):[0-5]\d',t) for t in times) or len(set(times))!=len(times):
        raise ValueError('times')
    if 'per_day' in p and (type(p['per_day'])!=int or p['per_day']<1):
        raise ValueError('per_day')
    return p


def name_ok(name):
    if not isinstance(name,str) or not 1<=len(name)<=48 or name.strip()!=name or not name.isprintable():
        raise ValueError('请指定有效的名称')
    return name


def preferences(file, op, name=None, data=None):
    """Read legacy flat preferences. Only migrate on an explicit write."""
    raw=json.loads(file.read_text(encoding='utf-8')) if file.exists() else {}
    db=raw if raw.get('schema')=='plans-v2' else dict(schema='plans-v2',plans=raw,groups={},default=None)
    saved,groups=db['plans'],db['groups']
    if op=='list':
        return list(saved)
    if op=='overview':
        return dict(default=db['default'],plans=list(saved),groups=groups)
    if op=='resolve':
        key=name or db['default']
        if key is None:
            return dict(plan=None,settings={})
        plan=dict(validate(saved[key]))
        if 'group' in plan:
            plan['accounts']=groups[plan['group']]
        return dict(plan=key,settings=plan)
    if op!='unset-default':
        name_ok(name)
    if op=='get':
        return validate(saved[name])
    if op=='set-default':
        validate(saved[name])
        db['default']=name
    elif op=='unset-default':
        db['default']=None
    elif op in ('group-save','group-update','group-delete'):
        if op=='group-save' and name in groups:
            raise ValueError('已有同名账号组')
        if op!='group-save' and name not in groups:
            raise ValueError('找不到账号组')
        linked=[key for key,p in saved.items() if p.get('group')==name]
        if op=='group-delete':
            if linked:
                raise ValueError('仍有方案使用该账号组，请先修改关联方案')
            del groups[name]
        else:
            if not isinstance(data,list) or not data:
                raise ValueError('账号组不能为空')
            groups[name]=validate({'accounts':data})['accounts']
    elif op=='delete':
        del saved[name]
        if name==db['default']:
            db['default']=None
    elif op in ('save','update'):
        if (op=='save') == (name in saved):
            raise ValueError('方案已存在或更新目标不存在')
        p=validate(data)
        if 'group' in p and p['group'] not in groups:
            raise ValueError('找不到账号组')
        saved[name]=p
    else:
        raise ValueError('未知偏好操作')
    from intake import atomic_write
    atomic_write(file,json.dumps(db,ensure_ascii=False,indent=2)+'\n')
    return list(saved) if op in ('save','update','delete') else dict(default=db['default'],plans=list(saved),groups=groups)


def slots(d):
    """One account per request. Occupied instants must include offsets."""
    if d.get('existing')=='append' and d.get('tail_checked') is not True:
        raise ValueError('续排需要核实最后一条排期')
    if d.get('checked') is not True or not isinstance(d.get('occupied'),list):
        raise ValueError('已有排期未查全')
    validate({k:d[k] for k in ('timezone','times','per_day','existing')})
    zone=ZoneInfo(d['timezone'])
    def instant(s):
        t=dt.datetime.fromisoformat(s.replace('Z','+00:00'))
        if t.tzinfo is None:
            raise ValueError('已有排期和最早时间必须带偏移')
        return t.astimezone(zone)
    earliest=instant(d['earliest'])
    busy=[instant(x) for x in d['occupied']]
    last=max((x.timestamp() for x in busy),default=None) if d['existing']=='append' else None
    day,end=map(dt.date.fromisoformat,(d['start'],d['end']))
    if day>end or type(d['count'])!=int or d['count']<1 or not d['times']:
        raise ValueError('请检查日期、条数与候选时刻')
    result, skipped=[],[]
    if last is not None:
        day=max(day,dt.datetime.fromtimestamp(last,zone).date())
    while day<=end and len(result)<d['count']:
        today=[b.strftime('%H:%M') for b in busy if b.date()==day]
        room=d['per_day']-len(today)
        if today and d['existing']=='skip_day':
            room=0
        if room<=0:
            skipped.append([str(day),'已有排期'])
        for clock in sorted(d['times']):
            if room<=0 or len(result)>=d['count']:
                break
            at=dt.datetime.combine(day,dt.time.fromisoformat(clock),tzinfo=zone)
            why=None
            if at.utcoffset()!=at.replace(fold=1).utcoffset():
                why='夏令时跳过或重叠'
            elif at.timestamp()<earliest.timestamp():
                why='上传时间不足'
            elif last is not None and at.timestamp()<=last:
                why='只在最后一条之后续排'
            elif clock in today:
                why='该分钟已占用'
            if why:
                skipped.append([str(day)+' '+clock,why])
                continue
            result.append(at.isoformat(timespec='minutes'))
            room-=1
        if day==end: break
        day+=dt.timedelta(days=1)
    return {'suggestions':result,'remaining':d['count']-len(result),'skipped':skipped}


def products(d):
    """Candidates only. The caller checks content, account and product identity."""
    catalog={str(p['id']):p['title'] for p in d['products'] if p['account']==d['account']}
    hints={str(i) for i in d.get('ids',[]) if i}
    hints.update(re.findall(r'(?<!\d)\d{8,}(?!\d)',d.get('relative_path','')))
    matches=sorted(hints & catalog.keys())
    if matches:
        return {'candidates':matches,'basis':'编号线索','conflict':len(hints)>1}
    terms={k.casefold() for k in d.get('keywords',[]) if len(k.strip())>=2}
    scores={k:sum(t in title.casefold() for t in terms) for k,title in catalog.items()}
    return {'candidates':sorted((k for k in catalog if scores[k]),key=lambda k:-scores[k])[:3],
            'basis':'关键词建议','conflict':bool(hints)}


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('op',choices=['list','get','save','update','delete','overview','resolve','set-default','unset-default','group-save','group-update','group-delete','slots','products','arrange','range'])
    parser.add_argument('name',nargs='?')
    args=parser.parse_args()
    data=json.load(sys.stdin) if args.op in ('slots','products','save','update','group-save','group-update','arrange','range') else None
    if args.op in ('arrange','range'):
        from planning import arrange,select
        result=(arrange if args.op=='arrange' else select)(data)
    elif args.op in ('slots','products'):
        result={'slots':slots,'products':products}[args.op](data)
    else:
        file=Path(__file__).resolve().parents[1]/'配置/我的发布偏好.json'
        result=preferences(file,args.op,args.name,data)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    try:
        main()
    except (ValueError,KeyError,TypeError,AttributeError,OSError) as exc:
        sys.exit('请核对输入或本地偏好文件：'+str(exc))
