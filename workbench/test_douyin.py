from contextlib import closing
import sqlite3
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from douyin import Douyin
from pond import PondError


class SharedChannelTest(unittest.TestCase):
    def test_both_directions_and_duplicate_import(self):
        with tempfile.TemporaryDirectory() as tmp:
            channel = Douyin(Path(tmp))
            channel.memory({'action':'observe','event':{'id':'bili:example','kind':'interaction',
                'source':'BV-example','body':'蓝鲸拼图'}})
            payload={'VideoList':[{'ItemId':'1234567890123456789','Title':'鲸尾纸船'}]}
            with patch.object(channel,'account',return_value='account-a'), patch.object(channel,'run',return_value=payload):
                for _ in range(2):
                    self.assertEqual(channel.request({'op':'works'})['items'][0]['title'],'鲸尾纸船')
            found = channel.request({'op':'recall','query':'蓝鲸拼图'})['items']
            self.assertIn('BV-example',[row['source'] for row in found])
            result = channel.memory({'action':'recall','query':'鲸尾纸船','scene':'chat'})
            self.assertTrue(any(row['source'].endswith('1234567890123456789') for row in result['items']))
            with closing(sqlite3.connect(Path(tmp)/'feiyu-runtime/character.sqlite3')) as db:
                self.assertEqual(db.execute("select count(*) from experiences where id like 'douyin:%'").fetchone()[0],1)

    def test_switched_account_never_imports(self):
        channel=Douyin(Path.cwd())
        with patch.object(channel,'account',side_effect=['a','b']), patch.object(channel,'run',return_value={'list':[{'item_id':'123'}]}), patch.object(channel,'memory') as memory:
            with self.assertRaises(PondError):
                channel.request({'op':'favorites'})
            memory.assert_not_called()

    def test_scopes_are_specific_to_the_operation(self):
        channel=Douyin(Path.cwd())
        with patch.object(channel,'run',return_value={'logged_in':True,'open_id':'id','reauthorization_required':True,'missing_scopes':['avatar','user.video.list.info']}):
            self.assertTrue(channel.account('user.video.engagement.records'))
            with self.assertRaises(PondError):
                channel.account('user.video.list.info')

    def test_expired_cli_identity_allows_list_to_renew_but_does_not_clear_binding(self):
        channel=Douyin(Path.cwd())
        # CLI 1.0.12 omits the legacy token_expired field.
        status=dict(logged_in=False,credential_status='expired',open_id='original')
        with patch.object(channel,'run',return_value=status):
            account=channel.account('user.video.list.info',before_read=True)
            self.assertTrue(account)
            self.assertIsNone(channel.account())
            self.assertIsNone(channel.account('user.video.list.info'))
        with patch.object(channel,'run',return_value=dict(token_expired=True,open_id='original')):
            self.assertEqual(channel.account('user.video.list.info',before_read=True),account)
        for data in (dict(logged_in=False,credential_status='expired'),
                     dict(status,credential_status='missing')):
            with patch.object(channel,'run',return_value=data):
                self.assertIsNone(channel.account('user.video.list.info'))
        with patch.object(channel,'run',return_value=dict(status,missing_scopes=['user.video.list.info'])):
            with self.assertRaises(PondError):
                channel.account('user.video.list.info')

    def test_expired_read_requires_same_valid_account_after_refresh(self):
        channel=Douyin(Path.cwd())
        expired=dict(open_id='first',credential_status='expired',logged_in=False)
        valid=dict(open_id='first',credential_status='valid',logged_in=True)
        for op in ('works','favorites','text'):
            payload={'high_quality_text':'原文'} if op=='text' else {'ItemIds':['123']}
            for after in (expired,dict(expired,logged_in=True),dict(valid,open_id='other'),{},
                          dict(valid,missing_scopes=['user.video.list.info','user.video.engagement.records'])):
                with self.subTest(op=op,after=after), patch.object(channel,'run',side_effect=[expired,payload,after]), patch.object(channel,'memory') as memory:
                    with self.assertRaises(PondError):
                        channel.request({'op':op,'id':'123'})
                    memory.assert_not_called()
            with patch.object(channel,'run',side_effect=[expired,payload,valid]), patch.object(channel,'memory') as memory:
                row=channel.request({'op':op,'id':'123'})
                if op=='text':
                    self.assertEqual(row['text'],'原文')
                    memory.assert_not_called()
                else:
                    self.assertEqual(row['items'][0]['id'],'123')
                    memory.assert_called_once()

    def test_login_never_accepts_an_expired_status(self):
        channel=Douyin(Path.cwd())
        with patch.object(channel,'run',side_effect=[dict(logged_in=True,open_id='id',credential_status='expired'),{'status':'pending'},{}]) as run:
            self.assertFalse(channel.request({'op':'login'})['connected'])
            self.assertEqual(run.call_args_list[1].args,('auth','login','--begin','--force'))

    def test_login_click_reissues_but_completion_never_reissues(self):
        channel=Douyin(Path.cwd())
        with patch.object(channel,'run',side_effect=[{'logged_in':False},{'status':'pending'},{}]) as run:
            channel.request({'op':'login'})
            self.assertEqual(run.call_args_list[1].args,('auth','login','--begin','--force'))
        with patch.object(channel,'run',side_effect=[{'status':'success'},{'logged_in':True,'open_id':'x'}]) as run:
            self.assertTrue(channel.request({'op':'complete'})['connected'])
            self.assertEqual(run.call_args_list[0].args,('auth','login','--complete'))
        with patch.object(channel,'run',return_value={'logged_in':True,'open_id':'x'}) as run:
            self.assertTrue(channel.request({'op':'login'})['connected'])
            run.assert_called_once_with('auth','status')
