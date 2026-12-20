import json
from pathlib import Path
import tempfile
import sys
import unittest
import datetime as dt
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from stability import preflight,review_digest,slot_issues,recovery,UTC
from rehearsal import scenarios
from inspect_media import inspect
from publish_view import sha256


class TestStability(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name)
        self.folder=self.root/'runs'/'test'
        self.folder.mkdir(parents=True)
        self.f=self.root/'1.mp4'
        self.f.write_bytes(b'fixture')
        self.row=dict(creator_username='a',timezone='UTC',scheduled_at='2030-01-01 12:00',platform='tiktok_business',video_file=str(self.f),title='title')
        self.data=dict(ok=True,data=dict(batch='sample',rows=[self.row]))
        self.checks=dict(occupied={'a':[]},accounts_verified=True,scope_verified=True,settings_verified=True,quota_verified=True)
        self.state=dict(cli=dict(batch_ids=['sample']),confirmation=dict(confirmed=True,batch_id='sample',confirmed_at='2030-01-01T00:01:00Z',preview_displayed_at='2030-01-01T00:00:00Z',review_digest=review_digest('sample',[self.row])[0]))
        (self.folder/'素材清单.json').write_text(json.dumps(dict(items=[dict(source_path=str(self.f),sha256=sha256(self.f),inspection_status='metadata_readable')])))

    def check(self):
        (self.folder/'执行状态.json').write_text(json.dumps(self.state))
        return preflight(self.folder,self.data,self.checks,dt.datetime(2030,1,1,1,tzinfo=UTC))['ok']

    def test_valid_then_changed(self):
        self.assertTrue(self.check())
        self.row['title']='changed'
        self.assertFalse(self.check())

    def test_replaced_media(self):
        self.f.write_bytes(b'replaced')
        self.assertFalse(self.check())

    def test_unknown_quota(self):
        del self.checks['quota_verified']
        self.assertFalse(self.check())

    def test_interrupted(self):
        self.state['stage']='submitting'
        self.assertFalse(self.check())

    def test_missing_history_state(self):
        (self.folder.parent/'broken').mkdir()
        self.assertFalse(self.check())

    def test_dst(self):
        self.row.update(timezone='America/New_York',scheduled_at='2030-03-10 02:30')
        self.assertIn('时间或时区无效',slot_issues([self.row],{'a':[]},dt.datetime(2030,1,1,tzinfo=UTC))[0])

    def test_scenarios(self):
        self.assertTrue(all(ok for _,_,ok in scenarios()))
        self.assertIn('暂停',recovery(dict(post_id='1',submission_status='failed_before_submission')))

    def test_order(self):
        for i in range(2,132):
            (self.root/f'{i}.mp4').write_bytes(b'fixture')
        a=inspect(self.root,None,1)
        self.assertEqual(a,inspect(self.root,None,4))
        self.assertEqual(a['duplicate_count'],130)
