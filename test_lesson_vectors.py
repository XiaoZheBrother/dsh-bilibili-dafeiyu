import json
from contextlib import closing
from pathlib import Path
import sqlite3
import tempfile
from unittest import TestCase, mock, skipUnless
from importlib.util import find_spec
from lib import memory_semantic as vectors


@skipUnless(find_spec("numpy"), "optional NumPy vector tests")
class RecallHeadTests(TestCase):
    def test_withdrawn_candidates_do_not_consume_top_thirty(self):
        class Encoder:
            @staticmethod
            def query_embed(text):
                yield [1,0]

            @staticmethod
            def passage_embed(texts,batch_size):
                for text in texts:
                    yield [0.7,0.7] if "valid" in text else [1,0]

        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            with closing(sqlite3.connect(root/"character.sqlite3")) as db:
                db.execute("CREATE TABLE experiences(id TEXT PRIMARY KEY,hash,body,kind)")
                db.execute("CREATE TABLE production_journal(id TEXT PRIMARY KEY,record,previous TEXT UNIQUE)")
                for n in range(31):
                    body=json.dumps(dict(state="accepted",text="valid" if n==30 else str(n)))
                    db.execute("INSERT INTO experiences VALUES(?,?,?,?)",(str(n),str(n),body,"production-lesson"))
                    db.execute("INSERT INTO production_journal VALUES(?,?,NULL)",(str(n),body))
                db.commit()
                self.assertEqual(31,vectors.build(root,Encoder())["indexedChunks"])
                db.executemany("INSERT INTO production_journal VALUES(?,?,?)",
                    [("next"+str(n),json.dumps(dict(state="rejected")),str(n)) for n in range(30)])
                db.commit()
            with mock.patch.object(vectors,"model",return_value=Encoder()):
                self.assertEqual(["30"],[x["id"] for x in vectors.query(root,"query")["hits"]])
