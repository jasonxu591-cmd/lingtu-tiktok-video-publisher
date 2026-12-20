import unittest
from pathlib import Path
import tempfile
import sys
import json
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
from planning import arrange,select
from assist import preferences


class Planning(unittest.TestCase):
    def setUp(self):
        temp=tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.file=Path(temp.name)/'prefs.json'
        self.p=dict(accounts=['a','b'],distribution='distribute',platform='tiktok_business',
                    existing='append',times=['11:00','19:00'],per_day=2,timezone='America/New_York')
        self.d=dict(settings=self.p,items=[dict(sha256=str(i),relative_path=f'{i}.mp4',library_relative='x',inspection_status='metadata_readable',blocked_from_new_batch=False) for i in range(2)],
            verified_accounts=['a','b'],checked=True,tail_checked=True,occupied=dict(a=['2027-01-01T08:00:00+08:00'],b=['2026-12-31T11:00:00-05:00']),
            earliest='2026-12-31T03:00:00Z',start='2026-12-31',end='2027-01-03')

    def test_three_modes(self):
        for mode,times in [('append',['01-01T11:00','12-31T19:00']),('fill',['12-31T11:00','12-31T19:00']),('skip_day',['01-01T11:00','01-01T11:00'])]:
            self.p['existing']=mode
            r=arrange(self.d)
            self.assertEqual([v['times'][0][5:16] for v in r['accounts'].values()],times)

    def test_linked_default(self):
        def op(*args):return preferences(self.file,*args)
        self.assertIsNone(op('resolve')['plan'])
        self.assertFalse(self.file.exists())
        op('group-save','账号组',['a'])
        op('save','方案',dict(group='账号组'))
        op('set-default','方案')
        self.assertEqual(op('resolve')['settings']['accounts'],['a'])
        op('group-update','账号组',['b'])
        self.assertEqual(op('resolve')['settings']['accounts'],['b'])
        with self.assertRaises(ValueError):op('group-delete','账号组')
        op('delete','方案')
        self.assertIsNone(op('resolve')['plan'])
        op('group-delete','账号组')

    def test_legacy(self):
        self.file.write_text(json.dumps({'test':self.p}))
        preferences(self.file,'set-default','test')
        self.assertEqual(preferences(self.file,'resolve')['settings'],self.p)
        with self.assertRaises(ValueError):preferences(self.file,'group-save','g',['A','a'])

    def test_assigned_then_balance(self):
        self.d['items'][1]['relative_path']='@a/sub/1.mp4'
        self.assertEqual(arrange(self.d)['accounts']['a']['numbers'],[2])
        self.d['items'][1]['relative_path']='@unknown/1.mp4'
        self.assertEqual(len(arrange(self.d)['review']),1)

    def test_product_requires_verification(self):
        self.p['platform']='tiktok_shop'
        self.d['items'][0]['relative_path']='@b/商品ID_12345/1.mp4'
        self.assertEqual(arrange(self.d)['total'],0)
        self.d['verified_products']={'b':{'1':'12345'}}
        self.assertEqual(arrange(self.d)['accounts']['b']['numbers'],[1])

    def test_no_overflow(self):
        self.d['end']=self.d['start']
        self.assertEqual(arrange(self.d)['remaining'],1)
        self.p['distribution']='all'
        self.assertEqual(arrange(self.d)['remaining'],3)

    def test_incomplete(self):
        for change in [dict(verified_accounts=['a']),dict(tail_checked=False),dict(occupied={'a':[]})]:
            with self.assertRaises(ValueError):arrange(dict(self.d,**change))

    def test_block(self):
        self.d['items'][0]['blocked_from_new_batch']=True
        self.d['items'][1]['duplicate_of']='abc'
        self.assertEqual(arrange(self.d)['total'],0)

    def test_ranges(self):
        self.assertEqual(select(dict(ids=[1,2,3,4,5],range='第1到第3条、#5')),[1,2,3,5])
        for bad in ['1-99','1-3','3-1','-1','1,']:
            with self.assertRaises(ValueError):select(dict(ids=[1,3],range=bad))
