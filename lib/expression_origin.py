"""Persist an independently recallable preference with its observed evidence."""
import hashlib
import json
import os
from pathlib import Path
from character_bridge import invoke

def commit(source,note):
    duty=Path(os.environ.get('BILI_DUTY_HOME') or Path(__file__).resolve().parent)
    uid=str(json.loads((duty/'feiyu-policy.json').read_text('utf-8-sig'))['accountUid'])
    body={'author':uid,'takeaway':note,'evidence':source,'role':'self_expression_preference'}
    stable=json.dumps(body,ensure_ascii=False,sort_keys=True).encode()
    identity='expression:'+hashlib.sha256(stable).hexdigest()
    return invoke({'action':'observe','event':{'id':identity,'kind':'expression_learning',
                  'source':source['url'],'coverage':'model-authored','body':body}})
