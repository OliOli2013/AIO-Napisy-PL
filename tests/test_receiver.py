import json
import queue
import tempfile
import time
import unittest
from pathlib import Path
from unittest.mock import Mock, patch

import receiver as e2
from AIONapisyPL import channel, configuration, layout, overlay, plugin
from AIONapisyPL.configuration import DEFAULTS, Problem, Settings


class SettingsChecks(unittest.TestCase):
    def test_validate(self):
        for addr in ["localhost", "http://192.168.0.2", "8.8.8.8", "192.168.0.500", "172.32.0.0"]:
            self.assertFalse(configuration.home_address(addr))
        for addr in ["192.168.1.5", "10.1.1.1", "172.31.0.1", "127.0.0.1"]:
            self.assertEqual(configuration.home_address(addr), addr)
        self.assertEqual(configuration.validate(dict(language="unknown", track=False, port=-1, size=1)), DEFAULTS)
        self.assertEqual(configuration.language_code("ger/eng"), "de")

    def test_save_and_clear(self):
        with tempfile.TemporaryDirectory() as root:
            settings = Settings(root)
            url = "https://example.invalid/access?token=something"
            key = "gsk_"+"m"*42
            with self.assertRaises(Problem):
                settings.set_key("invalid")
            settings.set_key(key)
            settings.save(dict(DEFAULTS, language="de", size=50, page=888), url, True)
            self.assertEqual(Settings(root).channel(url)["language"], "de")
            self.assertEqual(settings.channel("B")["language"], "auto")
            self.assertEqual(settings.channel("B")["size"], 50)
            self.assertEqual(Settings(root).key(), key)
            for path in [settings.path, settings.secret]:
                self.assertEqual(Path(path).stat().st_mode & 0o777, 0o600)
            self.assertNotIn(url, Path(settings.path).read_text())
            self.assertNotIn(key, Path(settings.path).read_text())
            settings.save(DEFAULTS, url)
            self.assertFalse(Settings(root).profiles)
            settings.forget_key()
            self.assertFalse(Settings(root).key())

    def test_invalid_settings(self):
        with tempfile.TemporaryDirectory() as root:
            settings = Settings(root)
            for contents in ("", "(", json.dumps({"base": [1], "channels": {"bad": "value"}})):
                Path(settings.path).write_text(contents)
                self.assertEqual(Settings(root).base, DEFAULTS)


class Choices(unittest.TestCase):
    def setUp(self):
        self.session = e2.Session()
        self.nav = self.session.nav

    def plan(self, key="", **changes):
        snapshot = channel.snapshot(self.session)
        snapshot["ffmpeg"] = "/usr/bin/ffmpeg"
        return channel.make_plan(snapshot, dict(dict(DEFAULTS, host="192.168.1.2"), **changes), key)

    def test_automatic(self):
        p = self.plan()
        self.assertEqual((p["source"], p["page"], p["language"], p["provider"]), ("ttx", 888, "de", "local"))
        self.assertEqual(p["input"], "http://127.0.0.1:8001/"+e2.DVB)
        self.nav.subs = [(1, 103, 0x88, 0, "und")]
        self.assertEqual(self.plan(language="fr")["source"], "ttx")
        self.assertEqual(self.plan()["language"], "auto")

    def test_bitmap_needs_audio(self):
        self.nav.subs = [(0, 100, 256, 1, "eng")]
        with self.assertRaisesRegex(Problem, "adres IP"):
            self.plan(host="")
        with self.assertRaisesRegex(Problem, "obrazkowe"):
            self.plan(source="text")
        self.assertEqual(self.plan(key="key")["map"], "0:i:256")
        alt = self.plan(host="192.168.1.2", track=1)
        self.assertEqual((alt["map"], alt["provider"], alt["language"]), ("0:a:1", "local", "en"))
        with self.assertRaisesRegex(Problem, "ścieżki audio"):
            self.plan(track=3)

    def test_no_service_and_local_recording(self):
        self.nav.ref = ""
        with self.assertRaises(Problem):
            self.plan()
        self.nav.ref = e2.DVB
        self.nav.path = "/media/hdd/movie.ts"
        with self.assertRaises(Problem):
            self.plan()

    def test_manual_page(self):
        self.nav.subs = []
        self.assertEqual(self.plan(page=777, language="en")["page"], 777)
        with self.assertRaisesRegex(Problem, "alfabet"):
            self.plan(source="ttx", page=777, language="ar")

    def test_direct_stream(self):
        self.nav.subs = [(2, 0, 1, 0, "eng")]
        self.nav.name = self.nav.path = "https://example.invalid/stream/secret"
        p = self.plan()
        self.assertTrue(p["direct"])
        self.assertEqual(p["map"], "0:s:0")
        self.assertIn("drugie połączenie", channel.disclosure(p))
        self.assertNotIn("secret", channel.disclosure(p))
        self.assertNotIn("secret", channel.snapshot(self.session)["name"])
        with self.assertRaisesRegex(Problem, "teletekstu"):
            self.plan(source="ttx")

    def test_no_ffmpeg_ttx_still_works(self):
        with patch.object(channel, "ffmpeg_path", return_value=""):
            c = channel.snapshot(self.session)
            self.assertEqual(channel.make_plan(c, dict(DEFAULTS, host="192.168.1.2"), "")["source"], "ttx")
            with self.assertRaisesRegex(Problem, "FFmpeg"):
                channel.make_plan(c, dict(DEFAULTS, source="audio", host="192.168.1.2"), "yes")


class Interface(unittest.TestCase):
    def setUp(self):
        root = tempfile.TemporaryDirectory()
        self.addCleanup(root.cleanup)
        self.settings = Settings(root.name)
        cfg = patch.object(plugin, "Settings", return_value=self.settings)
        cfg.start()
        self.addCleanup(cfg.stop)
        self.session = e2.Session()
        self.addCleanup(plugin.cleanup, 1)
        self.addCleanup(setattr, e2, "RESOLUTION", e2.RESOLUTION)

    def menu(self):
        menu = self.session.instantiateDialog(plugin.Main)
        menu.show()
        return menu

    def bounds(self, dialog):
        w, h = e2.pair(dialog.xml.get("size"))
        dw, dh = e2.RESOLUTION
        self.assertLessEqual(w, dw)
        self.assertLessEqual(h, dh)
        if "center" not in dialog.xml.get("position"):
            x, y = e2.pair(dialog.xml.get("position"))
            self.assertGreaterEqual(min(x, y), 0)
            self.assertTrue(x+w <= dw and y+h <= dh)
        for node in dialog.xml:
            x, y = e2.pair(node.get("position"))
            a, b = e2.pair(node.get("size"))
            self.assertTrue(a > 0 and b > 0 and x >= 0 and y >= 0 and x+a <= w+1 and y+b <= h+1, node.attrib)

    def test_skin_and_keys(self):
        self.assertEqual(len(plugin.Plugins()), 3)
        for size in [(720, 576), (1280, 720), (1920, 1080), (3840, 2160)]:
            e2.RESOLUTION = size
            menu = self.menu()
            self.bounds(menu)
            self.assertTrue(menu.poll.active)
            self.assertEqual(menu["channel"].text, "Europa TV")
            for page in range(3):
                self.assertEqual(menu.page, page)
                for row in range(7):
                    self.assertEqual(menu["stripe"].instance.pos.y(), round(layout.row_y(row)*menu.ui_scale))
                    self.assertTrue(menu["hint"].text)
                    menu["actions"]["down"]()
                menu["actions"]["blue"]()
            menu["actions"]["right"]()
            self.assertEqual(menu.plugin_values["source"], "audio")
            menu["actions"]["menu"]()
            self.assertEqual(menu.field(), "setup")
            menu["actions"]["cancel"]()
            self.assertFalse(menu.poll.active)
            self.settings.save(DEFAULTS)

    def test_preview_offline(self):
        for size in [(720, 576), (1280, 720), (1920, 1080), (3840, 2160)]:
            e2.RESOLUTION = size
            for original in (True, False):
                cfg = dict(DEFAULTS, size=50, original=original, height=17)
                d = self.session.instantiateDialog(overlay.Caption, cfg, True)
                d.show()
                self.bounds(d)
                self.assertEqual(d["second"].text, layout.SAMPLE)
                self.assertEqual("source" in d, original)
                self.assertTrue(d.expiry.active)
                self.assertTrue(d.put("EN", "Bardzo długa kwestia z polskimi znakami. "*9))
                d["actions"]["ok"]()
                self.assertFalse(d.expiry.active)

    def test_switching_channel_during_consent(self):
        m = self.menu()
        m.plugin_values["host"] = "192.168.1.2"
        m.start()
        callback = self.session.openWithCallback.call_args[0][0]
        self.assertFalse(m.ctrl.pipeline)
        callback(False)
        self.assertFalse(m.ctrl.pipeline)
        self.session.nav.ref = e2.DVB.replace("2B66", "2B67")
        callback(True)
        self.assertFalse(m.ctrl.pipeline)
        self.assertIn("Zmieniono kanał", self.session.open.call_args[0][1])

    @patch.object(overlay, "Pipeline")
    def test_consent_live_delay_zap(self, cls):
        flow = cls.return_value
        flow.events = queue.Queue()
        flow.started = time.monotonic()
        flow.reason = ""
        flow.stats = dict(translated=1, captured=1, latency=91)
        m = self.menu()
        m.plugin_values.update(delay=1000, original=True, host="192.168.1.2")
        m.start()
        self.assertFalse(cls.called)
        self.session.openWithCallback.call_args[0][0](True)
        ctrl = m.ctrl
        self.assertFalse(m.shown)
        self.assertFalse(ctrl.menu)
        now = time.monotonic()
        flow.events.put(("caption", now, "Hello", "Cześć"))
        ctrl._tick(now+.3)
        self.assertNotEqual(ctrl.caption["second"].text, "Cześć")
        ctrl._tick(now+1.1)
        self.assertEqual(ctrl.caption["second"].text, "Cześć")
        self.assertEqual(ctrl.caption["source"].text, "Hello")
        self.assertTrue(ctrl.caption.shown)
        self.assertEqual(ctrl.caption["source"].instance.pos.y(), ctrl.caption.step)
        ctrl._tick(now+6.2)
        self.assertFalse(ctrl.caption.shown)
        self.session.nav.ref = ""
        ctrl.tick()
        flow.stop.assert_called_once()
        self.assertIsNone(ctrl.pipeline)
        self.assertEqual(len(self.session.deleted), 1)
        self.assertFalse(ctrl.tick_timer.active)

    def test_standby(self):
        ctrl = self.menu().ctrl
        ctrl.ref = e2.DVB
        ctrl.pipeline = Mock(stats={})
        ctrl.caption = self.session.instantiateDialog(overlay.Caption, DEFAULTS)
        with patch("Screens.Standby.inStandby", True):
            ctrl.tick()
        self.assertIsNone(ctrl.pipeline)
        self.assertIn("czuwania", ctrl.last_message)

    def test_width(self):
        result = layout.split_lines("Ż"*900, 20, len)
        self.assertEqual(len(result), 6)
        self.assertTrue(all(0 < len(line) <= 20 for line in result))
        self.assertTrue(result[-1].endswith("…"))

    def test_restart_while_recording(self):
        m = self.menu()
        self.session.nav.getRecordings.return_value = ["film"]
        m.restart(True)
        self.assertIn("nagranie", self.session.open.call_args[0][1])
