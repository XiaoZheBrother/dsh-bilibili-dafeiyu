"""Exercise the production guard and delivery ledger without writing to Bilibili."""
import ast
import json
import os
import re
import sqlite3
import sys
import tempfile
import unittest
from datetime import datetime, timedelta, timezone
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, patch

from lib import comment_prefill

BV = "BV1QKkyzNEGA"
SOURCE = Path(__file__).parent / "vendor/bilibili-mcp/mcp_server.py"


class ReviewedDelivery(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.duty = Path(tmp.name)
        self.env = patch.dict(os.environ, {name: "1" for name in
            ("BILI_TERRA_REQUIRED", "BILI_GUARD_EXCLUSIVE", "BILI_GUARD_ROUND")})
        self.env.start()
        self.addCleanup(self.env.stop)
        self.items = [{"bvid": BV, "rpid": 20, "root": 0, "text": "肥鱼游戏玩的挺溜"},
                      {"bvid": BV, "rpid": 21, "root": 10, "text": "那下次还玩吗？",
                       "question": "游戏好玩吗？", "previous": "玩得挺开心的。"}]
        self.write("guard-queue.json", {"items": self.items})
        self.write("feiyu-policy.json", {"enabled": True, "accountUid": "42"})
        self.write("comment-prefill.json", {"enabled": True, "prefix": "照常表达"})
        self.post = AsyncMock()
        self.log = Mock()
        mod_patch = patch.dict(sys.modules, {"comment_prefill": comment_prefill})
        mod_patch.start()
        self.addCleanup(mod_patch.stop)
        source = ast.parse(SOURCE.read_text(encoding="utf8"))
        selected = [n for n in source.body if getattr(n, "name", "") in
                    ("feiyu_reserve", "feiyu_receipt", "bili_reply")]
        for node in selected:
            node.decorator_list = []
        scope = dict(globals(), __file__=str(self.duty/"mcp_server.py"),
                     _guard_log=self.log, get_cred=lambda: SimpleNamespace(dedeuserid="42"),
                     _comment_state=AsyncMock(return_value="visible"),
                     video=SimpleNamespace(Video=Mock(return_value=SimpleNamespace(
                         get_info=AsyncMock(return_value={"aid": 1, "bvid": BV, "owner": {"mid": 42}})))),
                     comment=SimpleNamespace(send_comment=self.post, CommentResourceType=SimpleNamespace(VIDEO=1)))
        exec(compile(ast.Module(selected, []), str(SOURCE), "exec"), scope)
        self.send = scope["bili_reply"]

    def write(self, name, value):
        (self.duty/name).write_text(json.dumps(value), encoding="utf8")

    async def exercise(self, i):
        item = self.items[i]
        parent, root = item["rpid"], item["root"]
        draft = ["嘿嘿，谢谢夸我！", "我还挺想再玩一次的。"][i]
        review = (comment_prefill.terra_approves if os.getenv("TEST_LIVE_TERRA") == "1"
                  else AsyncMock(return_value=True))
        self.post.return_value = {"rpid_str": "500", "root": root or parent, "parent": parent}
        reply = comment_prefill.reviewable(self.send, self.duty, AsyncMock(return_value=draft), review)
        result = json.loads(await reply(BV, draft, parent, root))
        self.assertTrue(result["success"], result)
        self.assertEqual(str(result["rpid"]), "500")
        self.assertEqual(self.post.await_args.kwargs["root"], root or parent)
        self.assertEqual(self.post.await_args.kwargs["parent"], parent)
        self.assertEqual(self.post.await_args.kwargs["text"], draft)
        self.assertFalse(json.loads(await reply(BV, draft, parent, root))["success"])
        self.post.assert_awaited_once()
        self.assertEqual(self.log.call_args.args[0]["new_rpid"], "500")

    async def test_short_comment(self):
        await self.exercise(0)

    async def test_followup(self):
        await self.exercise(1)

    async def test_invalid_receipts_are_held(self):
        for index, bad in enumerate(({}, {"rpid": 21}, {"rpid": True}, {"rpid": 500, "rpid_str": "501"},
                                     {"rpid": 500, "parent": 10}, {"rpid": 500, "root": 99})):
            target = 20 + index
            self.write("guard-queue.json", {"items": [{"bvid": BV, "rpid": target, "root": 0}]})
            self.post.return_value = dict({"root": target, "parent": target}, **bad)
            if index:
                # Each case is an independent round, outside the inter-send cooldown.
                with sqlite3.connect(self.duty/"feiyu-sends.sqlite3") as db:
                    db.execute("update sends set ts=0")
                db.close()
            reply = comment_prefill.reviewable(self.send, self.duty, AsyncMock(return_value="谢谢"), AsyncMock(return_value=True))
            self.assertEqual(json.loads(await reply(BV, "谢谢", target))["status"], "receipt_unconfirmed")
            self.assertEqual(json.loads(await reply(BV, "谢谢", target))["status"], "target_on_hold")
            self.assertFalse(self.log.call_args.args[0]["ok"])
        self.assertEqual(self.post.await_count, 6)

    async def test_rewrite_needs_its_own_approval_and_receipt(self):
        for enabled in (True, False):
            target = 20 if enabled else 21
            root = 0 if enabled else 10
            self.write("comment-prefill.json", {"enabled": enabled, "prefix": "照常表达"})
            self.post.return_value = {"rpid": 500 + target, "root": root or target, "parent": target}
            review = AsyncMock(side_effect=[False, True])
            retry = AsyncMock(return_value="这次修好桥啦。")
            wrapped = comment_prefill.reviewable(self.send, self.duty, AsyncMock(return_value="原稿"), review, retry)
            result = json.loads(await wrapped(BV, "原稿", target, root))
            self.assertTrue(result["success"])
            self.assertEqual(self.post.await_args.kwargs["text"], "这次修好桥啦。")
            self.assertEqual((review.await_count, retry.await_count), (2,1))

    async def test_unapproved_revision_can_retry_and_is_never_sent(self):
        wrapped = comment_prefill.reviewable(self.send, self.duty, AsyncMock(return_value="原稿"),
                                              AsyncMock(return_value=False), AsyncMock(return_value="第二稿"))
        for _ in range(2):
            self.assertEqual(json.loads(await wrapped(BV, "原稿",20))["status"], "revision_pending")
        self.assertFalse((self.duty/"guard-holds"/"20").exists())
        self.post.assert_not_awaited()

    async def test_rejection_and_queue_change(self):
        reject = comment_prefill.reviewable(self.send, self.duty, AsyncMock(return_value="草稿"), AsyncMock(return_value=False), AsyncMock(return_value="SKIP"))
        self.assertEqual(json.loads(await reject(BV,"草稿",20))["status"], "skipped_by_terra")
        async def changed(*_):
            self.write("guard-queue.json", {"items": []})
            return True
        stale = comment_prefill.reviewable(self.send, self.duty, AsyncMock(return_value="草稿"), changed)
        self.assertEqual(json.loads(await stale(BV,"草稿",21,10))["status"], "draft_expired")
        self.post.assert_not_awaited()
