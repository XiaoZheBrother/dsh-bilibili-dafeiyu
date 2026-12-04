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
