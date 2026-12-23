import concurrent.futures
import json
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).parent / "lib"))
import media_actions as m


class MediaTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.home = Path(self.temp.name)
        (self.home/"bili-duty").mkdir()
        (self.home/"feiyu-runtime").mkdir()
        (self.home/"bili-duty/feiyu-policy.json").write_text('{"accountUid":"123","enabled":true}')

    def send(self, number):
        return m.danmaku(self.home, f"BV{number:010d}", 1, 3.5, "鱼")

    def test_parallel_caps_and_replay(self):
        with patch.object(m,"cli",return_value={"dmid":"789"}) as cli:
            with self.assertRaises(m.MediaError):
                self.send(1)
            m.configure(self.home, {"enabled":True,"cap":3})
            with concurrent.futures.ThreadPoolExecutor(8) as pool:
                calls=[pool.submit(self.send,n) for n in [1,1,1,2,2,3,4,5]]
            self.assertEqual(sum(f.exception() is None for f in calls),3)
            self.assertEqual(cli.call_count,3)
            with m.transaction(self.home) as db:
                key=db.execute("SELECT target FROM sends LIMIT 1").fetchone()[0]
                db.execute("UPDATE sends SET day='yesterday'")
            with self.assertRaises(m.MediaError):
                self.send(int(key[2:]))

    def test_uncertain_is_not_replayed(self):
        m.configure(self.home,{"enabled":True,"cap":1})
        with patch.object(m,"cli",side_effect=TimeoutError):
            with self.assertRaises(TimeoutError): self.send(1)
        with self.assertRaises(m.MediaError): self.send(2)

    def test_preview_binds_media_and_zone(self):
        folder=Path(m.dashboard(self.home)["inbox"])
        (folder/"v.mp4").write_bytes(b"video")
        (folder/"c.png").write_bytes(b"cover")
        body=dict(video="v.mp4",cover="c.png",title="title",description="desc",tags=["tag"])
        zone={"tid":17,"zone":12}
        def fake(home,args,uid):
            if args[0]=="--dry-run": return {"params":{"zone":zone}}
            self.assertNotEqual(Path(args[2]),folder/"v.mp4")
            self.assertEqual(Path(args[2]).read_bytes(),b"video")
            return {"bvid":"BV1234567890"}
        with patch.object(m,"cli",side_effect=fake):
            body.update(m.submission(self.home,body))
            with self.assertRaises(m.MediaError):m.submission(self.home,dict(body,zone={"tid":1,"zone":2}),True)
            (folder/"c.png").write_bytes(b"changed")
            with self.assertRaises(m.MediaError):m.submission(self.home,body,True)
            body.update(m.submission(self.home,body))
            self.assertEqual(m.submission(self.home,body,True)["bvid"],"BV1234567890")
            with self.assertRaises(m.MediaError):m.submission(self.home,body,True)

    def test_schedule_is_bound_to_preview_and_saved_once(self):
        folder = Path(m.dashboard(self.home)["inbox"])
        (folder/"s.mp4").write_bytes(b"sample")
        (folder/"c.png").write_bytes(b"cover")
        base = m.datetime.now(m.BEIJING) + m.timedelta(days=1)
        when = base.isoformat(timespec="minutes")[:16]
        body = dict(video="s.mp4", cover="c.png", title="test", description="", tags=["test"],
                    publishMode="scheduled", scheduledAt=when)
        zone = {"tid":17, "zone":12}
        def fake(home, args, uid):
            self.assertEqual(args[args.index("--schedule")+1], when+"+08:00")
            if "--dry-run" in args:
                return {"params":{"zone":zone}, "meta":{"dtime":int(m.publication_time(body).timestamp())}}
            return {"bvid":"BV1234567890"}
        with patch.object(m,"cli",side_effect=fake) as cli:
            body.update(m.submission(self.home,body))
            for edit in (dict(scheduledAt=(base+m.timedelta(hours=1)).strftime("%Y-%m-%dT%H:%M")),
                         dict(publishMode="now",scheduledAt=None), dict(scheduledAt="2001-01-01T00:00")):
                with self.assertRaises(m.MediaError): m.submission(self.home,body|edit,True)
            self.assertEqual(cli.call_count,1)
            receipt = m.submission(self.home,body,True)
            self.assertEqual(receipt["scheduledAt"],when)
            self.assertEqual(m.dashboard(self.home)["history"][0]["receipt"],receipt)
            with self.assertRaises(m.MediaError): m.submission(self.home,body,True)
            self.assertEqual(cli.call_count,2)
        with patch.object(m,"cli",return_value={"params":{"zone":zone}}):
            with self.assertRaises(m.MediaError): m.submission(self.home,body)

    def test_game_override_is_checked_and_signed(self):
        folder = Path(m.dashboard(self.home)["inbox"])
        (folder/"v.mp4").write_bytes(b"video")
        (folder/"c.png").write_bytes(b"cover")
        base = dict(video="v.mp4", cover="c.png", title="巴黎历险记", description="游戏", tags=["单机游戏"])
        def dry(home,args,uid):
            self.assertEqual(args[0], "--dry-run")
            def get(key, default):
                return int(args[args.index(key)+1]) if key in args else default
            return {"params":{"zone":{"tid":get("--tid",47),"zone":get("--zone",1029)}}}
        with patch.object(m, "cli", side_effect=dry), patch.object(m,"deliver") as deliver:
            check = m.submission(self.home,base)
            self.assertEqual(check["zone"],{"zone":1008,"tid":17})
            for change in (dict(zoneChoice="platform"),dict(zone={"zone":1029,"tid":47}),dict(zoneChoice="1003")):
                with self.assertRaises(m.MediaError):
                    m.submission(self.home,base|check|change,True)
            deliver.assert_not_called()
            m.submission(self.home,base|check,True)
            args = deliver.call_args.args[4]
            self.assertEqual(args.count("--zone"),1)
            self.assertEqual(args[args.index("--zone")+1],"1008")
            self.assertEqual(args[args.index("--tid")+1],"17")
            self.assertEqual(m.submission(self.home,base|dict(zoneChoice="platform"))["zone"]["zone"],1029)
            self.assertEqual(m.submission(self.home,base|dict(zoneChoice="1003"))["zone"]["zone"],1003)
            self.assertEqual(m.submission(self.home,base|dict(tags=["游戏音乐"]))["zone"]["zone"],1029)
            for invalid in ("--private",{},0,"-2","0",True):
                with self.assertRaises(m.MediaError):
                    m.submission(self.home,base|dict(zoneChoice=invalid))
        with patch.object(m,"cli",return_value={"params":{"zone":{"tid":47,"zone":1029}}}):
            with self.assertRaises(m.MediaError):
                m.submission(self.home,base)

    def test_zone_list_and_dry_run_mismatch(self):
        with patch.object(m,"cli",return_value={"zones":[{"id":1008,"name":"游戏","other":1},{"id":True,"name":"x"}]}) as cli:
            self.assertEqual(m.zones(self.home),{"zones":[{"id":1008,"name":"游戏"}]})
            cli.assert_called_once_with(self.home,["upload","zones"])
        folder = Path(m.dashboard(self.home)["inbox"])
        (folder/"v.mp4").write_bytes(b"video")
        (folder/"c.png").write_bytes(b"cover")
        base = dict(video="v.mp4",cover="c.png",title="试玩",description="",tags=["视频"],zoneChoice="single-player")
        zone={"zone":1008,"tid":17}
        with patch.object(m,"cli",return_value={"params":{"zone":zone},"meta":{"human_type2":1029}}):
            with self.assertRaises(m.MediaError):
                m.submission(self.home,base)
        with patch.object(m,"cli",return_value={"params":{"zone":zone}}):
            first=m.submission(self.home,base)
            with self.assertRaises(m.MediaError):
                m.submission(self.home,base|first|{"zoneChoice":"1008"},True)

    def test_invalid_schedule(self):
        for value in (None, "", "2026-02-30T12:00", "tomorrow", 1,
                      (m.datetime.now(m.BEIJING)+m.timedelta(days=16)).strftime("%Y-%m-%dT%H:%M")):
            with self.subTest(value=value), self.assertRaises(m.MediaError):
                m.publication_time({"publishMode":"scheduled","scheduledAt":value})
