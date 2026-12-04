import asyncio
import json
import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import AsyncMock, patch
from lib import comment_prefill

class GuardRoutes(unittest.IsolatedAsyncioTestCase):
    async def test_queue_ownership_and_confirmation(self):
        with tempfile.TemporaryDirectory() as tmp:
            duty = Path(tmp)
            (duty / "guard-queue.json").write_text(json.dumps({"items":[{"bvid":"BVx","rpid":"20","root":"10"}]}))
            (duty / comment_prefill.FILENAME).write_text(json.dumps({"enabled":True,"prefix":"preset"}))
            send = AsyncMock(return_value="sent")
            generate = AsyncMock(return_value="定稿")
            reply = comment_prefill.reviewable(send,duty,generate)
            with patch.dict(os.environ, {"BILI_GUARD_EXCLUSIVE":"1","BILI_GUARD_ROUND":"1"}):
                self.assertFalse(json.loads(await reply("BVx","草稿",20,0))["sent"])
                self.assertFalse(json.loads(await reply("BVx","草稿",21,10))["sent"])
                self.assertEqual(json.loads(await reply("BVx","草稿",20,10))["draft"],"定稿")
                send.assert_not_awaited()
                self.assertEqual(await reply("BVx","定稿",20,10),"sent")
            with patch.dict(os.environ, {"BILI_GUARD_EXCLUSIVE":"1","BILI_GUARD_ROUND":"0"}):
                self.assertFalse(json.loads(await reply("BVx","文本",20,10))["sent"])
            send.assert_awaited_once_with(bvid="BVx",text="定稿",rpid=20,root=10)

    async def test_terra_required_without_module_skips_before_provider(self):
        with tempfile.TemporaryDirectory() as tmp, patch.dict(os.environ, {
            "BILI_TERRA_REQUIRED":"1", "BILI_TERRA_MODULE":"", "BILI_GUARD_ROUND":"0",
        }):
            with self.assertRaisesRegex(ValueError, "Terra"):
                await comment_prefill.prepare(Path(tmp), "BVx", 42, "草稿", "表达前缀")
