"""Official CLI channel. Only projected work metadata enters the character ledger."""
import base64
import hashlib
import json
import os
import re
import shutil
import subprocess
import tempfile
import threading
from pathlib import Path

from pond import PondError


def object_rows(data, favorites=False):
    """Accept API list envelopes without interpreting nested authors as works."""
    if not isinstance(data,dict):
        raise PondError(502,'抖音返回了尚未识别的作品数据')
    for key in ('ItemIds','ItemIDs','item_ids'):
        if isinstance(data.get(key),list):
            return [{'item_id':item} for item in data[key]]
    if favorites and isinstance(data.get('favorites'),list):
        return data['favorites']
    for key in ('VideoList', 'AwemeList', 'ItemList', 'List', 'video_list', 'aweme_list', 'item_list', 'list', 'items', 'videos'):
        if isinstance(data.get(key), list):
            return data[key]
    for key in ('data', 'Data'):
        if isinstance(data.get(key), dict):
            return object_rows(data[key], favorites)
    raise PondError(502, '抖音返回了尚未识别的作品列表格式')


def valid_id(value):
    return isinstance(value,str) and re.fullmatch(r'[1-9][0-9]{0,18}',value) and int(value)<=2**63-1


def projection(row):
    if not isinstance(row, dict):
        return None
    key = next((str(row[k]) for k in ('aweme_id','item_id','video_id','AwemeId','AwemeID','ItemId','ItemID','VideoId','VideoID') if row.get(k)), '')
    if not valid_id(key):
        return None
    title = next((row[k] for k in ('desc','title','Desc','Title','Description') if isinstance(row.get(k), str)), '')
    return {'id':key,'title':title[:500],'url':'https://www.douyin.com/video/'+key}


class Douyin:
    def __init__(self, home):
        self.home = home.resolve()
        self.lock = threading.Lock()
        self.creator_browser = threading.Lock()

    def run(self, *args):
        name = 'douyin-open-cli'
        exe = shutil.which(name)
        if not exe and os.name == 'nt':
            exe = Path(os.environ['LOCALAPPDATA'])/name/'bin'/(name+'.exe')
        if not exe or not Path(exe).is_file():
            raise PondError(503, '请先安装抖音官方 CLI')
        env = {**os.environ, 'DOUYIN_OPEN_CLI_CONFIG_DIR':str(self.home/'douyin-channel/cli')}
        try:
            proc = subprocess.run([str(exe), *args], capture_output=True, timeout=30, env=env)
            obj = json.loads(proc.stdout)
        except (OSError, ValueError, subprocess.TimeoutExpired):
            raise PondError(502, '抖音 CLI 暂未返回有效结果') from None
        if not isinstance(obj,dict):
            raise PondError(502,'抖音 CLI 返回数据格式异常')
        if proc.returncode or obj.get('ok') is not True:
            code = str((obj.get('error') or {}).get('code',''))
            raise PondError(409, '抖音请求未完成 · '+(code if re.fullmatch(r'[A-Z_0-9]{1,60}',code) else '请检查授权'))
        if not isinstance(obj.get('data'),dict):
            raise PondError(502,'抖音 CLI 返回数据格式异常')
        return obj['data']

    @staticmethod
    def expired(status):
        return status.get("token_expired") is True or status.get("credential_status")=="expired"

    def account(self, scope=None, *, before_read=False):
        data = self.run('auth','status')
        if scope and scope in (data.get('missing_scopes') or []):
            raise PondError(409,'抖音账号尚未授权这项功能')
        # Only a scoped read may use an expired identity. The CLI refreshes on
        # the business request, never on auth status. An expired ticket alone
        # cannot authorize a write, account binding or a completed login.
        if not data.get('open_id'):
            return None
        if self.expired(data):
            if not (before_read and scope):
                return None
        elif data.get('logged_in') is not True:
            return None
        return hashlib.sha256(str(data['open_id']).encode()).hexdigest()

    def memory(self, payload):
        cli = Path(__file__).resolve().parents[1]/'character-cli.mjs'
        try:
            proc = subprocess.run(['node',str(cli)],input=json.dumps(payload).encode(),capture_output=True,
                                  env={**os.environ,'DSH_HOME':str(self.home)},timeout=45,check=True)
            return json.loads(proc.stdout)
        except (ValueError,OSError,subprocess.SubprocessError):
            raise PondError(503, '共享记忆操作未获确认，可重新读取核对') from None

    def request(self, body):
        if not isinstance(body,dict):
            raise PondError(400,'请求格式错误')
        op = body.get('op')
        if op == 'recall':
            query = body.get('query')
            if not isinstance(query,str) or not 1<=len(query.strip())<=200:
                raise PondError(400,'请输入 1 至 200 字的记忆关键词')
            rows = self.memory({'action':'recall','query':query.strip(),'scene':'chat'}).get('items',[])
            return {'items':[{'source':r['source'],'text':str(r.get('excerpt',r.get('body','')))[:500]} for r in rows[:10]]}
        with self.lock:
            if op in ('login','complete'):
                if op == 'login':
                    status = self.run('auth','status')
                    if status.get('logged_in') and status.get('open_id') and not self.expired(status) and not status.get('reauthorization_required'):
                        return {'connected': True}
                    data = self.run('auth','login','--begin','--force')
                else:
                    data = self.run('auth','login','--complete')
                if data.get('status')=='pending' and data.get('qr_image_path'):
                    path=Path(data['qr_image_path']).resolve()
                    if path.parent!=Path(tempfile.gettempdir()).resolve() or not re.fullmatch(r'douyin-login-[\w-]+\.png',path.name) or path.stat().st_size>500000:
                        raise PondError(502,'无法读取本次登录二维码')
                    return {'qr':'data:image/png;base64,'+base64.b64encode(path.read_bytes()).decode(),'expiresAt':data.get('expires_at'),'connected':False}
                return {'connected':bool(self.account())}
            scope={'works':'user.video.list.info','favorites':'user.video.engagement.records','text':'user.video.engagement.records'}.get(op)
            account=self.account(scope,before_read=True)
            if op=='status':
                return {'connected':bool(account)}
            if not account:
                raise PondError(409,'请先扫码完成抖音账号授权')
            if op in ('works','favorites'):
                args=('video','list') if op=='works' else ('user','favorites')
                raw=object_rows(self.run(*args,'--count','10'),op=='favorites')
                items=[projection(row) for row in raw]
                if any(x is None for x in items):
                    raise PondError(502,'有作品缺少可验证的编号，本次没有写入记忆')
                if self.account(scope)!=account:
                    raise PondError(409,'抖音授权或账号已变化，请核对后重新读取')
                for row in items:
                    event={'channel':'douyin','account':account,'kind':op,**row}
                    signature=hashlib.sha256(json.dumps(event,ensure_ascii=False,sort_keys=True).encode()).hexdigest()
                    self.memory({'action':'observe','event':{'id':'douyin:'+signature,'kind':'channel-observation',
                        'source':row['url'],'coverage':'partial','body':event}})
                return {'items':items}
            if op=='text':
                key=body.get('id','')
                if not valid_id(key):
                    raise PondError(400,'作品编号无效')
                data=self.run('video','text','--video-id',key)
                while isinstance(data,dict) and 'high_quality_text' not in data and isinstance(data.get('data'),dict):
                    data=data['data']
                value=data.get('high_quality_text') if isinstance(data,dict) else None
                if not isinstance(value,str) or not value.strip():
                    raise PondError(502,'此作品没有可读取的文本')
                if self.account(scope)!=account:
                    raise PondError(409,'抖音授权或账号已变化，请核对后重新读取')
                return {'text':value[:24000]}
            raise PondError(400,'未知渠道操作')
