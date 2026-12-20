"""Offline integration checks with disposable media, never touch user files."""
import datetime as dt
import json
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from archive_published import archive_entries
from dashboard import build
from intake import collect
from music import tracks,mix,selection,probe
from photos import item_key
from publish_view import sha256
from render_preview import render
from rehearsal import build as exercise
from stability import preflight,review_digest


class MusicSelection(unittest.TestCase):
    def test_platform_ids_and_no_link_leak(self):
        song=dict(id='wrong',commercialMusicId='wrong',musicSoundId='clip',title='Music',previewUrl='secret')
        self.assertEqual(selection(song,'tiktok_business','photo'),dict(id='clip',title='Music'))
        self.assertEqual(selection(song,'tiktok_business','video',100,0)['musicSoundVolume'],0)
        self.assertEqual(selection({'musicId':'123'},'tiktok_shop','photo'),dict(id='123'))
        with self.assertRaises(ValueError):
            selection({'commercialMusicId':1},'tiktok_business','video')
        with self.assertRaises(ValueError):
            selection(song,'tiktok_business','photo',20,30)


@unittest.skipUnless(shutil.which('ffmpeg') and shutil.which('ffprobe'),'media tools')
class Media(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()
        self.run=self.root/'.workflow/任务/test'
        self.run.mkdir(parents=True)
        self.state=dict(run_id='test',stage='inspect',items=[],cli=dict(batch_ids=[]))
        self.save()
        self.manifest=self.run/'素材清单.json'
        self.manifest.write_text('{"items":[]}')
        self.src=self.root/'@alice/PID_123456789'
        self.src.mkdir(parents=True)

    def save(self):
        (self.run/'执行状态.json').write_text(json.dumps(self.state))

    def make(self,name,source,opts=()):
        file=self.src/name
        subprocess.run(['ffmpeg','-nostdin','-loglevel','error','-f','lavfi','-i',source,*opts,str(file)],check=True)
        return file

    def album(self):
        for name,color in [('10.jpg','red'),('2.jpg','blue')]:
            self.make(name,'color='+color+':s=64x64',['-frames:v','1'])
        data=collect(self.root,[self.src.parent],'test',photo=True)
        self.assertEqual(data['intake']['copied'],1)
        return data['items'][0]

    def test_groups_order_and_reuse(self):
        x=self.album()
        self.assertEqual([Path(a).name for a in x['originals']],['2.jpg','10.jpg'])
        self.assertEqual(collect(self.root,[self.src],photo=True)['intake']['reused'],1)
        rev=collect(self.root,x['originals'][::-1],photo=True,ordered=True)
        self.assertNotEqual(x['sha256'],rev['items'][0]['sha256'])
        group=self.src.parent/'another'
        shutil.copytree(self.src,group)
        d=collect(self.root,[self.src.parent],photo=True)
        self.assertEqual(d['intake']['duplicates'],1)
        self.assertIn('图 2',build(self.root))
        html,summary=exercise(self.src.parent,self.run.parent,photo=True)
        self.assertIn('候选图文',html)
        self.assertEqual(summary['verified'],2)

    def test_limits(self):
        f=self.make('a.png','color=blue:s=64x64',['-frames:v','1'])
        self.assertEqual(collect(self.root,[f],photo=True,platform='tiktok_business')['intake']['unreadable'],1)
        for i in range(15):
            shutil.copy(f,self.src/f'{i}.png')
        self.assertEqual(collect(self.root,[self.src],photo=True)['intake']['eligible'],0)

    def test_review_check_and_archive(self):
        item=self.album()
        row=dict(image_files=list(item_key(item)),media_type='photo',creator_username='alice',
            platform='tiktok_business',timezone='UTC',scheduled_at='2030-02-02 12:00',
            publish_options=dict(privacyLevel='SELF_ONLY',musicInfo={'id':'123','title':'Tune'}))
        payload=dict(ok=True,data=dict(batch='b',rows=[row]))
        page=render(payload,self.root/'review.html','test',inventory={'items':[item]})
        for text in ['class="album"','2.jpg → 10.jpg','Tune','SELF_ONLY','下一张']:
            self.assertIn(text,page)
        self.state.update(cli=dict(batch_ids=['b']),confirmation=dict(confirmed=True,confirmed_at='now',
            preview_displayed_at='now',batch_id='b',review_digest=review_digest('b',[row])[0]))
        self.save()
        checks=dict(accounts_verified=True,quota_verified=True,scope_verified=True,settings_verified=True,occupied={'alice':[]})
        def check():
            return preflight(self.run,payload,checks,dt.datetime(2030,1,1,tzinfo=dt.timezone.utc))['ok']
        self.assertFalse(check())
        checks.update(photo_verified=True,music_verified=True)
        self.assertTrue(check())
        row['image_files'].reverse()
        self.assertFalse(check())
        row['image_files'].reverse()
        row.update(post_id='abc',post_status='SUCCESS')
        self.state.update(items=[dict(post_id='abc',source_sha256=item['sha256'],creator_username='alice',batch_id='b')])
        self.save()
        status=dict(ok=True,data=dict(batch='b',entries=[row]))
        folder=Path(archive_entries(self.root,self.run,status,True)['results'][0]['archive_path'])
        self.assertEqual([sha256(p) for p in sorted(folder.iterdir())],[i['sha256'] for i in item['images']])
        self.assertEqual(collect(self.root,[self.src],photo=True)['intake']['history_blocked'],1)
        Path(row['image_files'][1]).write_bytes(b'changed')
        with self.assertRaises(ValueError):
            archive_entries(self.root,self.run,status,True)

    def test_shop_photo_permission_and_music_change(self):
        self.make('one.jpg','color=green:s=64x64',['-frames:v','1'])
        item=collect(self.root,[self.src],'test',photo=True,platform='tiktok_shop')['items'][0]
        row=dict(image_files=list(item_key(item)),media_type='photo',creator_username='alice',
            platform='tiktok_shop',product_id='123',timezone='UTC',scheduled_at='2030-03-01 11:00',
            publish_options=dict(musicInfo={'id':'1'}))
        payload=dict(ok=True,data=dict(batch='b',rows=[row]))
        checks=dict(accounts_verified=True,quota_verified=True,scope_verified=True,settings_verified=True,
                    products_verified=True,music_verified=True,occupied={'alice':[]})
        def check():
            return preflight(self.run,payload,checks,dt.datetime(2030,1,1,tzinfo=dt.timezone.utc))['ok']
        def record():
            self.state.update(cli=dict(batch_ids=['b']),confirmation=dict(confirmed=True,confirmed_at='now',
                preview_displayed_at='now',batch_id='b',review_digest=review_digest('b',[row])[0]))
            self.save()
        record()
        self.assertFalse(check())
        checks['photo_verified']=True
        self.assertTrue(check())
        row['publish_options']['musicInfo']['id']='2'
        self.assertFalse(check())
        row.update(media_type='video',video_file=row.pop('image_files')[0])
        record()
        self.assertFalse(check())

    def test_mix_copy_and_history(self):
        track=self.make('test.wav','sine=frequency=400:duration=0.5')
        video=self.make('vid.mp4','color=red:s=64x64:d=1',['-f','lavfi','-i','sine=frequency=300:duration=1','-c:v','mpeg4'])
        before=sha256(video)
        song=tracks(self.root,[track])[0]
        self.assertFalse(tracks(self.root,[track])[0]['copied'])
        self.assertIn('audio controls',build(self.root))
        collect(self.root,[video],'test')
        out=mix(self.root,'test',[1],song['path'],80,20,0.1)[0]
        self.assertEqual(sha256(video),before)
        self.assertIn('audio',probe(out)[1])
        self.state.update(items=[dict(source_sha256=sha256(out),post_id='1')])
        self.save()
        self.assertEqual(collect(self.root,[video])['intake']['history_blocked'],1)
