from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase, main
from unittest.mock import Mock
from creator_desk import CreatorDesk, save
from pond import PondError


class CreatorReceiptTest(TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        channel = Mock(home=Path(tmp.name))
        channel.account.return_value = "account"
        self.desk = CreatorDesk(channel)
        self.desk.root.mkdir(parents=True)
        self.path = self.desk.root / "draft.json"
        self.record = dict(stage="ready", account="account", before=["111"], title="本次作品", rehearsal=False)
        self.desk.recent = Mock(return_value={"222":{"id":"222","url":"https://www.douyin.com/video/222","title":""}})
        self.desk.remember = Mock()

    def test_douyin_description_preserves_text_and_paragraphs(self):
        from creator_desk import check_description
        editor=Mock()
        editor.inner_text.return_value="第一段\u200b\n\n 第二段\xa0A \n"
        check_description(editor,"第一段\r\n第二段 A")
        for changed in ("第一段第二段 A","第一段\n第二段 B","第二段 A\n第一段"):
            with self.assertRaises(RuntimeError):
                check_description(editor,changed)

    def receipt(self,key="222",matched=False):
        return self.desk.request(dict(op="creator-receipt", id=key, matched=matched))

    def test_rehearsal_and_old_post_never_count(self):
        save(self.path,self.record)
        with self.assertRaises(PondError): self.receipt("111",True)
        save(self.path,dict(self.record,rehearsal=True))
        with self.assertRaises(PondError): self.receipt(matched=True)
        self.desk.remember.assert_not_called()

    def test_id_only_requires_unambiguous_confirmation(self):
        save(self.path,self.record)
        with self.assertRaises(PondError): self.receipt()
        self.desk.recent.return_value["333"]={"id":"333"}
        with self.assertRaises(PondError): self.receipt(matched=True)
        self.desk.remember.assert_not_called()

    def test_retry_memory_without_reposting_or_relisting(self):
        save(self.path,self.record)
        self.desk.remember.side_effect=RuntimeError("offline")
        with self.assertRaises(PondError): self.receipt(matched=True)
        self.desk.remember.side_effect=None
        self.desk.recent.side_effect=AssertionError("receipt already verified")
        self.assertEqual("remembered", self.receipt()["stage"])
        self.assertEqual("remembered", self.receipt()["stage"])
        self.assertEqual(2,self.desk.remember.call_count)

    def test_missing_executable_and_timed_out_turn_still_return_receipt(self):
        from queue import Empty
        for failure in (TypeError("missing executable"), Empty()):
            with self.subTest(error=type(failure).__name__):
                save(self.path,self.record)
                self.desk.remember.side_effect=failure
                with self.assertRaises(PondError) as caught:
                    self.receipt(matched=True)
                self.assertEqual(caught.exception.status,503)
                self.assertEqual(self.desk.request(dict(op="creator-status"))["stage"],"receipt")
                self.assertEqual(self.desk.request(dict(op="creator-status"))["id"],"222")

    def test_longer_title_is_not_the_same_work(self):
        save(self.path,self.record)
        self.desk.recent.return_value["222"]["title"]="本次作品（预告）"
        with self.assertRaises(PondError): self.receipt(matched=True)
        self.desk.remember.assert_not_called()

    def test_switched_cli_account_rejected(self):
        save(self.path,self.record)
        self.desk.channel.account.side_effect=["account","other"]
        with self.assertRaises(PondError): self.receipt(matched=True)
        self.desk.remember.assert_not_called()


if __name__ == "__main__":
    main()
