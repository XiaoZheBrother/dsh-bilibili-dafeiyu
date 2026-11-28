import argparse
import hashlib
import json
import os
from pathlib import Path
import sqlite3
import sys

import numpy as np

ROOT=Path(os.environ['DSH_EPISODIC_ROOT']).resolve()
import memory_semantic as local


def load(p):
    return json.loads(p.read_text('utf-8-sig'))


def digest(b):
    return hashlib.sha256(b).hexdigest()


def import_notes(folder, partition):
    """Index exact actor text with an immutable snapshot and a JSON pointer or paragraph offset."""
    from datetime import datetime,timezone
    import shutil
    trace=folder/'records/trace.json'
    reflection=folder/'afterword/reflection.txt'
    obj=load(trace)
    if not obj['complete']:
        raise ValueError('Viewing is incomplete')
    sources=ROOT/'episodic-sources'
    sources.mkdir(exist_ok=True)
    def snapshot(p):
        data=p.read_bytes(); sha=digest(data)
        target=sources/(sha+p.suffix)
        if not target.exists():target.write_bytes(data)
        if digest(target.read_bytes())!=sha:raise ValueError('Invalid snapshot')
        return str(target),sha
    rows=[]
    snap,sha=snapshot(trace)
    for k,v in obj['viewpoints'].items():
        pointer='/viewpoints/'+k.replace('~','~0').replace('/','~1')+'/text'
        rows.append((v['text'],snap,sha,pointer,v['updated_at'],str(trace),'personal_view',v['status']))
    snap,sha=snapshot(reflection)
    import re
    raw=reflection.read_bytes().decode('utf-8-sig')
    for m in re.finditer(r'\S[^\r\n]*',raw):
        rows.append((m[0],snap,sha,f'chars:{m.start()}:{m.end()}',None,str(reflection),'afterword','recorded'))
    return index_rows(rows,partition)

def index_rows(rows,partition):
    from datetime import datetime,timezone
    db=sqlite3.connect(ROOT/'character.sqlite3',timeout=10)
    vectors=local.index_db(ROOT)
    db.execute('CREATE TABLE IF NOT EXISTS episodic_sources(id TEXT PRIMARY KEY,partition TEXT NOT NULL,snapshot TEXT NOT NULL,digest TEXT NOT NULL,locator TEXT NOT NULL,cursor REAL,original TEXT NOT NULL,role TEXT NOT NULL,status TEXT NOT NULL)')
    encoder=local.model(ROOT)
    for body,snap,sha,loc,cursor,original,role,status in rows:
        ident='episode:'+digest((partition+sha+loc).encode());source=original+'#'+loc
        payload=dict(kind='episode-note',source=source,occurred=None,coverage='model-authored',body=body)
        h=digest(json.dumps(payload,ensure_ascii=False,separators=(',',':')).encode())
        pieces=[(i,body[i:i+480]) for i in range(0,len(body),400)]
        if not vectors.execute('SELECT 1 FROM chunks WHERE id=? AND hash=? AND model=?',(ident,h,local.MODEL)).fetchone():
            vs=encoder.passage_embed([x for _,x in pieces])
            with vectors:
                for (i,part),v in zip(pieces,vs):
                    vectors.execute('INSERT OR REPLACE INTO chunks VALUES(?,?,?,?,?,?)',(ident,h,local.MODEL,i,part,np.asarray(v,dtype=np.float32).tobytes()))
        with db:
            db.execute('INSERT OR IGNORE INTO experiences VALUES(?,?,?,?,?,?,?,?)',(ident,'episode-note',source,None,datetime.now(timezone.utc).isoformat(),'model-authored',body,h))
            db.execute('INSERT OR IGNORE INTO episodic_sources VALUES(?,?,?,?,?,?,?,?,?)',(ident,partition,snap,sha,loc,cursor,original,role,status))
    db.close();vectors.close()
    return len(rows)


def recall(encoder, situation, scene, scope='any'):
    if not isinstance(situation,str) or not situation.strip() or len(situation)>500:raise ValueError('Invalid scene query')
    if scope not in ('any','within','across'):raise ValueError('Invalid scope')
    scene=scene.strip('/')
    if not scene:raise ValueError('Scene required')
    vec=np.asarray(next(encoder.query_embed(situation)),dtype=np.float32)
    with sqlite3.connect((ROOT/'character.sqlite3').as_uri()+'?mode=ro',uri=True) as db:
        db.execute('ATTACH DATABASE ? AS idx',((ROOT/'memory-vectors.sqlite3').as_uri()+'?mode=ro',))
        hits={}
        for ident,part,sha,locator,cursor,original,role,status,text,raw in db.execute('SELECT s.id,s.partition,s.digest,s.locator,s.cursor,s.original,s.role,s.status,e.body,c.vector FROM episodic_sources s JOIN experiences e ON e.id=s.id JOIN idx.chunks c ON c.id=e.id AND c.hash=e.hash AND c.model=?',(local.MODEL,)):
            inside=part==scene or part.startswith(scene+'/')
            if (scope=='within' and not inside) or (scope=='across' and inside):continue
            v=np.frombuffer(raw,dtype=np.float32); score=float(v@vec/(np.linalg.norm(v)*np.linalg.norm(vec)))
            if score<.56 or score<=hits.get(ident,{}).get('score',0):continue
            hits[ident]=dict(id=ident,partition=part,body=text,source=original,locator=locator,sha256=sha,at=cursor,role=role,status=status,score=round(score,4),rank=score+(.025 if inside else 0))
    # Weak semantic matches across domains need independent lexical support.
    # Use document frequency across all indexed episodes, not title or character lists.
    import re, collections
    def grams(text):
        runs=re.findall(r'[一-鿿]+|[a-zA-Z0-9]+',text.lower())
        return {run[i:i+2] for run in runs if not run.isascii() for i in range(len(run)-1)} | {run for run in runs if run.isascii() and run.isalpha() and len(run)>=3}
    with sqlite3.connect((ROOT/'character.sqlite3').as_uri()+'?mode=ro',uri=True) as docs:
        frequency=collections.Counter()
        count=0
        for (body,) in docs.execute('SELECT e.body FROM episodic_sources s JOIN experiences e ON s.id=e.id'):
            frequency.update(grams(body));count+=1
    q=grams(situation)
    found=[];seen=set();cost=0
    for item in sorted(hits.values(),key=lambda x:-x['rank']):
        item.pop('rank')
        shared=sorted(w for w in q & grams(item['body']) if frequency[w]<=max(1,count//4))
        inside=item['partition']==scene or item['partition'].startswith(scene+'/')
        if not inside and item['score']<.60 and not shared:continue
        item['matching_terms']=shared[:8]
        item['snapshot']=str(ROOT/'episodic-sources'/(item['sha256']+Path(item['source']).suffix))
        size=len(item['body'].encode())
        if item['body'] in seen or cost+size>2200:continue
        found.append(item);seen.add(item['body']);cost+=size
        if len(found)==3:break
    return found


if __name__=='__main__':
    sys.stdin.reconfigure(encoding='utf8');sys.stdout.reconfigure(encoding='utf8')
    if sys.argv[1]=='import':
        print(import_notes(Path(sys.argv[2]),sys.argv[3]))
    else:
        q=json.load(sys.stdin)
        print(json.dumps(recall(local.model(ROOT),q['query'],q['scene'],q.get('scope','any')),ensure_ascii=False))
