"""Offline Edge smoke test. Run with Playwright and Pillow; no accounts or upload routes."""
from pathlib import Path
import sys
from tempfile import TemporaryDirectory
from unittest import TestCase, main

from PIL import Image
from playwright.sync_api import sync_playwright

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "workbench"))
from creator_desk import fill_form


FORM = """<!doctype html><meta charset="utf-8">
<input type=file accept="video/mp4">
<input placeholder="作品标题">
<div contenteditable=true></div>
<button onclick="document.querySelector('section').hidden=false">选择封面</button>
<section class="dy-creator-content-modal" hidden>
  <button onclick="selectCover('横')">设置横封面</button>
  <button onclick="selectCover('竖')">设置竖封面</button>
  <div id="mode">INITIAL封面预览</div>
  <div class="semi-upload">
    <div class="semi-upload-drag-area-main-text">上传</div>
    <input type=file onchange="loadCover(this.files[0])">
  </div>
  <img alt="预览">
  <button onclick="this.parentNode.hidden=true">完成</button>
</section>
<span>CHECK</span><span>内容由AI生成</span>
<button onclick="window.published=true">发布</button>
<script>
window.published=false; window.uploads=[];
const mode=document.getElementById('mode');
function selectCover(o){mode.innerText=o+'封面预览'}
function loadCover(f){
  window.uploads.push([mode.innerText[0],f.name]);
  document.querySelector('img').src=URL.createObjectURL(f);
}
</script>"""


class CreatorFormTest(TestCase):
    def test_both_initial_tabs_and_platform_warning(self):
        with TemporaryDirectory() as tmp, sync_playwright() as pw:
            video, portrait, landscape = [Path(tmp) / name for name in ("test.mp4", "p.png", "l.png")]
            video.touch()
            Image.new("RGB", (90, 120), "red").save(portrait)
            Image.new("RGB", (120, 90), "blue").save(landscape)
            browser = pw.chromium.launch(channel="msedge", headless=True)
            try:
                for tab, check in [("横", "封面检测通过"), ("竖", "封面边框面积过大")]:
                    with self.subTest(tab=tab):
                        form = FORM.replace("INITIAL", tab).replace("CHECK", check)
                        context = browser.new_context(service_workers="block", offline=True)
                        try:
                            def respond(route):
                                home = route.request.url.endswith("/home")
                                body = '<meta charset="utf-8"><p>示例账号</p>' if home else form
                                route.fulfill(status=200, content_type="text/html", body=body)
                            context.route("**/*", respond)
                            page = context.new_page()
                            observed = fill_form(page, [video, portrait, landscape], "示例作品",
                                                 "第一行\n\n第二行", "示例账号", lambda _: None)
                            self.assertEqual(observed, check)
                            self.assertEqual(page.evaluate("window.uploads"), [["横", "l.png"], ["竖", "p.png"]])
                            self.assertFalse(page.evaluate("window.published"))
                        finally:
                            context.close()
            finally:
                browser.close()


if __name__ == "__main__":
    main()
