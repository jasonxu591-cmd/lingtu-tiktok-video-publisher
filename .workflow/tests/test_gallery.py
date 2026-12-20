from pathlib import Path
from unittest import TestCase
from unittest.mock import patch
import tempfile
import sys
sys.path.insert(0,str(Path(__file__).resolve().parents[1]/'scripts'))
import gallery
from render_preview import render


class GalleryTests(TestCase):
    def test_reference_requires_matching_account_and_product(self):
        with tempfile.TemporaryDirectory() as folder:
            root=Path(folder)
            picture=root/'参考/商品图/alice/123.png'
            picture.parent.mkdir(parents=True)
            picture.touch()
            row=dict(platform='tiktok_shop', creator_username='alice',product_id='123')
            with patch.object(gallery,'__file__',str(root/'.workflow/scripts/gallery.py')):
                def check(**kw):
                    return gallery.product_image(dict(row,**kw),root/'preview.html')
                self.assertIn('123.png',check())
                self.assertNotIn('<img',check(creator_username='bob'))
                self.assertNotIn('<img',check(product_id='../123'))
                self.assertFalse(check(platform='tiktok_business'))

    def test_offline_fallback(self):
        with patch('gallery.shutil.which',return_value=None):
            self.assertIsNone(gallery.thumbnail(__file__,Path('/preview.html')))

    def test_batch(self):
        rows=[dict(index=i,creator_username='alice' if i%2 else 'bob',platform='tiktok_business',
                   timezone='America/New_York',scheduled_at=f'2027-01-{1+i//8:02} {10+i%8:02}:00',
                   video_file='missing',title='Video '+str(i)) for i in range(1,101)]
        html=render(dict(ok=True,data=dict(batch='test',rows=rows)),Path('test.html'),'test',[3,8])
        self.assertEqual(html.count('<article '),100)
        self.assertIn('id="issues"',html)
        self.assertIn('data-mode="cards" aria-pressed="true"',html)
        self.assertNotIn('src="https:',html)
