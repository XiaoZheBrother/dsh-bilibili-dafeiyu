import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import Mock

from douyin_comments import CommentGuard, PageComments, extract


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
