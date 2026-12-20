"""Local ordered albums. Each direct parent is one post; never split silently."""
from pathlib import Path
from collections import defaultdict
import hashlib
import json
import subprocess

from inspect_media import natural_key
from publish_view import sha256

FORMATS = {'.jpg':'mjpeg', '.jpeg':'mjpeg', '.png':'png', '.webp':'webp',
           '.bmp':'bmp', '.heic':'hevc'}
BUSINESS = {'.jpg','.jpeg','.webp'}


def album_hash(digests):
    return hashlib.sha256(('photo:v1:' + ':'.join(digests)).encode()).hexdigest()


def inspect_image(path, platform):
    suffix = path.suffix.lower()
    if platform == 'tiktok_business' and suffix not in BUSINESS:
        raise ValueError('不带货图文仅支持 JPG、JPEG、WEBP')
    if not 0 < path.stat().st_size <= 10*1024**2:
        raise ValueError('图片为空或超过 10 MiB')
    digest = sha256(path)
    try:
        result = subprocess.run(['ffprobe','-v','error','-protocol_whitelist','file,pipe',
            '-select_streams','v:0','-show_entries','stream=codec_name,width,height',
            '-of','json',str(path)],capture_output=True,check=True,timeout=30)
        stream = json.loads(result.stdout)['streams'][0]
        if (stream['codec_name'] != FORMATS[suffix] or min(stream['width'],stream['height']) <= 0
                or sha256(path) != digest):
            raise ValueError('图片格式、尺寸或指纹异常')
    except (KeyError,IndexError,subprocess.SubprocessError) as exc:
        raise ValueError('无法读取图片') from exc
    return dict(original_path=str(path),source_path=str(path),sha256=digest,**stream)


def albums(paths, platform=None, ordered=False):
    groups, seen, skipped = defaultdict(list), set(), []
    if ordered and any(not p.is_file() for p in paths):
        raise ValueError('指定顺序时请逐张传入文件')
    def add(path, base):
        if path.is_symlink() or path.name.startswith('.'):
            skipped.append(dict(path=str(path),reason='hidden_or_symlink'))
        elif path.is_dir():
            for child in sorted(path.iterdir(),key=lambda p:(natural_key(p),str(p))):
                add(child,base)
        elif path in seen:
            skipped.append(dict(path=str(path),reason='overlap'))
        elif path.suffix.lower() not in FORMATS or not path.is_file():
            skipped.append(dict(path=str(path),reason='not_photo_candidate'))
        else:
            seen.add(path)
            groups[None if ordered else path.parent].append((path,base))
    for path in paths:
        add(path,path.parent)
    items, known = [], {}
    for group in groups.values():
        if not ordered:
            group.sort(key=lambda pair:(natural_key(pair[0]),str(pair[0])))
        first,base = group[0]
        item = dict(media_type='photo',source_path=str(first),relative_path=str(first.relative_to(base)),
                    sha256=None,duplicate_of=None,inspection_status='unverified',errors=[],images=[],
                    originals=[str(p) for p,_ in group])
        items.append(item)
        if not 1 <= len(group) <= 15:
            item['errors'].append('每篇须有 1～15 张图片，请指定分组')
            continue
        for p,_ in group:
            try:
                item['images'].append(inspect_image(p,platform))
            except (OSError,ValueError) as exc:
                item['errors'].append(f'{p.name}：{exc}')
        if item['errors']:
            continue
        hashes = [im['sha256'] for im in item['images']]
        digest = album_hash(hashes)
        item.update(sha256=digest,duplicate_of=known.get(digest),inspection_status='metadata_readable',
                    repeated_images=len(hashes)-len(set(hashes)))
        known.setdefault(digest,str(first))
    return dict(items=items,candidate_count=len(items),unique_readable_count=len(known),
                duplicate_count=sum(bool(x['duplicate_of']) for x in items),skipped=skipped,scan_errors=[])


def store_album(item, library, directory, copy_verified):
    for i,im in enumerate(item['images'],1):
        src=Path(im['original_path'])
        target=directory/(f'{i:02d}'+src.suffix.lower())
        copy_verified(src,target,im['sha256'])
        im.update(source_path=str(target),library_relative=target.relative_to(library).as_posix())


def media_key(row):
    if row.get('media_type')=='photo' or row.get('image_files'):
        names=row.get('image_files')
        if (row.get('video_file') or row.get('media_type','photo')!='photo' or
            not isinstance(names,list) or not 1<=len(names)<=15 or
            any(not isinstance(n,str) or not n for n in names)):
            raise ValueError('图文必须包含 1～15 张有序图片')
        return tuple(names)
    if row.get('media_type','video')!='video' or not row.get('video_file'):
        raise ValueError('视频路径或媒体类型无效')
    return (row['video_file'],)


def item_key(item):
    if item.get('media_type')=='photo':
        return tuple(i['source_path'] for i in item['images'])
    return (item['source_path'],)


def same_media(item,row):
    return (item.get('media_type')=='photo')==bool(row.get('image_files')) and item_key(item)==media_key(row)


def matches(item, hashes):
    values=[hashes[name] for name in item_key(item)]
    if item.get('media_type')=='photo':
        return (values==[i['sha256'] for i in item['images']] and
                album_hash(values)==item['sha256'])
    return values==[item['sha256']]
