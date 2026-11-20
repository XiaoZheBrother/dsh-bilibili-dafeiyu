import json, sqlite3, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
import proposals as m

class ProposalTest(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.d=m.Desk(Path(self.tmp.name))
        self.p=dict(interest='animation',repo='test/model',kind='research',message='再查一次',outcome='看实际文件',minutes=5,cents=10)
        self.notify=patch.object(m,'notify',return_value='test').start();self.addCleanup(patch.stopall)
        self.d.submit('explore:test',self.p)
    def row(self):return self.d.view()['items'][0]
    def decision(self,a,**kw):
        r=self.row();return dict(id=r['id'],rev=r['rev'],action=a,**kw)
    def approve(self):
        with patch.object(m,'github',return_value={'sha':'a'*40}):
            self.d.decide(self.decision('pin'))
        req=self.decision('approve',sha='a'*40,cents=10,minutes=5)
        with patch.object(m,'owner_confirm'):self.d.decide(req)
        return req
    def test_persist_and_execute_once(self):
        req=self.approve()
        with self.assertRaises(ValueError):self.d.decide(req)
        with patch.object(m.Desk,'think',side_effect=[dict(action='files'),dict(action='finish',result='发现一个模型。')]),patch.object(m,'github',return_value={'tree':[{'path':'model'}]}) as fetch:
            self.d.work_once();self.d.work_once()
        self.assertEqual(fetch.call_count,1);self.assertEqual(self.row()['evidence'],{'files':['model']});self.assertEqual(self.row()['state'],'done')
    def test_rejection_and_bounds(self):
        with self.assertRaises(ValueError):self.d.decide(self.decision('approve',sha='a'*40,cents=10,minutes=5))
        self.d.decide(self.decision('decline'));self.d.submit('explore:new',dict(self.p,message='新措辞'))
        self.assertEqual(self.row()['state'],'decline');self.assertEqual(self.notify.call_count,1)
    def test_budget(self):
        self.approve()
        with self.d.db() as db:db.execute("UPDATE inbox SET state='running'");db.execute('UPDATE preferences SET monthly=50000')
        self.d.reserve(self.row()['id'],40000)
        with self.assertRaises(ValueError):self.d.reserve(self.row()['id'],11000)
        with self.d.db() as db:db.execute('UPDATE preferences SET monthly=1000000')
        with self.assertRaises(ValueError):self.d.reserve(self.row()['id'],61000)
    def test_reject_other_target(self):
        with self.assertRaises(ValueError):self.d.submit('oops',dict(self.p,repo='foo/../../abc'))
    def test_no_owner_permission(self):
        with patch.object(m,'owner_confirm',side_effect=ValueError):
            with self.assertRaises(ValueError):self.d.decide(dict(action='monthly',cents=1000))
        self.assertEqual(self.d.view()['monthly'],m.DEFAULT_MONTH)

if __name__=='__main__':unittest.main()
