"""Offline template, routing and compact-output tests. No platform calls."""
from contextlib import redirect_stdout
import io
import json
from pathlib import Path
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import brief
import panels
from panel_demo import demo
from package_release import FILES


class PanelTests(unittest.TestCase):
    def setUp(self):
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root=Path(tmp.name).resolve()

    def call(self,data,*args):
        out=io.StringIO()
        with patch.object(panels,'ROOT',self.root),patch.object(sys,'argv',['panels.py',*args]),patch.object(sys,'stdin',io.StringIO(json.dumps(data))),redirect_stdout(out):
            panels.main()
        return json.loads(out.getvalue())

    def test_routes(self):
        for topic in brief.TOPICS:
            self.assertIn('## ',brief.guide([topic]))
        self.assertNotIn('提交、查询与恢复',brief.guide(['music']))
        self.assertEqual(brief.guide(['preview','publish']).count('## 6. '),1)

    def test_auth_and_selection(self):
        data=dict(ok=True,data=dict(creators=[dict(username='foo',valid=True,canPublishPhoto=True),dict(username='bar',valid=True,tagNames=['暂停使用'])],total=4))
        args=['accounts','--photo']
        report=self.call(data,*args)
        self.assertTrue(report['partial'])
        self.assertEqual(report['blocked'],1)
        ref=report['ref']+':'
        selected=self.call(data,*args,'--choose',ref+'A1')
        self.assertEqual(selected['selected'][0]['ref'],'foo')
        for code in ['A0','A2','A3','P1']:
            with self.assertRaises(ValueError):
                self.call(data,*args,'--choose',ref+code)
        data['data']['creators'].reverse()
        with self.assertRaises(ValueError):
            self.call(data,*args,'--choose',ref+'A1')

    def test_multigroup(self):
        data=[dict(account=a,response=dict(ok=True,data=dict(data=dict(music=[dict(title='Tune',author='X',id='1',playUrl={'urlList':['https://sf16.tiktokcdn-us.com/obj/f/tune']})])))) for a in ['first','second']]
        report=self.call(data,'music')
        self.assertEqual(report['count'],2)
        self.assertEqual(Path(report['html']).read_text().count('<audio controls'),2)
        data[0]['response']['ok']=False
        with self.assertRaises(ValueError):
            self.call(data,'music')

    def test_remote_media_safety(self):
        for bad in ['https://x.tiktokcdn.com/obj/a?signature=secret','javascript:alert(1)','https://tiktokcdn.com.example.org/obj/a','file:///tmp/file']:
            self.assertFalse(panels.safe_remote(bad,True))
        payload=dict(products=[dict(id='5',title='<script>bad()</script>',price={'amount':10},token='SECRET',images=[{'url':'https://x.tiktokcdn.com/obj/ok'}])])
        result=self.call(payload,'products','--account','demo')
        doc=Path(result['html']).read_text()
        self.assertNotIn('<script>bad',doc)
        self.assertNotIn('SECRET',doc)
        self.assertIn('obj/ok',doc)

    def test_schedule(self):
        data=dict(accounts={'alice':dict(numbers=[1],times=['2030-02-02T20:00:00-05:00'],remaining=[2])},review=[[3,'商品未核对']])
        result=self.call(data,'schedule')
        self.assertEqual(result['blocked'],2)
        self.assertIn('02-03 09:00',Path(result['html']).read_text())
        data['accounts']['alice']['times']=[]
        with self.assertRaises(ValueError):
            self.call(data,'schedule')

    def test_compact(self):
        data=dict(products=[dict(id=str(i),title='Test product '+str(i),extra='x'*100) for i in range(1000)])
        report=self.call(data,'products','--account','demo')
        self.assertLess(len(json.dumps(report)),550)
        self.assertEqual(Path(report['html']).read_text().count('<article '),1000)
        self.assertNotIn('Test product',str(report))

    def test_demo_and_package(self):
        doc=demo()
        self.assertEqual(doc.count('<section '),5)
        self.assertNotIn('src="https:',doc)
        self.assertNotIn('fetch(',doc)
        self.assertNotIn('@@',doc)
        self.assertIn('data:audio/wav;base64,',doc)
        for f in ['panels.py','panel_demo.py','brief.py','panels.html','panels.js','panels.css']:
            self.assertIn('.workflow/scripts/'+f,FILES)

    def test_local_only(self):
        path=self.root/'a #1.mp4'
        path.write_bytes(b'video')
        data=dict(items=[dict(source_path=str(path),inspection_status='metadata_readable',blocked_from_new_batch=True)])
        c=list(panels.media_cards(data,self.root/'x.html'))[0]
        self.assertTrue(c['blocked'])
        self.assertEqual(c['video'],'a%20%231.mp4')
        self.assertNotIn('class="pick"',panels.markup('media',c,1))

    def test_refresh_error(self):
        r=brief.status(dict(ok=True,data=dict(batch='B',entries=[dict(post_status='SUCCESS',post_id='123')],refresh_error=True)))
        self.assertEqual(r['states'],{'待核实':1})
