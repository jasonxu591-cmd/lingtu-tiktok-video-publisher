"""Behavior checks for local review, duplicate protection, and success-only copies."""
import json
from pathlib import Path
import sys
import tempfile
import unittest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'scripts'))
from archive_published import archive_entries
from inspect_media import annotate_history
from publish_view import decode_batch, sha256
from render_preview import render, times, write_preview


class WorkflowTests(unittest.TestCase):
    def setUp(self):
        self.temporary = tempfile.TemporaryDirectory()
        self.addCleanup(self.temporary.cleanup)
        self.root = Path(self.temporary.name)
        self.run = self.root / '.workflow' / '任务' / 'test'
        self.run.mkdir(parents=True)
        self.media = self.root / '视频 空格 #1.mp4'
        self.media.write_bytes(b'local test fixture, not a playable video')
        self.digest = sha256(self.media)
        self.row = {'index': 1, 'creator_username': 'alice', 'platform': 'tiktok_business',
                    'video_file': str(self.media), 'scheduled_at': '2026-11-05 11:00',
                    'timezone': 'America/New_York', 'title': '<script>alert(1)</script> & "caption"',
                    'post_id': '123', 'post_status': 'WAITING_SUBMIT', 'publish_options': {'aigc': True, 'coverTimestampMs': 0}}
        self.payload = {'ok': True, 'data': {'batch': 'original', 'entries': [self.row]}}
        self.state = {'run_id': 'test', 'stage': 'awaiting_platform', 'cli': {'batch_ids': ['original']},
                      'confirmation': {'confirmed': True}, 'items': [
                          {'post_id': '123', 'batch_id': 'original', 'creator_username': 'alice',
                           'source_sha256': self.digest, 'submission_status': 'submitted', 'platform_status': 'WAITING_SUBMIT'}]}
        self.save_state()
        (self.run / '素材清单.json').write_text(json.dumps({'items': [
            {'source_path': str(self.media), 'sha256': self.digest}]}))

    def save_state(self):
        (self.run / '执行状态.json').write_text(json.dumps(self.state))

    def test_html_escape_local_links_and_no_publish_payload(self):
        doc = render(self.payload, self.root / 'preview.html', 'test')
        self.assertNotIn('<script>', doc)
        self.assertIn('&lt;script&gt;', doc)
        self.assertIn('%23', doc)
        self.assertIn('视频 0 毫秒截帧', doc)
        self.assertIn('2026-11-06 00:00', doc)
        self.assertIn('已提交任务回看', doc)
        self.assertNotIn('"publish_options"', doc)
        self.assertNotIn('<form', doc)

    def test_timezone_dst_offsets(self):
        self.assertIn('UTC-05:00', times(self.row)[0])
        row = dict(self.row, scheduled_at='2026-10-28 11:00')
        self.assertIn('UTC-04:00', times(row)[0])

    def test_incomplete_or_failed_cli_data_rejected(self):
        for payload in ({'ok': False}, {'ok': True, 'data': {'batch': 'x', 'total': 2, 'rows': [self.row]}}):
            with self.assertRaises(ValueError):
                decode_batch(payload)

    def test_invalid_new_preview_preserves_old_and_old_version_expires(self):
        output = self.root / '发布预览.html'
        write_preview(self.payload, output, 'test')
        original = output.read_text()
        with self.assertRaises(ValueError):
            write_preview({'ok': False}, output, 'test')
        self.assertEqual(original, output.read_text())
        write_preview(self.payload, output, 'test')
        old = list(self.root.glob('发布预览_历史_*.html'))
        self.assertEqual(len(old), 1)
        self.assertIn('不可据此确认或提交', old[0].read_text())

    def test_submitted_hash_blocks_even_after_rename(self):
        result = annotate_history({'items': [{'source_path': 'renamed.mp4', 'sha256': self.digest}]}, self.run.parent)
        self.assertTrue(result['items'][0]['blocked_from_new_batch'])
        self.assertEqual(result['items'][0]['history'][0]['classification'], 'submitted')

    def test_interrupted_submit_without_item_index_is_blocked(self):
        self.state['items'] = []
        self.state['stage'] = 'submitting'
        self.save_state()
        result = annotate_history({'items': [{'sha256': self.digest}]}, self.run.parent)
        self.assertEqual(result['items'][0]['history'][0]['classification'], 'unresolved_history')

    def test_corrupt_history_blocks_new_inputs(self):
        (self.run / '执行状态.json').write_text('{broken')
        result = annotate_history({'items': [{'sha256': 'new'}]}, self.run.parent)
        self.assertTrue(result['history_errors'])
        self.assertTrue(result['items'][0]['blocked_from_new_batch'])

    def test_inspection_only_does_not_block(self):
        self.state.update(items=[], stage='choose_account', cli={'batch_ids': []}, confirmation={'confirmed': False})
        self.save_state()
        result = annotate_history({'items': [{'sha256': self.digest}]}, self.run.parent)
        self.assertFalse(result['items'][0]['blocked_from_new_batch'])

    def test_waiting_precheck_and_unknown_do_not_archive(self):
        for status in ('WAITING_SUBMIT', 'PRE_CHECK_PASSED', 'FAILED', None):
            self.row['post_status'] = status
            result = archive_entries(self.root, self.run, self.payload, copy=True)
            self.assertEqual(result['results'][0]['action'], 'skip_not_published')
            self.assertFalse((self.root / '已发布').exists())

    def test_archive_only_success_idempotent_and_preserves_original(self):
        self.row['post_status'] = 'COMPLETED'
        first = archive_entries(self.root, self.run, self.payload, copy=True)
        dest = Path(first['results'][0]['archive_path'])
        self.assertEqual(sha256(dest), self.digest)
        self.assertTrue(self.media.exists())
        self.assertIn('2026-11-05', str(dest))
        second = archive_entries(self.root, self.run, self.payload, copy=True)
        self.assertEqual(second['results'][0]['action'], 'already_archived')
        self.assertEqual(json.loads((self.run / '执行状态.json').read_text())['items'][0]['archive']['original_path'], str(self.media))

    def test_archive_rejects_hash_change_and_existing_different_content(self):
        self.row['post_status'] = 'SUCCESS'
        plan = archive_entries(self.root, self.run, self.payload)
        dest = Path(plan['results'][0]['archive_path'])
        dest.parent.mkdir(parents=True)
        dest.write_bytes(b'other data')
        with self.assertRaises(ValueError):
            archive_entries(self.root, self.run, self.payload, copy=True)
        self.assertEqual(dest.read_bytes(), b'other data')
        self.media.write_bytes(b'changed')
        with self.assertRaises(ValueError):
            archive_entries(self.root, self.run, self.payload, copy=True)

    def test_archive_rejects_other_batch_and_path(self):
        self.payload['data']['batch'] = 'other'
        with self.assertRaises(ValueError):
            archive_entries(self.root, self.run, self.payload, copy=True)
        self.payload['data']['batch'] = 'original'
        self.row.update(post_status='SUCCESS', video_file='/wrong/path')
        with self.assertRaises(ValueError):
            archive_entries(self.root, self.run, self.payload, copy=True)

    def test_archive_rejects_symlink_destination(self):
        self.row['post_status'] = 'SUCCESS'
        outside = self.root / 'outside'
        outside.mkdir()
        (self.root / '已发布').symlink_to(outside, target_is_directory=True)
        with self.assertRaises(ValueError):
            archive_entries(self.root, self.run, self.payload, copy=True)
        self.assertFalse(list(outside.iterdir()))

    def test_archive_rejects_unsafe_task_id(self):
        self.row.update(post_status='SUCCESS', post_id='../123')
        self.state['items'][0]['post_id'] = '../123'
        self.save_state()
        with self.assertRaises(ValueError):
            archive_entries(self.root, self.run, self.payload, copy=True)


if __name__ == '__main__':
    unittest.main()
