"""Import explicit local video or photo paths only. No login, remote checks or task submission."""
import argparse
from contextlib import contextmanager
import datetime as dt
import json
import os
from pathlib import Path
import shutil
import sys
import tempfile
from zoneinfo import ZoneInfo

from photos import albums,store_album
from inspect_media import inspect, annotate_history
from publish_view import sha256,run_directory

ROOT=Path(__file__).resolve().parents[2]


def safe_inputs(root,paths):
    if not paths:
        raise ValueError('没有收到本次路径，不能改扫其他目录')
    protected=[root/n for n in ('素材库','已发布','.workflow','.lingtu','输出')]
    result=[]
    for arg in paths:
        if not str(arg).strip():
            raise ValueError('路径不能为空')
        path=Path(arg).expanduser().absolute()
        if not path.exists() or path.is_symlink():
            raise ValueError('路径不可读或是符号链接：'+path.name)
        path=path.resolve(strict=True)
        if any(path.is_relative_to(d) or d.is_relative_to(path) for d in protected):
            raise ValueError('请指定原片或具体素材目录，不能导入工作流根目录、素材库或归档目录')
        result.append(path)
    return result


def library_index(runs,library):
    index={}
    for manifest in sorted(runs.glob('*/素材清单.json')):
        try:
            entries=json.loads(manifest.read_text(encoding='utf-8')).get('items',[])
            for item in entries:
                stored=item.get('library_relative')
                if not stored:
                    continue
                if item.get('media_type')=='photo':
                    stored=str(Path(stored).parent)
                path=library/stored
                if (path.is_dir() if item.get('media_type')=='photo' else path.is_file()) and not path.is_symlink() and path.resolve()==path and path.is_relative_to(library):
                    index.setdefault(item['sha256'],path)
        except (ValueError,OSError,TypeError,KeyError,AttributeError):
            raise ValueError('素材库索引不完整，停止写入') from None
    return index


def copy_verified(src,dest,digest):
    dest.parent.mkdir(parents=True,exist_ok=True)
    if dest.parent.resolve()!=dest.parent or dest.is_symlink():
        raise ValueError('素材库路径不可用')
    if dest.exists():
        if not dest.is_file() or sha256(dest)!=digest:
            raise ValueError('目标内容不符，未覆盖已有文件')
        return False
    if src.is_symlink() or not src.is_file():
        raise ValueError('原片不可用')
    created=False
    try:
        with src.open('rb') as original,dest.open('xb') as target:
            created=True
            shutil.copyfileobj(original,target,1024*1024)
            target.flush()
            os.fsync(target.fileno())
        if sha256(dest)!=digest or sha256(src)!=digest:
            raise ValueError('原片变更或复制校验失败')
    except BaseException:
        if created:
            dest.unlink(missing_ok=True)
        raise
    return True


def atomic_write(path,content):
    with tempfile.NamedTemporaryFile(mode='w',dir=path.parent,encoding='utf-8',delete=False) as f:
        tmp=Path(f.name)
        f.write(content)
        f.flush()
        os.fsync(f.fileno())
    try:
        tmp.replace(path)
    finally:
        tmp.unlink(missing_ok=True)


@contextmanager
def exclusive(root):
    # OS lock is released on exit, including an interrupted local import.
    with (root/'.workflow/导入.lock').open('a+b') as lock:
        if os.name=='nt':
            import msvcrt
            lock.seek(0)
            msvcrt.locking(lock.fileno(),msvcrt.LK_NBLCK,1)
        else:
            import fcntl
            fcntl.flock(lock,fcntl.LOCK_EX|fcntl.LOCK_NB)
        yield


def collect(root,paths,run=None,photo=False,platform=None,ordered=False):
    paths=safe_inputs(root,paths)
    runs=root/'.workflow/任务'
    library=root/'素材库'
    if library.is_symlink():
        raise ValueError('素材库不能是符号链接')
    folder=run_directory(root,run) if run else None
    if folder:
        if folder.resolve()!=folder:
            raise ValueError('执行目录不可用')
        state=json.loads((folder/'执行状态.json').read_text(encoding='utf-8'))
        manifest=folder/'素材清单.json'
        prior=json.loads(manifest.read_text(encoding='utf-8'))
        if (state.get('run_id')!=run or state.get('stage')!='inspect' or state.get('items')
            or state.get('cli',{}).get('batch_ids') or state.get('confirmation',{}).get('confirmed')
            or prior.get('items') or prior.get('scanned_at')):
            raise ValueError('仅允许写入新的检查记录，原执行不可重写')
    if ordered and not photo:
        raise ValueError('--ordered 仅用于图文')
    data=albums(paths,platform,ordered) if photo else inspect(None,shutil.which('ffprobe'),selected=paths)
    annotate_history(data,runs,exclude_run=folder)
    if data['history_errors']:
        raise ValueError('历史执行索引损坏，未写入素材库')
    if data['scan_errors']:
        raise ValueError('有文件夹读取失败，未写入素材库')
    index=library_index(runs,library)
    data['scanned_at']=dt.datetime.now(ZoneInfo('Asia/Shanghai')).isoformat(timespec='seconds')
    data['input_paths']=[str(p) for p in paths]
    stats=dict(copied=0,reused=0,duplicates=0,unreadable=0,would_copy=0,history_blocked=0,eligible=0)
    imported={}
    reserved=set()
    for item in data['items']:
        source=Path(item['source_path'])
        digest=item['sha256']
        item['original_path']=str(source)
        if item['inspection_status']!='metadata_readable':
            stats['unreadable']+=1
            continue
        if photo:
            if digest in imported:
                action='duplicates'
            else:
                stats['history_blocked' if item['blocked_from_new_batch'] else 'eligible']+=1
                action='reused' if digest in index else ('copied' if folder else 'would_copy')
            directory=index.get(digest) or (library/run/'图文'/digest if folder else None)
            if directory:
                if directory.resolve()!=directory:
                    raise ValueError('图文目录异常')
                if digest in index or digest in imported:
                    for i,im in enumerate(item['images'],1):
                        files=list(directory.glob(f'{i:02d}.*'))
                        if len(files)!=1 or files[0].is_symlink() or sha256(files[0])!=im['sha256']:
                            raise ValueError('已有图文副本缺失或被修改')
                        im.update(source_path=str(files[0]),library_relative=files[0].relative_to(library).as_posix())
                if action=='copied':
                    store_album(item,library,directory,copy_verified)
                item.update(source_path=item['images'][0]['source_path'],library_relative=item['images'][0]['library_relative'])
            imported[digest]=directory
            stats[action]+=1
            item['import_action']=action
            continue
        if digest in imported:
            dest=imported[digest]
            action='duplicates'
        else:
            if item['blocked_from_new_batch']:
                stats['history_blocked']+=1
            else:
                stats['eligible']+=1
            if digest in index:
                dest=index[digest]
                if sha256(dest)!=digest:
                    raise ValueError('已有副本被改动，暂停复用')
                action='reused'
            elif folder:
                rel=Path(item['relative_path'])
                if rel.is_absolute() or '..' in rel.parts:
                    raise ValueError('无效的子目录')
                dest=library/run/rel
                if str(dest).casefold() in reserved:
                    dest=library/run/('同名_'+digest[:16])/rel
                reserved.add(str(dest).casefold())
                if any(p.is_symlink() for p in dest.parents if p.is_relative_to(library)):
                    raise ValueError('目标目录存在符号链接')
                action='copied' if copy_verified(source,dest,digest) else 'reused'
            else:
                dest=None
                action='would_copy'
            imported[digest]=dest
        stats[action]+=1
        item['import_action']=action
        if dest:
            item['source_path']=str(dest)
            item['library_relative']=dest.relative_to(library).as_posix()
    data['intake']=stats
    if folder:
        atomic_write(manifest,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return data


def main():
    parser=argparse.ArgumentParser(description=__doc__)
    modes=parser.add_mutually_exclusive_group(required=True)
    modes.add_argument('--run')
    modes.add_argument('--check',action='store_true')
    parser.add_argument('--brief',action='store_true',help='只返回计数和前十个需核对编号')
    parser.add_argument('--photo',action='store_true')
    parser.add_argument('--ordered',action='store_true',help='按传入顺序合为一篇')
    parser.add_argument('--platform',choices=['tiktok_business','tiktok_shop'])
    parser.add_argument('paths',nargs='+')
    args=parser.parse_args()
    options=dict(photo=args.photo,platform=args.platform,ordered=args.ordered)
    if args.check:
        data=collect(ROOT,args.paths,**options)
    else:
        with exclusive(ROOT):
            data=collect(ROOT,args.paths,args.run,**options)
    summary={k:data[k] for k in ('intake','candidate_count','skipped','scanned_at')}
    if args.brief:
        summary['skipped']=len(data['skipped'])
        summary['review']=data['review_summary']
        summary['attention']=[i for i,v in enumerate(data['items'],1) if v.get('blocked_from_new_batch') or v.get('errors') or v.get('duplicate_of') or v.get('repeated_images')][:10]
    elif args.photo:
        summary['albums']=[{k:x.get(k) for k in ('originals','errors','history_status','duplicate_of','repeated_images')} for x in data['items']]
    print(json.dumps(summary,ensure_ascii=False))


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,TypeError) as exc:
        sys.exit('本地导入停止：'+str(exc))
