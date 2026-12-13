"""Local evidence for a specific work. A submission, a note and a scan are distinct."""
from collections import defaultdict
from contextlib import closing
from datetime import datetime, timezone
import json
import re
import sqlite3

from douyin import valid_id
from pond import PondError


BV = re.compile(r"BV[0-9A-Za-z]{10}")
DY = re.compile(r"https://www\.douyin\.com/video/([1-9]\d{0,18})")
BILI = re.compile(r"https://www\.bilibili\.com/video/(BV[0-9A-Za-z]{10})/?")


def valid(platform,key):
    return isinstance(key,str) and bool((platform=="bilibili" and BV.fullmatch(key)) or
                                        (platform=="douyin" and valid_id(key)))


def obj(value):
    try:
        parsed=json.loads(value)
        return parsed if isinstance(parsed,dict) else {}
    except (ValueError,TypeError):
        return {}


def local(path):
    if not path.is_file():
        return {}
    try:
        return obj(path.read_text("utf-8-sig"))
    except OSError:
        return {}


def rows(path,sql,args=()):
    if not path.is_file():
        return []
    with closing(sqlite3.connect(path.resolve().as_uri()+"?mode=ro",uri=True,timeout=1)) as db:
        return db.execute(sql,args).fetchall()


def locator(platform,key):
    if not valid(platform,key):
        raise ValueError("Invalid work identity")
    return ("https://www.douyin.com/video/" if platform=="douyin" else
            "https://www.bilibili.com/video/")+key


def work_key(row):
    if row.get("platform")=="bilibili":
        return ("bilibili",row.get("bvid"))
    if row.get("platform")!="douyin":
        return (None,None)
    hit=DY.fullmatch(str(row.get("url","")))
    return ("douyin",hit.group(1)) if hit else (None,None)


def memories(home):
    """Read exact subjects independently of the chat recall budget or most-recent window."""
    file=home/"feiyu-runtime/character.sqlite3"
    results=defaultdict(dict)
    events=rows(file,"SELECT id,source,hash,body FROM experiences WHERE kind='publication' AND coverage='receipt' ORDER BY rowid")
    for source,url,hash_,body in events:
        m=DY.fullmatch(url) or BILI.fullmatch(url)
        if not m:
            continue
        key=m.group(1)
        platform="bilibili" if key.startswith("BV") else "douyin"
        if not valid(platform,key):
            continue
        proof=obj(body)
        if platform=="bilibili":
            if proof.get("bvid")!=key or str(proof.get("state",0)) not in ("0","开放浏览"):
                continue
            known=source in ("bilibili:publication:"+key+":0","bilibili:catalog:"+key)
            legacy=(source in ("bilibili:public:"+key,"bilibili:creator-status:"+key)
                    and "开放浏览" in (proof.get("status"),proof.get("状态"),proof.get("state_desc"),proof.get("state")))
            if not (known or legacy):
                continue
        elif (source!="douyin:publication:"+key or
              (str(proof.get("id"))!=key if proof else key not in body)):
            continue
        results[(platform,key)][source]=hash_
    proof_rows=rows(file,"""SELECT DISTINCT r.experience,r.hash,r.delivered,COALESCE(z.start,0)
        FROM read_receipts r JOIN experiences e ON e.id=r.experience AND e.hash=r.hash
        LEFT JOIN read_receipt_ranges z ON z.token=r.token WHERE e.kind='publication' AND r.delivered>0""")
    delivered=set(proof_rows)
    refs={k:index for index,ids in results.items() for k in ids}
    notes={}
    for subject,at,payload in rows(file,"SELECT subject,at,payload FROM authored WHERE kind='creation' ORDER BY rowid"):
        record=obj(payload)
        if record.get("state")!="ready" or not isinstance(record.get("sources"),list):
            continue
        prefix,_,work=subject.partition("-work-")
        index=("bilibili" if prefix=="bili" else prefix,work)
        # Early channel debuts used a platform subject with one exact publication receipt.
        if not work and len(record["sources"])==1 and isinstance(record["sources"][0],str):
            real=refs.get(record["sources"][0])
            if real and subject.startswith(real[0]+"-") and "-work-" not in subject:
                index=real
        if index not in results:
            continue
        ids=results[index]
        proof=record.get("sourceCoverage")
        if not isinstance(proof,list):
            continue
        for p in proof:
            if not isinstance(p,dict) or not isinstance(p.get("id"),str):
                continue
            key=p["id"]
            if (key in ids and key in record["sources"] and p.get("hash")==ids[key]
                    and isinstance(p.get("delivered"),int) and isinstance(p.get("start",0),int)
                    and (key,ids[key],p["delivered"],p.get("start",0)) in delivered):
                notes[index]={"source":key,"rememberedAt":at}
    return results,notes


def account_catalog(home):
    uid=str(local(home/"bili-duty/feiyu-policy.json").get("accountUid",""))
    catalog=local(home/"bili-duty/guard-catalog.json")
    own=str(catalog.get("ownerUid",""))==uid and uid.isdigit()
    videos=catalog.get("videos")
    catalog_ids={row["bvid"]:row for row in videos if isinstance(row,dict) and
                 valid("bilibili",row.get("bvid"))} if own and isinstance(videos,list) else {}
    return uid if uid.isdigit() else "",catalog_ids,catalog.get("complete") is True


def submissions(home,uid):
    result={}
    if not uid:
        return result
    for title,day,receipt in rows(home/"feiyu-runtime/media.sqlite3",
            "SELECT title,day,receipt FROM sends WHERE uid=? AND kind='投稿' AND receipt IS NOT NULL ORDER BY rowid",(uid,)):
        data=obj(receipt)
        bv=data.get("bvid")
        if valid("bilibili",bv):
            result[bv]={"scheduledAt":data.get("scheduledAt"),"title":title,"recordedAt":day}
    return result


def dy_receipt(home):
    item=local(home/"douyin-channel/creator/draft.json")
    if (item.get("stage") not in ("receipt","remembered") or item.get("rehearsal") is not False
            or not valid("douyin",item.get("id")) or not item.get("account") or not item.get("title")
            or not isinstance(item.get("row"),dict)):
        return {}
    key=item["id"]
    return item if item["row"].get("id")==key and item["row"].get("url")==locator("douyin",key) else {}


def check_owner(home,key,account):
    """A mixed backup must not bind an older account's note to the current draft."""
    results=rows(home/"feiyu-runtime/character.sqlite3",
                 "SELECT body FROM experiences WHERE id=? AND kind='publication'",("douyin:publication:"+key,))
    if results:
        owner=obj(results[0][0]).get("account")
        if owner and owner!=account:
            raise PondError(409,"本地发布记录属于其他账号，已停止补记")


def observed():
    return {"reply":0,"followup":0,"pending":0,"seen":False,"lastScan":None,"partial":False}


def bili_scans(home,uid):
    stats=defaultdict(observed)
    if not uid:
        return stats
    duty=home/"bili-duty"
    pending=local(duty/"guard-state.json").get("pending",{})
    pending=set(pending) if isinstance(pending,dict) else set()
    queued={}
    for name in ("guard-log.jsonl.1","guard-log.jsonl"):
        file=duty/name
        if not file.is_file():
            continue
        for line in file.read_text("utf-8-sig").splitlines():
            r=obj(line)
            if str(r.get("ownerUid",uid))!=uid:
                continue
            if r.get("type")=="queue":
                key=str(r.get("rpid"))
                if key in pending:
                    queued[key]=r.get("bvid")
            if r.get("type")!="scan" or not isinstance(r.get("bvids"),list):
                continue
            try:
                stamp=datetime.fromtimestamp(float(r["ts"])/1000,timezone.utc).isoformat()
            except (KeyError,OSError,ValueError,OverflowError,TypeError):
                continue
            failures=set()
            general_failure=False
            for issue in r.get("errors") or []:
                prefix=str(issue).split(":",1)[0]
                if valid("bilibili",prefix):
                    failures.add(prefix)
                elif prefix!="at":
                    general_failure=True
            for key in r["bvids"]:
                if valid("bilibili",key):
                    stats[key].update(lastScan=stamp,partial=general_failure or key in failures,seen=True)
    replies=set()
    for target,record in rows(duty/"feiyu-sends.sqlite3","SELECT target,receipt FROM sends WHERE state='sent' AND receipt IS NOT NULL"):
        bv,_,parent=target.partition(":")
        if not valid("bilibili",bv) or not re.fullmatch(r"[1-9]\d*",parent):
            continue
        item=obj(record)
        reply=item.get("reply")
        if not isinstance(reply,dict) or str(reply.get("mid_str") or reply.get("mid"))!=uid:
            continue
        rid=str(item.get("rpid_str") or reply.get("rpid_str") or item.get("rpid") or reply.get("rpid"))
        actual=str(reply.get("parent_str") or reply.get("parent") or item.get("parent_str") or item.get("parent"))
        root=str(reply.get("root_str") or reply.get("root") or item.get("root_str") or item.get("root"))
        if actual!=parent or not re.fullmatch(r"[1-9]\d*",rid) or (bv,rid) in replies:
            continue
        if (not root.isdigit() or int(root)==0 or rid==parent or
                any(str(x)!=rid for x in (item.get("rpid_str"),reply.get("rpid_str"),reply.get("rpid"),item.get("rpid")) if x is not None)):
            continue
        replies.add((bv,rid))
        if queued.get(parent)==bv:
            queued.pop(parent)
        stats[bv]["followup" if root!=parent else "reply"]+=1
    for bv in queued.values():
        if valid("bilibili",bv):
            stats[bv]["pending"]+=1
    return stats


def douyin_account(home):
    current=rows(home/"douyin-channel/comment-guard.sqlite3","SELECT enabled,account FROM config WHERE id=1")
    if not current:
        return None,""
    return bool(current[0][0]),current[0][1] or ""


def douyin_scans(home):
    file=home/"douyin-channel/comment-guard.sqlite3"
    stats=defaultdict(observed)
    enabled,account=douyin_account(home)
    if not account:
        return stats,enabled,""
    if rows(file,"SELECT name FROM sqlite_master WHERE type='table' AND name='work_scans'"):
        for work,stamp,partial in rows(file,"SELECT work,at,partial FROM work_scans WHERE account=?",(account,)):
            stats[work].update(seen=True,lastScan=stamp,partial=bool(partial))
    used=set()
    for work,cid,parent,state,receipt in rows(file,"SELECT work,cid,parent,state,receipt FROM replies WHERE account=?",(account,)):
        if not (valid_id(work) and valid_id(cid)):
            continue
        item=stats[work]
        item["seen"]=True
        if state=="confirmed" and valid_id(receipt) and receipt!=cid:
            if (work,receipt) in used:
                continue
            used.add((work,receipt))
            item["followup" if valid_id(parent) else "reply"]+=1
        elif state!="skipped":
            item["pending"]+=1
    return stats,enabled,account


def annotate(home,works,warnings):
    uid,catalog,complete=account_catalog(home)
    draft=dy_receipt(home)
    def safe(fn,fallback):
        try:
            return fn()
        except (sqlite3.Error,TypeError,ValueError,OSError,AttributeError):
            warnings.append("部分作品回执或巡检资料暂时不可读，保留原记录。")
            return fallback
    sent=safe(lambda:submissions(home,uid),{})
    memory=safe(lambda:memories(home),None)
    sources,notes=memory or ({},{})
    bili=safe(lambda:bili_scans(home,uid),None)
    dy,dy_enabled,account=safe(lambda:douyin_scans(home),(None,None,""))
    by_id={work_key(row):row for row in works}
    for key,rec in list(sent.items())[-50:]:
        if ("bilibili",key) not in by_id:
            row=dict(platform="bilibili",bvid=key,url=locator("bilibili",key),
                     title=rec["title"],recordedAt=rec["recordedAt"])
            works.append(row)
            by_id[("bilibili",key)]=row
    if draft and account and account!=draft["account"]:
        draft={}
    if draft:
        try:
            check_owner(home,draft["id"],draft["account"])
        except (PondError,sqlite3.Error):
            warnings.append("抖音作品来源未能核实，暂不提供补记。")
            draft={}
    if draft and ("douyin",draft["id"]) not in by_id:
        works.append(dict(platform="douyin",title=draft["title"],url=locator("douyin",draft["id"])))
    for row in works:
        platform,key=index=work_key(row)
        if not valid(platform,key):
            continue
        is_bili=platform=="bilibili"
        seen_draft=not is_bili and draft.get("id")==key
        record=sent.get(key) if is_bili else None
        official=bool(seen_draft or (is_bili and (key in catalog or index in sources))
                      or (not is_bili and row.get("fromOwnList")))
        status=("public" if official else "scheduled" if record and record.get("scheduledAt") else
                "submitted" if record or index in sources else "listed")
        info=bili if is_bili else dy
        scan=info.get(key,observed()) if info is not None else None
        queued=bool(is_bili and key in catalog and (complete or key==next(iter(catalog),None)))
        patrol=("unknown" if scan is None else "partial" if scan["partial"] else "scanned" if scan["lastScan"]
                else "observed" if scan["seen"] else "catalog" if queued else "unseen")
        recall=("unknown" if memory is None else "read_back" if index in notes else
                "waiting" if official or index in sources else "not_due")
        row["delivery"]={"work":key,"platformState":status,"scheduledAt":(record or {}).get("scheduledAt"),
            "memory":recall,"rememberedAt":notes.get(index,{}).get("rememberedAt"),
            "memoryRetry":(recall=="waiting" and ((is_bili and key in catalog) or seen_draft)) or
                          (recall=="read_back" and seen_draft and draft["stage"]=="receipt"),
            "scan":patrol,"inRotation":queued if is_bili else None,
            "guardEnabled":None if is_bili else dy_enabled,
            "replyEvidence":scan}


def recover(home,creator,body):
    """The caller can only request a local note. No browser, upload or guard API here."""
    if (not isinstance(body,dict) or set(body)!={"platform","work"}
            or not valid(body.get("platform"),body.get("work"))):
        raise PondError(400,"只接受平台和作品号")
    platform,key=body["platform"],body["work"]
    index=(platform,key)
    if not creator.lock.acquire(blocking=False):
        raise PondError(409,"工作台正在核对回执，请稍后刷新")
    try:
        try:
            _,notes=memories(home)
            if platform=="bilibili":
                uid,catalog,_=account_catalog(home)
                if key not in catalog:
                    raise PondError(409,"请先在当前账号的公开作品清单中核实该投稿")
                title=catalog[key].get("title") or key
            else:
                record=dy_receipt(home)
                _,guard_account=douyin_account(home)
                if (record.get("id")!=key or (guard_account and guard_account!=record.get("account"))
                        or creator.channel.account()!=record.get("account")):
                    raise PondError(409,"作品号或当前账号与本机回执不符")
                check_owner(home,key,record["account"])
                title=record["title"]
            if index not in notes:
                if platform=="douyin":
                    creator.remember(record,record["row"])
                else:
                    creator.remember_work(platform,key,title)
                _,notes=memories(home)
                if index not in notes:
                    raise PondError(503,"回执已保留，尚未回读到有来源的创作记忆")
            if platform=="douyin" and record["stage"]!="remembered":
                from creator_desk import save
                record.update(stage="remembered",message="大肥鱼已记下并回读发布记录")
                save(home/"douyin-channel/creator/draft.json",record)
            return {"platform":platform,"work":key,"memory":"read_back","at":notes[index]["rememberedAt"]}
        except PondError:
            raise
        except Exception as err:
            raise PondError(503,"原回执保留，补记暂未确认。请刷新查看，无需重新投稿") from err
    finally:
        creator.lock.release()
