import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import test_workflow_tools as fixtures
from assist import slots, products, preferences
from archive_published import archive_entries
from dashboard import build
from render_preview import render
from inspect_media import annotate_history


class Experience(unittest.TestCase):
    def setUp(self):
        self.t=fixtures.WorkflowTests()
        self.t.setUp()
        self.addCleanup(self.t.doCleanups)
        self.p=self.t.root/'prefs.json'
        self.opts=dict(timezone='America/New_York',start='2027-03-14',end='2027-03-15',
                       times=['02:30','11:00','19:00'],per_day=2,existing='fill',
                       count=4,earliest='2027-03-14T00:00:00-05:00',
                       occupied=['2027-03-14T15:00:00Z'],checked=True)

    def test_cached_success_is_not_archived(self):
        t=self.t
        t.row.update(post_status='COMPLETED',refresh_error='network')
        self.assertEqual(archive_entries(t.root,t.run,t.payload,True)['results'][0]['action'],'skip_refresh_error')
        self.assertFalse((t.root/'已发布').exists())
        page=render(t.payload,self.p,'test')
        self.assertIn('刷新失败',page)
        self.assertNotIn('本条未返回错误',page)
        self.assertNotIn('COMPLETED',page)

    def test_batch_refresh_error(self):
        t=self.t
        t.row.update(post_status='SUCCESS')
        t.payload['data']['refresh_error']='query failed'
        self.assertEqual(archive_entries(t.root,t.run,t.payload,True)['results'][0]['action'],'skip_refresh_error')
        self.assertIn('待核实',render(t.payload,self.p,'test'))

    def test_dashboard(self):
        t=self.t
        t.state['items'][0].update(refresh_error='private',platform_status='SUCCESS',creator_username='<img>')
        t.save_state()
        doc=build(t.root)
        self.assertIn('data-flags="待核实"',doc)
        self.assertNotIn('private',doc)
        self.assertIn('&lt;img&gt;',doc)
        self.assertNotIn(str(t.root),doc)

    def test_empty_dashboard(self):
        with tempfile.TemporaryDirectory() as d:
            self.assertIn('暂无逐条记录', build(Path(d)))

    def test_bad_history(self):
        (self.t.run/'执行状态.json').write_text('{')
        self.assertIn('记录不完整',build(self.t.root))

    def test_first_scan_does_not_count_itself_as_history(self):
        t=self.t
        t.state.update(items=[],stage='inspect',confirmation={},cli={})
        t.save_state()
        (t.run/'素材清单.json').write_text(json.dumps({'items':[
            dict(sha256='new',source_path='new.mp4',inspection_status='metadata_readable')]}))
        self.assertIn('新候选 1',build(t.root))

    def test_new_counts(self):
        items=[dict(sha256=i,inspection_status='metadata_readable') for i in (self.t.digest,'new')]
        result=annotate_history({'items':items},self.t.run.parent)
        self.assertEqual(result['review_summary']['new_candidates'],1)
        self.assertEqual(result['review_summary']['history_review'],1)

    def test_duplicate_time_and_changed(self):
        t=self.t
        t.payload['data']['entries'].append(dict(t.row,index=2))
        page=render(t.payload,self.p,'test',[2])
        self.assertIn('同号同一时刻',page)
        self.assertIn('本次修改',page)
        with self.assertRaises(ValueError):
            render(t.payload,self.p,'test',[3])

    def test_presets(self):
        prefs=dict(accounts=['alice'],per_day=2,timezone='Asia/Shanghai')
        preferences(self.p,'save','常用',prefs)
        self.assertEqual(preferences(self.p,'get','常用'),prefs)
        with self.assertRaises(ValueError):
            preferences(self.p,'save','常用',prefs)
        with self.assertRaises(ValueError):
            preferences(self.p,'update','常用',dict(confirmed=True))
        preferences(self.p,'update','常用',dict(cover='first'))
        self.assertEqual(preferences(self.p,'delete','常用'),[])

    def test_fill_dst_deadline(self):
        result=slots(self.opts)
        self.assertEqual(result['suggestions'][0],'2027-03-14T19:00-04:00')
        self.assertEqual(result['remaining'],1)
        self.assertIn('夏令时',result['skipped'][0][1])

    def test_skip_and_unverified(self):
        self.assertEqual(slots(dict(self.opts,existing='skip_day'))['remaining'],2)
        with self.assertRaises(ValueError):
            slots(dict(self.opts,checked=False))

    def test_ambiguous_fall_time(self):
        result=slots(dict(self.opts,start='2027-11-07',end='2027-11-07',times=['01:30']))
        self.assertFalse(result['suggestions'])

    def test_product_scope(self):
        args=dict(account='a',products=[dict(id='11111111',account='b',title='杯子'),
                                       dict(id='22222222',account='a',title='杯子')],
                  ids=['11111111'],keywords=['杯子'])
        self.assertEqual(products(args)['candidates'],['22222222'])
        self.assertTrue(products(args)['conflict'])
        self.assertEqual(products(dict(args,ids=[],relative_path='22222222/test.mp4'))['basis'],'编号线索')
