from contextlib import closing
import json
from pathlib import Path
import sqlite3
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import Mock

from creator_desk import CreatorDesk, save
from douyin import Douyin
from douyin_comments import CommentGuard
from pond import PondError
from publication_status import annotate, locator, memories, recover

BV = "BV12ab34cd56"
WORK = "7715000000000000001"


class Evidence(TestCase):
    def setUp(self):
        tmp=TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home=Path(tmp.name)
        self.duty=self.home/"bili-duty"
        self.duty.mkdir()
        self.runtime=self.home/"feiyu-runtime"
        self.runtime.mkdir()
        self.channel=Douyin(self.home)
        self.channel.account=Mock(return_value="current")
        self.channel.run=Mock(side_effect=AssertionError("no publishing or relisting"))
        self.creator=CreatorDesk(self.channel)
        self.creator.root.mkdir(parents=True)
        self.creator.author_note=Mock(side_effect=self.author)
        self.record=dict(id=WORK,title="作品",rehearsal=False,stage="receipt",account="current",
                         row=dict(id=WORK,url=locator("douyin",WORK),title="作品"))
        self.path=self.creator.root/"draft.json"
        save(self.duty/"feiyu-policy.json",dict(accountUid="100"))
        save(self.duty/"guard-catalog.json",dict(ownerUid="100",complete=True,videos=[dict(bvid=BV,title="样片")]))
        self.dy=dict(platform="douyin",work=WORK)
        self.bili=dict(platform="bilibili",work=BV)

    def author(self,platform,key,subject,source):
        # Real recall, readReceipt and note path. Only the model's prose is a test double.
        result=self.channel.memory(dict(action="recall",query=source,subject=subject))
        proof=next(row["readReceipt"] for row in result["items"] if row["id"]==source)
        self.channel.memory(dict(action="save",kind="creation",subject=subject,payload=dict(
            title="测试创作",body="本地测试记录",reason="核验",state="ready",sources=[source],readReceipts=[proof])))

    def project(self):
        works=[dict(platform="bilibili",bvid=BV,url=locator("bilibili",BV)),
               dict(platform="douyin",url=locator("douyin",WORK))]
        warnings=[]
        annotate(self.home,works,warnings)
        self.assertEqual(warnings,[])
        return {w["delivery"]["work"]:w["delivery"] for w in works}

    def test_receipt_during_offline_then_read_back_both(self):
        save(self.path,self.record)
        self.creator.author_note.side_effect=RuntimeError("offline")
        with self.assertRaises(PondError):
            recover(self.home,self.creator,self.dy)
        self.assertEqual("receipt",json.loads(self.path.read_text("utf8"))["stage"])
        self.assertEqual("waiting",self.project()[WORK]["memory"])
        self.creator.author_note.side_effect=self.author
        for body in (self.dy,self.bili):
            for _ in range(2):
                self.assertEqual("read_back",recover(self.home,self.creator,body)["memory"])
        self.assertEqual(3,self.creator.author_note.call_count)
        self.assertEqual("remembered",json.loads(self.path.read_text("utf8"))["stage"])
        self.assertEqual(2,len(memories(self.home)[1]))
        self.assertFalse(any(x["memoryRetry"] for x in self.project().values()))
        self.channel.run.assert_not_called()

    def test_already_persisted_before_missing_ack_no_duplicate(self):
        def lost(*args):
            self.author(*args)
            raise RuntimeError("lost acknowledgement")
        self.creator.author_note.side_effect=lost
        # Even the first request can verify the recorded note after a lost ACK.
        self.assertEqual("read_back",recover(self.home,self.creator,self.bili)["memory"])
        self.assertEqual("read_back",recover(self.home,self.creator,self.bili)["memory"])
        self.creator.author_note.assert_called_once()
        with closing(sqlite3.connect(self.runtime/"character.sqlite3")) as db:
            db.execute("UPDATE authored SET subject=?",("bili-work-"+BV,))
            db.commit()
            self.assertEqual("read_back",self.project()[BV]["memory"])
            db.execute("UPDATE read_receipts SET hash='not-a-match'")
            db.commit()
            self.assertEqual("waiting",self.project()[BV]["memory"])

    def test_owner_rehearsal_lock_and_input_guard(self):
        save(self.path,self.record)
        self.channel.account.return_value="other"
        with self.assertRaises(PondError):recover(self.home,self.creator,self.dy)
        with self.assertRaises(PondError):self.creator.request(dict(op="creator-receipt",id=WORK))
        self.channel.account.return_value="current"
        for change in ({"rehearsal":True},{"row":{"id":"123","url":locator("douyin",WORK)}}):
            save(self.path,dict(self.record,**change))
            with self.assertRaises(PondError):recover(self.home,self.creator,self.dy)
        with self.creator.lock,self.assertRaises(PondError):recover(self.home,self.creator,self.bili)
        save(self.duty/"feiyu-policy.json",dict(accountUid="101"))
        for invalid in (self.bili,self.dy,dict(self.bili,op="upload"),dict(platform="bilibili",work=WORK)):
            with self.assertRaises(PondError):recover(self.home,self.creator,invalid)
        self.creator.author_note.assert_not_called()
        self.channel.run.assert_not_called()

    def test_scheduled_receipt_is_not_a_publication(self):
        future="BV12ab34cd57"
        with closing(sqlite3.connect(self.runtime/"media.sqlite3")) as db:
            db.execute("CREATE TABLE sends(uid,kind,title,day,receipt)")
            db.execute("INSERT INTO sends VALUES (?,?,?,?,?)",("100","投稿","预定","2026-12-12",
                       json.dumps(dict(bvid=future,scheduledAt="2026-12-20T18:00:00+08:00"))))
            db.commit()
        item=self.project()[future]
        self.assertEqual(("scheduled","not_due",False),(item["platformState"],item["memory"],item["memoryRetry"]))
        with self.assertRaises(PondError):recover(self.home,self.creator,dict(self.bili,work=future))

    def test_no_comments_scanned_partial_and_reply_evidence(self):
        guard=CommentGuard(self.channel)
        with closing(guard.db()) as db:
            db.execute("INSERT INTO config VALUES(1,1,'鱼','current','99')")
        guard.scanned("current",WORK,False)
        self.assertEqual("scanned",self.project()[WORK]["scan"])
        view=Mock(more=True,rows={})
        self.assertTrue(guard.incomplete(view))
        view.more=False
        view.rows={"1":{}}
        view.complete_thread.return_value=False
        self.assertTrue(guard.incomplete(view))
        view.complete_thread.return_value=True
        self.assertFalse(guard.incomplete(view))
        guard.scanned("current",WORK,True)
        with closing(guard.db()) as db:
            db.executemany("INSERT INTO replies(account,work,cid,parent,state,receipt) VALUES (?,?,?,?,?,?)",[
                ("current",WORK,"101","0","confirmed","1001"),("current",WORK,"102","101","confirmed","1002"),
                ("current",WORK,"103","101","confirmed","1002"),("other",WORK,"104","0","confirmed","1003"),
                ("current",WORK,"105","0","skipped",""),("current",WORK,"106","0","uncertain","")])
        with closing(sqlite3.connect(self.duty/"feiyu-sends.sqlite3")) as db:
            db.execute("CREATE TABLE sends(target,receipt,state)")
            for target,parent,root,rid,mid in (("1","1","1","501","100"),("2","2","1","502","100"),
                    ("3","2","1","503","100"),("4","4","4","504","101"),("5","5","1","502","100")):
                rec=json.dumps(dict(reply=dict(mid=mid,rpid=rid,root=root,parent=parent)))
                db.execute("INSERT INTO sends VALUES(?,?,'sent')",(BV+":"+target,rec))
            db.commit()
        save(self.duty/"guard-state.json",dict(pending={"6":1,"1":1}))
        logs=[dict(type="queue",bvid=BV,rpid=6),dict(type="queue",bvid=BV,rpid=1),
              dict(type="scan",bvids=[BV,"BV99ab34cd56"],errors=["BV99ab34cd56: failed"],ts=1000000),
              dict(type="scan",bvids=[BV],ownerUid="101",errors=["no"],ts=2000000)]
        (self.duty/"guard-log.jsonl").write_text("\n".join(map(json.dumps,logs)),"utf8")
        rows=self.project()
        self.assertEqual(("scanned","partial"),(rows[BV]["scan"],rows[WORK]["scan"]))
        for key in (BV,WORK):
            r=rows[key]["replyEvidence"]
            self.assertEqual((1,1,1),(r["reply"],r["followup"],r["pending"]))
            self.assertTrue(r["lastScan"])

    def test_separate_accounts_and_disabled_guard(self):
        from server import douyin_publications
        guard=CommentGuard(self.channel)
        with closing(guard.db()) as db:
            db.execute("INSERT INTO config VALUES(1,1,'鱼','current','99')")
        for account,key in (("current",WORK),("other","222")):
            self.channel.memory(dict(action="observe",event=dict(id="example-"+key,kind="channel-observation",
                source=locator("douyin",key),body=dict(kind="works",id=key,channel="douyin",account=account,title=key))))
        listed=douyin_publications(self.home,[])
        self.assertEqual([WORK],[r["title"] for r in listed])
        self.assertTrue(listed[0]["fromOwnList"])
        guard.request({"op":"guard-config","enabled":False})
        self.assertEqual(False,self.project()[WORK]["guardEnabled"])
        self.assertEqual([],douyin_publications(self.home,[]))

    def test_old_publication_receipt_survives_newer_same_work_replies(self):
        key="bilibili:public:"+BV
        self.channel.memory(dict(action="observe",event=dict(id=key,kind="publication",coverage="receipt",
               source=locator("bilibili",BV),body=dict(status="开放浏览",title="样片",bvid=BV))))
        logs=[dict(ts=1900000000000+i,type="queue",bvid=BV,rpid=i+122,text=key) for i in range(25)]
        (self.duty/"guard-log.jsonl").write_text("\n".join(map(json.dumps,logs)),"utf8")
        self.assertEqual("read_back",recover(self.home,self.creator,self.bili)["memory"])
        self.assertEqual(key,memories(self.home)[1]["bilibili",BV]["source"])

    def test_changed_account_cannot_inherit_receipt_and_inbox_error_is_partial(self):
        from server import douyin_publications
        save(self.path,self.record)
        recover(self.home,self.creator,self.dy)
        guard=CommentGuard(self.channel)
        self.channel.account.return_value="other"
        with closing(guard.db()) as db:
            db.execute("INSERT INTO config VALUES(1,1,'另一个','other','55')")
        self.assertEqual([],douyin_publications(self.home,[]))
        with self.assertRaises(PondError):recover(self.home,self.creator,self.dy)
        save(self.path,dict(self.record,account="other"))
        with self.assertRaises(PondError):recover(self.home,self.creator,self.dy)
        calls=self.creator.author_note.call_count
        with self.assertRaises(PondError):self.creator.request(dict(op="creator-receipt",id=WORK))
        self.assertEqual(calls,self.creator.author_note.call_count)
        self.path.unlink()
        self.assertEqual([],douyin_publications(self.home,[]))
        (self.duty/"guard-log.jsonl").write_text(json.dumps(dict(
            type="scan",bvids=[BV],ts=1000000,errors=["reply inbox: unavailable"])),"utf8")
        self.assertEqual("partial",self.project()[BV]["scan"])
