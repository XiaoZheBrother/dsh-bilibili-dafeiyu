"""Use a local page with delayed and stale canvases. Never open an account or submit."""
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

try:
    from PIL import Image
    from playwright.sync_api import sync_playwright, TimeoutError as BrowserTimeout
except ImportError:
    sync_playwright = None

import creator_desk as desk


@unittest.skipUnless(sync_playwright, "needs the optional creator dependencies")
class CoverPreviewTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        pw=sync_playwright().start()
        cls.addClassCleanup(pw.stop)
        try:
            cls.browser=pw.chromium.launch(channel="msedge",headless=True)
        except Exception as exc:
            if "not found" in str(exc) or "doesn't exist" in str(exc):
                raise unittest.SkipTest("Edge is not installed")
            raise
        cls.addClassCleanup(cls.browser.close)

    def setUp(self):
        self.page=self.browser.new_page()
        self.addCleanup(self.page.close)
        tmp=tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.cover=Path(tmp.name)/"chosen.png"
        Image.new("RGB",(400,300),"red").save(self.cover)
        self.page.set_content("""<div role="dialog">
        <div class="semi-upload"><span class="semi-upload-drag-area-main-text"></span><input type="file"></div>
        <button disabled>完成</button>
        <canvas width="90" height="68" class="lower-canvas"></canvas>
        <script>
        const canvas=document.querySelector("canvas"), ctx=canvas.getContext("2d")
        function paint(color){ctx.fillStyle=color;ctx.fillRect(0,0,90,68)}
        paint('blue')
        let loads=0
        document.querySelector("input").onchange=()=>{
           loads++
           if(document.querySelector('button').disabled) return
           setTimeout(()=>paint('red'),140)
        }
        setTimeout(()=>document.querySelector("button").disabled=false,300)
        </script></div>""")
        self.dialog=self.page.get_by_role("dialog")

    def test_initial_default_is_not_confirmed(self):
        desk.upload_cover(self.dialog,self.cover)
        self.assertEqual(self.page.evaluate("loads"),1)

    def test_loading_timeout_then_stale_image_then_real_preview(self):
        from playwright.sync_api import Locator
        screenshot=Locator.screenshot
        tries=[]
        def loading(locator,**kwargs):
            tries.append(1)
            if len(tries)==1:
                raise BrowserTimeout("not ready")
            if len(tries)==3:
                self.page.evaluate("paint('red')")
            return screenshot(locator,**kwargs)
        with patch.object(Locator,'screenshot',loading):
            desk.wait_cover_preview(self.dialog,self.cover)
        self.assertGreaterEqual(len(tries),4)

    def test_wrong_picture_does_not_confirm(self):
        self.page.evaluate("""() => {
            document.querySelector('.semi-upload').insertAdjacentHTML('beforeend','<img width="90" height="68">')
            document.querySelector('img').style.background='red'
        }""")
        with self.assertRaisesRegex(RuntimeError,"封面"):
            desk.wait_cover_preview(self.dialog,self.cover,timeout=0.55)

    def test_cropped_preview_can_differ_from_wide_canvas(self):
        self.page.evaluate("""() => {
           canvas.width=596; canvas.height=341
           canvas.insertAdjacentHTML('afterend','<canvas width="90" height="68"></canvas>')
           const c=canvas.nextElementSibling.getContext("2d")
           c.fillStyle="red"; c.fillRect(0,0,90,68)
        }""")
        desk.wait_cover_preview(self.dialog,self.cover,timeout=3)

    def test_gallery_and_other_orientation_are_never_proof(self):
        self.page.evaluate("""() => {
           canvas.width=596; canvas.height=341
           canvas.insertAdjacentHTML('afterend',
             '<div><canvas id="wrong" width="90" height="68"></canvas></div>'+
             '<div><canvas id="out" width="90" height="68"></canvas><div>横封面预览 (4:3)</div></div>')
           for (const [id,color] of [['wrong','red'],['out','blue']]){
              const c=document.getElementById(id).getContext("2d")
              c.fillStyle=color;c.fillRect(0,0,90,68)
           }
        }""")
        label=self.dialog.get_by_text('横封面预览')
        for scope in (None,label):
            with self.assertRaises(desk.CoverNotReady):
                desk.wait_cover_preview(self.dialog,self.cover,timeout=.65,preview=scope)
        self.page.evaluate("""() => {
            const c=document.getElementById('out').getContext("2d")
            c.fillStyle="red";c.fillRect(0,0,90,68)
        }""")
        desk.wait_cover_preview(self.dialog,self.cover,timeout=3,preview=label)

    def test_missing_preview_cannot_match_an_unrelated_thumbnail(self):
        self.page.set_content("""<div role="dialog"><div class="content">
            <section><span>横封面预览</span></section>
            <section><canvas width="596" height="341"></canvas>
              <canvas id="stray" width="90" height="68"></canvas></section>
            </div></div>""")
        self.page.evaluate("""() => {
            const c=document.getElementById("stray").getContext("2d")
            c.fillStyle="red"; c.fillRect(0,0,90,68)
        }""")
        with self.assertRaises(desk.CoverNotReady):
            desk.wait_cover_preview(self.dialog,self.cover,timeout=.8,
                                    preview=self.dialog.get_by_text("横封面预览"))

    def test_resets_during_load_require_a_second_upload(self):
        self.page.evaluate("""() => {
            document.querySelector('input').onchange = () => {
                if (++loads > 1) paint('red')
            }
        }""")
        with patch.object(desk,'wait_cover_preview',side_effect=[desk.CoverNotReady('封面未就绪'),None]):
            desk.upload_cover(self.dialog,self.cover)
        self.assertEqual(self.page.evaluate("loads"),2)
