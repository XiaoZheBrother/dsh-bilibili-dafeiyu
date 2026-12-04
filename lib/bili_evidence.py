import re
from collections import OrderedDict
import json, os
from pathlib import Path

def read(path):
    return json.loads(path.read_text('utf-8-sig'))


def entries(kind,result):
    bv=result.get("bvid","")
    if not re.fullmatch(r"BV[A-Za-z0-9]{10}",bv):return []
    link="https://www.bilibili.com/video/"+bv+"/"
    rows=[]
    if kind=="bili_subtitle":
        page=result.get("page",1)
        for c in result.get("timed",[]):
            at,end=c["start"],c["end"]
            if not 0<=at<=end or not c["text"].strip():continue
            rows.append(dict(kind="video",locator=f"p{page}@{at}",bvid=bv,page=page,at=at,end=end,text=c["text"][:1000],url=f"{link}?p={page}&t={at}",evidence="视频字幕"))
    elif kind=="bili_comments":
        try:
            duty=Path(os.environ.get("BILI_DUTY_HOME") or Path(__file__).resolve().parent)
            partner=read(duty/"share-target.json").get("uid") if (duty/"share-target.json").is_file() else None
            self_uid=read(duty/"feiyu-policy.json")["accountUid"]
        except (OSError,ValueError,KeyError,TypeError):return []
        for main in result.get("comments",[]):
            for c in [main,*main.get("top_replies",[])]:
                rid=str(c.get("rpid",""))
                if not rid.isdigit() or int(rid)<=0 or not c.get("mid") or str(c["mid"]) in (str(partner),str(self_uid)):continue
                if not c.get("content","").strip():continue
                row=dict(kind="comment",locator=rid,bvid=bv,text=c["content"][:1000],url=link+"#reply"+rid,evidence="平台返回的评论文字",parent=str(c.get("parent",0)),root=str(c.get("root",0)))
                if c is not main and c.get("parent")==main.get("rpid") and main.get("mid") and str(main["mid"]) not in (str(partner),str(self_uid)):
                    row["parent_text"]=main.get("content","")[:300]
                rows.append(row)
    return rows

class RecentReads:
    def __init__(self):self.pages=OrderedDict()
    def observe(self,tool,result):
        for row in entries(tool,result):
            key=(row["bvid"],row["locator"])
            self.pages[key]=row
            self.pages.move_to_end(key)
        while len(self.pages)>4096:self.pages.popitem(last=False)
    def resolve(self,bvid,comment_id,page,seconds):
        if comment_id:
            row=self.pages.get((bvid,str(comment_id)))
            if row and row["kind"]=="comment":return row
        elif seconds is not None:
            for row in reversed(self.pages.values()):
                if row["bvid"]==bvid and row["kind"]=="video" and row["page"]==page and row["at"]<=seconds<=row["end"]:return row
        raise ValueError("请选本轮已读取的评论 rpid 或字幕的分P和秒数；搭档反馈和自己的发言不作为外部表达来源")
