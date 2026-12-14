import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from douyin_comments import CommentGuard, PageComments, extract, only_emoji


class CommentTests(unittest.TestCase):
    def setUp(self):
        self.view = PageComments(Mock(), '123')
        self.view.owner = '80'
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.channel = Mock(home=Path(self.temp.name))
        self.guard = CommentGuard(self.channel)
        self.cfg = dict(account='account')
        self.guard.settings = lambda: self.cfg
        self.guard.errors = []

    def test_renewed_credentials_must_still_match_before_opening_creator_center(self):
        self.channel.account.side_effect=['account','different']
        self.channel.run.return_value={'ItemIds':[]}
        with self.assertRaisesRegex(RuntimeError,'账号'):
            self.guard.scan()
        self.channel.run.assert_called_once_with('video','list','--count','10')
        self.assertEqual(self.channel.account.call_count,2)

    def test_empty_list_needs_a_successful_final_page(self):
        response = Mock(url="https://creator.douyin.com/comment/list/")
        for total, more, code, expected in ((1,0,0,False),(0,1,0,False),(0,0,1,False),(0,0,0,True)):
            response.json.return_value = dict(comments=None,total=total,has_more=more,status_code=code)
            self.view.receive(response)
            self.assertEqual(self.view.read, expected)

    def row(self, cid, user, root=0, parent=0, count=0):
        value = dict(cid=str(cid), aweme_id='123', user=dict(uid=str(user), nickname='观众'),
                     text='问一下', reply_id=str(root), reply_to_reply_id=str(parent), reply_comment_total=count)
        self.view.collect(value)
        return value

    def test_reconcile_original_and_nested_separately(self):
        self.row(11, 20, count=3)
        self.row(12, 80, 11)
        self.row(13, 20, 11, 12)
        self.row(14, 80, 11, 13)
        self.guard.handle = Mock()
        for _ in range(2):
            self.guard.inspect(self.view,self.cfg,'作品')
        self.guard.handle.assert_not_called()
        with closing(self.guard.db()) as db:
            self.assertEqual([tuple(r) for r in db.execute('SELECT cid,receipt FROM replies ORDER BY cid')],
                             [('11','12'),('13','14')])
        self.assertEqual(self.channel.memory.call_count,2)

    def test_unknown_send_and_missing_children_do_not_resend(self):
        self.row(11,20)
        self.row(12,20,count=1)
        with closing(self.guard.db()) as db:
            db.execute("INSERT INTO replies(account,work,cid,state) VALUES('account','123','11','pending')")
        self.guard.handle = Mock()
        self.guard.inspect(self.view,self.cfg,'作品')
        self.guard.handle.assert_not_called()

    def test_excludes_another_work(self):
        item=self.row(11,20)
        self.assertIsNone(extract(item,'456'))

    def test_emoji_skip_keeps_receipts_and_mixed_questions(self):
        for text in ('[图片表情]', '🐟 👋🏽', '❤️', '1️⃣', '[捂脸][比心]'):
            self.assertTrue(only_emoji(text),text)
        for text in ('这是什么？🐟', '1', '[教程]', '[图片表情] 怎么安装？'):
            self.assertFalse(only_emoji(text),text)
        for cid in (21,22):
            row=self.row(cid,20)
            row['text']='[图片表情]'
            self.view.collect(row)
        self.row(23,80,21)
        self.guard.handle=Mock()
        self.guard.inspect(self.view,self.cfg,'作品')
        self.guard.handle.assert_not_called()
        with closing(self.guard.db()) as db:
            self.assertEqual([tuple(r) for r in db.execute('SELECT cid,state,receipt FROM replies ORDER BY cid')],
                             [('21','confirmed','23'),('22','skipped','')])
