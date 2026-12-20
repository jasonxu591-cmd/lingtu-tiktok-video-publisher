"""Offline audio library and optional video soundtrack copies. No API writes."""
import argparse
import json
import math
from pathlib import Path
import subprocess
import sys
import tempfile

from intake import ROOT, safe_inputs, exclusive, atomic_write, copy_verified
from inspect_media import annotate_history, natural_key
from publish_view import sha256, run_directory

EXT={'.mp3','.wav','.m4a','.aac','.flac','.ogg','.opus'}
LIMIT=['-protocol_whitelist','file,pipe']


def selection(song,platform,media_type,original=None,gain=None):
    """Map an already verified account-specific track to CLI musicInfo, never copy URLs."""
    if platform not in ('tiktok_business','tiktok_shop') or media_type not in ('photo','video'):
        raise ValueError('未知发布场景')
    business=platform=='tiktok_business'
    key=song.get('musicSoundId') if business else song.get('id') or song.get('musicId')
    if not key or not str(key).strip() or '/' in str(key):
        raise ValueError('没有当前平台可用的曲目 ID')
    result={'id':str(key)}
    for name,alt in [('title','musicSoundName'),('author','musicSoundArtist'),('duration','durationSec')]:
        value=song.get(name) or song.get(alt)
        if value:
            result[name]=str(value)
    if gain is not None or original is not None:
        if not business or media_type!='video':
            raise ValueError('所选平台或图文不支持视频音量设置')
        for k,v in [('musicSoundVolume',gain),('videoOriginalSoundVolume',original)]:
            if type(v)!=int or not 0<=v<=100:
                raise ValueError('需提供两个 0～100 的音量')
            result[k]=v
    return result


def probe(path):
    result=subprocess.run(['ffprobe','-v','error',*LIMIT,'-show_entries',
        'stream=codec_type,duration:format=duration','-of','json',str(path)],
        capture_output=True,check=True,timeout=60)
    data=json.loads(result.stdout)
    streams=data.get('streams',[])
    seconds=float(data['format'].get('duration',0))
    if not math.isfinite(seconds) or seconds<=0:
        raise ValueError('时长异常')
    return seconds, {s['codec_type'] for s in streams}


def tracks(root, inputs=(), skipped=None):
    library=root/'素材库'/'音乐'
    if library.is_symlink() or library.resolve()!=library:
        raise ValueError('音乐库路径异常')
    existing={}
    for f in sorted(library.glob('*/*')):
        if f.is_symlink() or f.resolve()!=f or not f.is_file() or sha256(f)!=f.parent.name:
            raise ValueError('音乐库文件已变化')
        existing[f.parent.name]=f
    paths=[]
    if skipped is None:
        skipped=[]
    def walk(p):
        if p.is_symlink() or p.name.startswith('.'):
            skipped.append(str(p))
            return
        if p.is_dir():
            for child in sorted(p.iterdir(),key=natural_key):
                walk(child)
        elif p.suffix.lower() in EXT and p.is_file():
            paths.append(p)
        else:
            skipped.append(str(p))
    if inputs:
        for p in safe_inputs(root,inputs):
            walk(p)
        if not paths:
            raise ValueError('没有可导入的本地音乐')
    else:
        paths=list(existing.values())
    result=[]
    for p in paths:
        digest=sha256(p)
        duration,kinds=probe(p)
        if 'audio' not in kinds:
            raise ValueError('文件无音轨：'+p.name)
        dest=existing.get(digest,library/digest/p.name)
        copied=copy_verified(p,dest,digest) if inputs else False
        existing[digest]=dest
        result.append(dict(path=str(dest),seconds=round(duration,2),copied=copied,original=str(p)))
    return result


def mix_file(src,audio,dest,original,gain,offset):
    duration,kinds=probe(src)
    seconds,sounds=probe(audio)
    if ('video' not in kinds or 'audio' not in sounds or not 0<=offset<seconds or
        not 0<=original<=100 or not 0<gain<=100):
        raise ValueError('核对输入、音乐起点和音量百分比')
    filters=f'[1:a:0]volume={gain/100},apad[bg];'
    if 'audio' in kinds and original:
        filters+=f'[0:a:0]volume={original/100}[src];[src][bg]amix=inputs=2:duration=longest:normalize=0,alimiter=limit=0.96:level=0[out]'
    else:
        filters+='[bg]anull[out]'
    with tempfile.TemporaryDirectory(dir=dest.parent) as tmp:
        target=Path(tmp)/'mix.mp4'
        subprocess.run(['ffmpeg','-nostdin','-v','error',*LIMIT,'-i',str(src),
            *LIMIT,'-ss',str(offset),'-i',str(audio),'-filter_complex',filters,
            '-map','0:v:0','-map','[out]','-t',str(duration),'-c:v','copy','-c:a','aac',
            '-movflags','+faststart',str(target)],capture_output=True,check=True,timeout=1800)
        length,streams=probe(target)
        if not {'video','audio'}<=streams or abs(duration-length)>0.25:
            raise ValueError('配乐副本时长或音轨异常')
        digest=sha256(target)
        copy_verified(target,dest,digest)
    return digest


def mix(root,run,indices,track,original,gain,offset):
    folder=run_directory(root,run)
    state=json.loads((folder/'执行状态.json').read_text())
    manifest=folder/'素材清单.json'
    data=json.loads(manifest.read_text())
    if (folder.resolve()!=folder or manifest.is_symlink() or state.get('run_id')!=run or
        state.get('stage')!='inspect' or state.get('items') or state.get('cli',{}).get('batch_ids')
        or state.get('confirmation',{}).get('confirmed')):
        raise ValueError('仅允许在首次预览前为本次新素材配乐')
    library=root/'素材库'
    audio=Path(track).absolute()
    if (not audio.is_relative_to(library/'音乐') or audio.resolve()!=audio or
        audio.parent.parent!=library/'音乐' or sha256(audio)!=audio.parent.name):
        raise ValueError('请选择库内已核验音乐')
    if not indices or len(set(indices))!=len(indices) or min(indices)<1 or max(indices)>len(data['items']):
        raise ValueError('清单编号无效')
    annotate_history(data,folder.parent,exclude_run=folder)
    outputs=[]
    for i in indices:
        item=data['items'][i-1]
        src=Path(item['source_path'])
        if (item.get('media_type')=='photo' or item.get('mix') or item.get('duplicate_of')
            or item.get('blocked_from_new_batch') is not False or item.get('inspection_status')!='metadata_readable'
            or src.resolve()!=src or not src.is_relative_to(library) or sha256(src)!=item['sha256']):
            raise ValueError('需要可用且未提交过的入库视频')
        dest=library/run/'配乐'/f'{i:04d}_{audio.parent.name[:8]}_{original}_{gain}_{offset}.mp4'
        if dest.resolve()!=dest:
            raise ValueError('配乐输出路径异常')
        dest.parent.mkdir(parents=True,exist_ok=True)
        digest=mix_file(src,audio,dest,original,gain,offset)
        if sha256(src)!=item['sha256'] or sha256(audio)!=audio.parent.name:
            raise ValueError('输入发生变化')
        item['mix']=dict(original_sha256=item['sha256'],original_copy=str(src),track=str(audio),
                         original_volume=original,music_volume=gain,offset=offset)
        item.update(sha256=digest,source_path=str(dest),library_relative=dest.relative_to(library).as_posix())
        outputs.append(str(dest))
    annotate_history(data,folder.parent,exclude_run=folder)
    if any(data['items'][i-1]['blocked_from_new_batch'] for i in indices):
        raise ValueError('配乐结果命中历史，停止')
    atomic_write(manifest,json.dumps(data,ensure_ascii=False,indent=2)+'\n')
    return outputs


def main():
    p=argparse.ArgumentParser(description=__doc__)
    commands=p.add_subparsers(dest='op',required=True)
    select=commands.add_parser('select',help='仅从标准输入读取已核实的单曲元数据')
    select.add_argument('--platform',required=True)
    select.add_argument('--media-type',required=True)
    select.add_argument('--original',type=int)
    select.add_argument('--gain',type=int)
    commands.add_parser('list')
    commands.add_parser('import').add_argument('paths',nargs='+')
    m=commands.add_parser('mix')
    m.add_argument('--run',required=True)
    m.add_argument('--track',required=True)
    m.add_argument('--indices',nargs='+',type=int,required=True)
    m.add_argument('--original',type=int,required=True)
    m.add_argument('--gain',type=int,required=True)
    m.add_argument('--offset',type=float,default=0)
    args=p.parse_args()
    if args.op=='select':
        print(json.dumps(selection(json.load(sys.stdin),args.platform,args.media_type,args.original,args.gain),ensure_ascii=False))
        return
    with exclusive(ROOT):
        if args.op=='mix':
            result=mix(ROOT,args.run,args.indices,args.track,args.original,args.gain,args.offset)
        else:
            skipped=[]
            result=dict(tracks=tracks(ROOT,getattr(args,'paths',()),skipped),skipped=skipped)
    print(json.dumps(result,ensure_ascii=False))


if __name__=='__main__':
    try:
        main()
    except (ValueError,OSError,KeyError,subprocess.SubprocessError) as exc:
        sys.exit('本地音乐处理停止：'+str(exc))
