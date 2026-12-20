import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from intake import collect,copy_verified
from archive_published import archive_entries
from publish_view import sha256


class IntakeTests(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base=Path(temp.name).resolve()
        self.root=self.base/'workspace'
        self.external=self.base/'项目 #1'
        self.external.mkdir()
        self.a=self.external/'001.mp4'
        self.b=self.external/'002.mp4'
        self.a.write_bytes(b'one')
        self.b.write_bytes(b'two')
        probe=patch('inspect_media.subprocess.run')
        probe.start().return_value.stdout=json.dumps({'streams':[dict(codec_type='video',codec_name='h264',width=100,height=200)],'format':dict(duration='5')})
        self.addCleanup(probe.stop)
        finder=patch('intake.shutil.which',return_value='ffprobe')
        finder.start()
        self.addCleanup(finder.stop)
        self.folder=self.run_folder('first')

    def run_folder(self,name):
        folder=self.root/'.workflow/任务'/name
        folder.mkdir(parents=True)
        (folder/'执行状态.json').write_text(json.dumps(dict(run_id=name,stage='inspect',items=[])))
        (folder/'素材清单.json').write_text('{"items":[]}')
        return folder

    def test_explicit_selection_only(self):
        r=collect(self.root,[self.a],'first')
        self.assertEqual(len(r['items']),1)
        dest=Path(r['items'][0]['source_path'])
        self.assertNotEqual(dest.stat().st_ino,self.a.stat().st_ino)
        self.assertEqual(dest.read_bytes(),b'one')
        with self.assertRaises(ValueError):
            collect(self.root,[self.b],'first')

    def test_recursive_overlap_and_reuse(self):
        sub=self.external/'@account'
        sub.mkdir()
        (sub/'same.mov').write_bytes(b'one')
        (sub/'other.mp4').write_bytes(b'three')
        first=collect(self.root,[self.a,self.external],'first')
        self.assertEqual(first['candidate_count'],4)
        self.assertEqual(first['intake']['duplicates'],1)
        self.assertEqual(first['intake']['copied'],3)
        self.assertTrue((self.root/'素材库/first'/self.external.name/'@account/other.mp4').exists())
        self.run_folder('second')
        self.a.rename(self.external/'renamed.mp4')
        second=collect(self.root,[self.external],'second')
        self.assertEqual(second['intake']['reused'],3)
        self.assertEqual(second['intake']['copied'],0)

    def test_same_name_different_bytes(self):
        other=self.base/self.a.name
        other.write_bytes(b'different')
        items=collect(self.root,[self.a,other],'first')['items']
        self.assertEqual([Path(i['source_path']).read_bytes() for i in items],[b'one',b'different'])

    def test_modified_library_copy_not_overwritten(self):
        r=collect(self.root,[self.a],'first')
        p=Path(r['items'][0]['source_path'])
        p.write_bytes(b'tampered')
        with self.assertRaises(ValueError):
            collect(self.root,[self.a])
        self.assertEqual(p.read_bytes(),b'tampered')

    def test_refuse_missing_or_internal_input(self):
        for group in ([],[self.a,self.base/'missing'],[self.root],[self.root/'.workflow']):
            with self.assertRaises(ValueError):
                collect(self.root,group,'first')
        self.assertFalse((self.root/'素材库').exists())

    def test_verify_and_clean_failed_copy(self):
        dest=self.base/'bad.mp4'
        with self.assertRaises(ValueError):
            copy_verified(self.a,dest,'incorrect')
        self.assertFalse(dest.exists())
        self.assertTrue(self.a.exists())

    def test_unchanged_after_source_moved_and_archive(self):
        item=collect(self.root,[self.a],'first')['items'][0]
        self.a.rename(self.external/'moved.mp4')
        state=dict(cli=dict(batch_ids=['batch']),items=[dict(batch_id='batch',post_id='123',creator_username='alice',source_sha256=item['sha256'])])
        (self.folder/'执行状态.json').write_text(json.dumps(state))
        row=dict(post_id='123',creator_username='alice',video_file=item['source_path'],post_status='WAITING_SUBMIT',scheduled_at='2030-01-01 12:30',timezone='UTC')
        payload=dict(ok=True,data=dict(batch='batch',entries=[row]))
        def archive():
            return archive_entries(self.root,self.folder,payload,True)['results'][0]
        self.assertEqual(archive()['action'],'skip_not_published')
        self.assertFalse((self.root/'已发布').exists())
        row['post_status']='COMPLETED'
        self.assertEqual(sha256(archive()['archive_path']),item['sha256'])
        self.assertEqual(archive()['action'],'already_archived')
        self.assertTrue(Path(item['source_path']).exists())
