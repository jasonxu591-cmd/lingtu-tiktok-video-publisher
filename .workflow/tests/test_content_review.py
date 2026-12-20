from pathlib import Path
import tempfile
import unittest
import sys
from unittest.mock import patch
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import content_review as c


class ContentReviewTests(unittest.TestCase):
    def test_similar_is_only_a_hint(self):
        scans=[dict(file=name,seconds=10,samples=[dict(image=name)]*4) for name in ['a','b','c']]
        with patch.object(c,'extract',side_effect=[bytes([0])]*4+[bytes([10])]*4+[bytes([80])]*4):
            c.compare(scans,Path('.'))
        self.assertEqual(scans[0]['similar'][0]['close'],4)
        self.assertEqual(scans[2]['similar'],[])
        self.assertEqual(len(scans),3)

    def test_ocr_unavailable(self):
        with patch.object(c.shutil,'which',return_value=None):
            self.assertEqual(c.observations(['a','b']),[None,None])

    def test_display_only(self):
        with tempfile.TemporaryDirectory() as d:
            folder=Path(d)
            path=folder/'test #.mp4'
            path.write_bytes(b'video')
            key=c.sha256(path)
            image=key[:16]+'_500.jpg'
            (folder/image).touch()
            scan=dict(file=path.name,sha256=key,width=480,height=832,seconds=3,samples=[dict(second=0.5,image=image)])
            note=dict(status='ok',advice='',visual='',speech='',sound='',hold=False,angle='',caption='<script>bad()</script>',cover_reason='',listen=1,covers=[0],evidence=[])
            data=dict(notes={key:note},summary='',plan='',scope='')
            doc=c.render([scan],[path],folder,data)
            self.assertIn('test%20%23.mp4',doc)
            self.assertNotIn('<script>bad()',doc)
            self.assertNotIn('<form',doc)
            path.write_bytes(b'changed')
            with self.assertRaises(ValueError):
                c.render([scan],[path],folder,data)

    def test_batch_ocr_paths(self):
        import io
        with tempfile.TemporaryDirectory() as d:
            sample=dict(samples=[dict(image="frame.jpg")])
            with patch.object(c,'ROOT',Path(d)), patch.object(c,'run_directory'), patch.object(c,'analyze',return_value=sample), patch.object(c,'observations',return_value=[['字幕']]) as ocr, patch.object(c,'compare'), patch.object(sys,'argv',['content_review','--run','demo','a.mp4']), patch.object(sys,'stdout',io.StringIO()):
                c.main()
            self.assertEqual(ocr.call_args[0][0][0].name,'frame.jpg')
            self.assertEqual(sample['samples'][0]['ocr'],['字幕'])
