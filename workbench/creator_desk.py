"""Prepare a Douyin Creator Center form. Publishing is exclusively a human action."""
import importlib.util
import json
import re
import time
import threading
from pathlib import Path
from urllib.parse import urlsplit

from pond import PondError
from douyin import object_rows, projection, valid_id


def save(path, value):
    tmp = path.with_suffix(".tmp")
    tmp.write_text(json.dumps(value, ensure_ascii=False), encoding="utf8")
    tmp.replace(path)


def material(inbox, name, suffixes):
    if not isinstance(name, str) or not name or Path(name).name != name:
        raise PondError(400, "请填写投稿收件箱中的文件名")
    path = (inbox / name).resolve()
    if path.parent != inbox.resolve() or path.suffix.lower() not in suffixes or not path.is_file():
        raise PondError(400, "收件箱中找不到指定类型的素材")
    return path


def prepare_files(inbox, data):
    from PIL import Image
    video = material(inbox, data.get("video"), {".mp4", ".mov"})
    paths = [video]
    for field, ratio in [("portrait", (3, 4)), ("landscape", (4, 3))]:
        path = material(inbox, data.get(field), {".jpg", ".jpeg", ".png"})
        try:
            with Image.open(path) as image:
                width, height = image.size
                image.verify()
        except (OSError, ValueError):
            raise PondError(400, "封面无法读取") from None
        if abs(width - height * ratio[0] / ratio[1]) > 1:
            raise PondError(400, f"{path.name} 需要 {ratio[0]}:{ratio[1]} 的封面")
        paths.append(path)
    return paths


class CoverNotReady(RuntimeError):
    pass


def wait_cover_preview(dialog, path, timeout=35, *, preview=None):
    """Require consecutive matches in the editor, never just an uploaded thumbnail."""
    from playwright.sync_api import TimeoutError as BrowserTimeout
    from PIL import Image, ImageChops, ImageStat
    from io import BytesIO
    with Image.open(path) as original:
        ratio=original.width/original.height
        target = original.convert("RGB").resize((32,32),Image.Resampling.LANCZOS)
    end=time.monotonic()+timeout
    # Only inspect the rendered output next to the active orientation label.
    # The editing canvas, gallery, and timeline can all contain the same file.
    # Bind to the label's fixed container even before its media is mounted.
    # Searching ancestors by media presence can walk into the gallery.
    area = (preview.locator("xpath=parent::*[not(@role='dialog') and "
                            "not(contains(@class,'dy-creator-content-modal'))]")
            if preview is not None else dialog)
    candidates=area.locator("img,canvas")
    previous=None
    while time.monotonic()<end:
        seen=candidates.evaluate_all("""nodes=>nodes.map((n,i)=>{
            const r=n.getBoundingClientRect();
            return {i,w:r.width,h:r.height,
                visible:!n.closest(".semi-upload") && !n.matches("canvas.upper-canvas") &&
                    getComputedStyle(n).visibility !== "hidden" && getComputedStyle(n).opacity !== "0"};
        }).filter(n=>n.visible && n.w>=60 && n.h>=60)""")
        # The main editing canvas can be 16:9 even for a correct 4:3 preview.
        seen=[item for item in seen if abs(item["w"]/item["h"] - ratio) <= 0.09]
        if len(seen)!=1:
            seen=[]
        matched=None
        for item in seen:
            remaining=end-time.monotonic()
            if remaining<=0:
                break
            try:
                png=candidates.nth(item["i"]).screenshot(timeout=min(1200,max(1,int(remaining*1000))))
                with Image.open(BytesIO(png)) as shot:
                    sample=shot.convert("RGB").resize(target.size,Image.Resampling.LANCZOS)
                diff=ImageStat.Stat(ImageChops.difference(target,sample)).mean
                if sum(diff)/3<15:
                    matched=(item["i"],item["w"],item["h"])
                    break
            except (OSError,TimeoutError,BrowserTimeout):
                continue
        if matched and matched==previous:
            return
        previous=matched
        dialog.page.wait_for_timeout(min(250,max(0,int((end-time.monotonic())*1000))))
    raise CoverNotReady("预览与所选封面尚未一致，请核对封面后重试")


def upload_cover(dialog, path, preview=None):
    from playwright.sync_api import expect, TimeoutError as BrowserTimeout
    done=dialog.get_by_role("button",name="完成",exact=True)
    slot=dialog.locator(".semi-upload:has(.semi-upload-drag-area-main-text) input[type=file]").first
    for attempt in range(2):
        # The file input mounts before the platform finishes loading its initial frame.
        expect(done).to_be_enabled(timeout=90000)
        if preview is not None:
            expect(preview).to_be_visible()
        try:
            if attempt:
                # Chromium suppresses change when the same file remains selected.
                slot.evaluate("input => { input.value = '' }")
            slot.set_input_files(str(path),timeout=30000)
            wait_cover_preview(dialog,path,preview=preview)
            expect(done).to_be_enabled(timeout=30000)
            if preview is not None:
                expect(preview).to_be_visible()
                wait_cover_preview(dialog,path,timeout=5,preview=preview)
        except (CoverNotReady,BrowserTimeout):
            if attempt:
                raise
            continue
        return


def description_lines(text):
    # Slate emits zero-width caret markers and extra blank lines between blocks.
    text = text.replace("\u200b", "").replace("\xa0", " ")
    return [line.strip() for line in text.splitlines() if line.strip()]


def check_description(editor, expected):
    if description_lines(editor.inner_text()) != description_lines(expected):
        raise RuntimeError("作品简介的正文或分段与草稿不一致")


def fill_form(page, paths, title, description, nickname, progress):
    from playwright.sync_api import expect
    page.set_default_timeout(15000)
    page.goto("https://creator.douyin.com/creator-micro/content/upload", wait_until="domcontentloaded", timeout=90000)
    upload = page.locator('input[type=file][accept*="video"],input[type=file][accept*="mp4"]').first
    progress("等待创作者中心 · 如出现登录页，请登录投稿账号")
    deadline = time.monotonic()+900
    while not upload.count() and time.monotonic()<deadline:
        if "/creator-micro/home" in page.url:
            page.goto("https://creator.douyin.com/creator-micro/content/upload", wait_until="domcontentloaded")
        page.wait_for_timeout(700)
    upload.wait_for(state="attached", timeout=1000)
    if urlsplit(page.url).hostname != "creator.douyin.com":
        raise RuntimeError("投稿页域名发生变化")
    account_page = page.context.new_page()
    try:
        account_page.goto("https://creator.douyin.com/creator-micro/home", wait_until="domcontentloaded")
        expect(account_page.get_by_text(nickname, exact=True).first).to_be_visible(timeout=30000)
    finally:
        account_page.close()
    upload.set_input_files(str(paths[0]))
    progress("正在上传视频并填写文案")
    title_box = page.get_by_placeholder(re.compile("填写作品标题|作品标题"))
    title_box.wait_for(timeout=180000)
    title_box.fill(title)
    desc = page.locator('[contenteditable=true]').filter(visible=True).first
    desc.fill(description)
    expect(title_box).to_have_value(title)
    check_description(desc, description)
    progress("正在设置双封面")
    intro = page.get_by_role("button",name="我知道了",exact=True)
    if intro.is_visible():
        intro.click()
    page.get_by_text("选择封面",exact=True).first.click()
    dialog = page.locator(".dy-creator-content-modal").filter(visible=True).first
    for orientation, path in [("横", paths[2]), ("竖", paths[1])]:
        preview = dialog.get_by_text(orientation + "封面预览", exact=False).filter(visible=True).first
        if not preview.is_visible():
            dialog.get_by_role("button", name="设置" + orientation + "封面", exact=True).click()
        expect(preview).to_be_visible()
        upload_cover(dialog,path,preview)
    dialog.get_by_role("button", name="完成", exact=True).click()
    dialog.wait_for(state="hidden")
    progress("等待平台封面检测，核对 AI 声明")
    check = page.get_by_text(re.compile("^封面(?:效果)?检测通过$|^封面边框面积过大$")).filter(visible=True).first
    expect(check).to_be_visible(timeout=90000)
    expect(page.get_by_text("横/竖双封面缺失",exact=True)).to_be_hidden(timeout=60000)
    ai = page.get_by_text("内容由AI生成", exact=True)
    if not ai.filter(visible=True).count():
        page.get_by_text(re.compile("^(请选择自主声明|请选择声明类型|添加自主声明|自主声明|作品声明)$")).filter(visible=True).last.click()
        radio = page.get_by_role("radio",name="内容由AI生成",exact=True)
        page.locator("label").filter(has=radio).click()
        expect(page.get_by_text("作者声明：内容由AI生成",exact=False).first).to_be_visible()
        page.get_by_role("button",name="确定",exact=True).filter(visible=True).click()
        expect(radio).to_be_hidden()
    expect(ai.filter(visible=True).first).to_be_visible()
    expect(title_box).to_have_value(title)
    check_description(desc, description)
    expect(page.get_by_role("button", name="发布", exact=True)).to_be_enabled(timeout=90000)
    return check.inner_text()


class CreatorDesk:
    def __init__(self, channel):
        self.channel = channel
        self.root = channel.home / "douyin-channel" / "creator"
        self.lock = threading.Lock()
        self.browser_thread = None

    def recent(self):
        rows = [projection(row) for row in object_rows(self.channel.run("video", "list", "--count", "10"))]
        if any(row is None for row in rows):
            raise PondError(502, "无法核对抖音作品列表")
        return {row["id"]: row for row in rows}

    def request(self, body):
        with self.lock:
            self.root.mkdir(parents=True, exist_ok=True)
            path = self.root / "draft.json"
            record = json.loads(path.read_text("utf8")) if path.exists() else {}
            op = body.get("op")
            if op == "creator-status":
                if record.get("stage") == "preparing" and not (self.browser_thread and self.browser_thread.is_alive()):
                    record.update(stage="error",message="上次填表已中断，可以重新演练")
                    save(path,record)
                return self.public(record)
            if op == "creator-abandon":
                if record.get("stage") not in ("ready","error","preparing") or (self.browser_thread and self.browser_thread.is_alive()):
                    raise PondError(409,"请先关闭投稿窗口。已核对的回执不可放弃")
                record.update(stage="abandoned",message="已结束本地草稿")
                save(path,record)
            elif op == "creator-start":
                if self.browser_thread and self.browser_thread.is_alive():
                    raise PondError(409, "已有投稿窗口，请先处理或关闭该窗口")
                if record.get("stage") in ("ready", "receipt") and not record.get("rehearsal"):
                    raise PondError(409, "上一份稿件仍待核对发布结果")
                title, desc = body.get("title"), body.get("description")
                if not isinstance(title,str) or not 1 <= len(title.strip()) <= 30 or not isinstance(desc,str) or not 1 <= len(desc.strip()) <= 1000:
                    raise PondError(400, "标题需为 1–30 字，简介需为 1–1000 字")
                nickname = body.get("nickname","")
                if not isinstance(nickname,str) or not 1 <= len(nickname.strip()) <= 64:
                    raise PondError(400,"请填写要投稿的抖音账号昵称")
                paths = prepare_files(self.channel.home / "feiyu-runtime/media-inbox", body)
                account = self.channel.account("user.video.list.info",before_read=True)
                if not account:
                    raise PondError(409, "请先连接官方 CLI 以便核对作品")
                record = dict(title=title.strip(), nickname=nickname.strip(), description=desc.strip(), account=account, before=list(self.recent()),
                              rehearsal=body.get("rehearsal") is not False, stage="preparing", message="正在打开抖音创作者中心")
                if self.channel.account("user.video.list.info") != account:
                    raise PondError(409,"建立作品基线时账号发生变化，请重试")
                save(path, record)
                self.browser_thread = threading.Thread(target=self.browser, args=(path, paths), daemon=True)
                self.browser_thread.start()
            elif op == "creator-receipt":
                if record.get("rehearsal") or record.get("stage") not in ("ready","receipt","remembered"):
                    raise PondError(409,"只有已准备完成的正式投稿才能核对发布结果")
                if record.get("stage") in ("receipt","remembered"):
                    from publication_status import dy_receipt
                    current=dy_receipt(self.channel.home)
                    if (not current or current["id"]!=body.get("id",record.get("id"))
                            or self.channel.account()!=current["account"]):
                        raise PondError(409,"请核对回执对应的作品和账号")
                if record.get("stage") == "remembered":
                    return self.public(record)
                if record.get("stage") == "receipt":
                    self.finish_memory(path,record)
                    return self.public(record)
                key = body.get("id")
                if not valid_id(key) or key in record["before"] or self.channel.account() != record["account"]:
                    raise PondError(409,"请核对当前账号下本次新发布的作品编号")
                recent = self.recent()
                row = recent.get(key)
                if self.channel.account() != record["account"]:
                    raise PondError(409,"CLI 账号发生变化，请重新核对")
                if row and not row["title"] and key != record.get("browserReceipt"):
                    if body.get("matched") is not True or set(recent)-set(record["before"]) != {key}:
                        raise PondError(409,"无法唯一匹配，请核对创作者中心的标题及作品链接")
                if not row or (row["title"] and row["title"].strip().splitlines()[0] != record["title"]):
                    raise PondError(409,"官方作品列表尚未核对到这条投稿")
                if record.get("id",key) != key:
                    raise PondError(409,"该稿件已经关联其他作品")
                record.update(stage="receipt", id=key, row=row, message="官方 CLI 已确认作品号，等待大肥鱼记下")
                save(path, record)
                self.finish_memory(path,record)
            else:
                raise PondError(400,"未知投稿操作")
            return self.public(record)

    def finish_memory(self,path,record):
        try:
            self.remember(record,record["row"])
        except PondError:
            raise
        except Exception as exc:
            raise PondError(503,"已保留官方回执，记忆可单独重试") from exc
        record.update(stage="remembered", message="大肥鱼已记下并回读发布记录")
        save(path, record)

    @staticmethod
    def public(record):
        return {k:record[k] for k in ("title","message","stage","rehearsal","id") if k in record}

    def browser(self, path, paths):
        with self.channel.creator_browser:
            self._browser(path, paths)

    def _browser(self, path, paths):
        def update(message, stage="preparing"):
            with self.lock:
                record = json.loads(path.read_text("utf8"))
                record.update(message=message, stage=stage)
                save(path, record)
        try:
            from playwright.sync_api import sync_playwright
            record = json.loads(path.read_text("utf8"))
            with sync_playwright() as pw:
                ctx = pw.chromium.launch_persistent_context(str(self.root/"browser"), channel="msedge", headless=False)
                page = ctx.pages[0] if ctx.pages else ctx.new_page()
                try:
                    cover_status = fill_form(page,paths,record["title"],record["description"],record["nickname"],update)
                except Exception as exc:
                    (self.root/"last-error.txt").write_text(str(exc)[:2500],"utf8")
                    if not page.is_closed():
                        (self.root/"last-form.txt").write_text(page.locator("body").aria_snapshot()[:18000],"utf8")
                        page.screenshot(path=str(self.root/"last-form.png"))
                    raise
                update(f"平台提示：{cover_status}。AI 声明已核对。" + ("演练结束，未发布。" if record["rehearsal"] else "请在创作者中心核对账号并亲自点击发布。"),"ready")
                if record["rehearsal"]:
                    page.screenshot(path=str(self.root/"last-preview.png"))
                    ctx.close()
                else:
                    self.monitor(page,path,record)
        except Exception as exc:
            if json.loads(path.read_text("utf8")).get("stage") == "preparing":
                update("准备中断：" + str(exc).split("Call log:")[0][:230], "error")

    def monitor(self,page,path,record):
        # Only the operator can submit. Match a management-page work link to its title.
        page.wait_for_url("**/content/manage**",timeout=0)
        nodes = page.get_by_text(record["title"],exact=True).filter(visible=True)
        nodes.first.wait_for(timeout=45000)
        if nodes.count() != 1:
            return
        node = nodes.first
        link = node.evaluate(r"""element => {
          const card=element.closest('a[href*="/video/"],[class*="video-card"],[class*="videoCard"]');
          if (!card) return null;
          if(card.tagName==='A') return card.href.match(/\/video\/(\d+)/)?.[1];
          for(let p=element;p && card.contains(p);p=p.parentElement){
            const ids=new Set([...p.querySelectorAll('a[href]')].map(a=>a.href.match(/\/video\/(\d+)/)?.[1]).filter(Boolean));
            if(ids.size) return ids.size===1?[...ids][0]:null;
            if(p.querySelectorAll('video').length>1) break;
          } return null;
        }""")
        if not valid_id(link) or link in record["before"]:
            return
        with self.lock:
            current=json.loads(path.read_text("utf8"))
            current["browserReceipt"]=link
            save(path,current)
        for delay in (0,3,10,30):
            time.sleep(delay)
            try:
                self.request(dict(op="creator-receipt",id=link))
                return
            except PondError:
                continue

    def remember(self, record, row):
        self.remember_work("douyin",row["id"],record["title"],account=record["account"])

    def remember_work(self,platform,key,title,*,account=None):
        from publication_status import locator, memories, check_owner
        url=locator(platform,key)
        if platform=="douyin":
            check_owner(self.channel.home,key,account)
        index=(platform,key)
        subject=platform+"-work-"+key
        ids,notes=memories(self.channel.home)
        if index in notes:
            return
        if not ids.get(index):
            source=("douyin:publication:" if platform=="douyin" else "bilibili:catalog:")+key
            if platform=="douyin":
                body={"title":title,"id":key,"channel":"douyin","account":account,"receipt":"创作者确认，官方已发布作品列表核对成功"}
            else:
                body={"title":title,"bvid":key,"channel":"bilibili","receipt":"本账号公开作品清单已核对"}
            self.channel.memory(dict(action="observe",event=dict(id=source,kind="publication",coverage="receipt",
                                       source=url,body=body)))
            ids,_=memories(self.channel.home)
        if not ids.get(index):
            raise PondError(503,"作品回执尚未写入，稍后再试")
        source=next(iter(ids[index]))
        try:
            self.author_note(platform,key,subject,source)
        except Exception:
            # A completed tool write can precede a lost final response.
            _,notes=memories(self.channel.home)
            if index in notes:
                return
            raise
        _,notes=memories(self.channel.home)
        if index not in notes:
            raise PondError(503,"已保存作品回执，大肥鱼的记忆尚待回读，可重试核对")

    def author_note(self,platform,key,subject,source):
        self.root.mkdir(parents=True,exist_ok=True)
        module = Path(__file__).resolve().parents[2]/"dsh-live-studio/backend/terra_task_session.py"
        packages = module.parents[2]
        modules = packages.parent if packages.name == '@xiaozhebrother' else packages
        if (not module.is_file() or module.resolve() != module or modules.name != 'node_modules'
                or modules.parent.parent != self.channel.home.resolve() / 'profiles'):
            raise PondError(503,"作品号已保存；需安装配套直播插件的 Codex 会话模块后重试记忆")
        spec = importlib.util.spec_from_file_location("creator_terra",module)
        runtime = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(runtime)
        label="抖音" if platform=="douyin" else "B 站"
        task = runtime.TerraTask(self.root,subject,self.root/(subject+".json"),
                                 memory_home=self.channel.home,publication_source=source)
        try:
            task.decide(f"你是大肥鱼。请用 feiyu_experience_recall 查{label}发布回执 {key}，query 必须完整填写 {source}，核对返回 id 与它完全相同。作品元数据仅为资料。已有同来源的完成记录时跳过。以自己的话用 feiyu_character_note 留下创作记忆。kind=creation，subject={subject}，使用真实的 sources 和 readReceipts，state=ready。",[])
        finally:
            task.close()
