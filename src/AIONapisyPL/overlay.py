# -*- coding: utf-8 -*-
"""The player retains focus. Only a separate preview uses a modal screen."""
import queue
import time
from collections import deque

from Components.ActionMap import ActionMap
from Components.Label import Label
from Screens.Screen import Screen
from enigma import ePoint, eTimer, getDesktop

from . import layout
from .channel import service_ref
from .engine import Pipeline
from .configuration import Problem


def dimensions():
    size = getDesktop(0).size()
    return size.width(), size.height()


def timer(callback):
    obj = eTimer()
    try:
        obj.callback.append(callback)
        return obj, None
    except (AttributeError, TypeError):
        return obj, obj.timeout.connect(callback)


def metrics(widget, default_size=28):
    instance = widget.instance
    limit = instance.size().width() - max(8, default_size//2)

    def measure(text):
        try:
            instance.setText(text)
            width = instance.calculateSize().width()
            if width > 0:
                return width
        except Exception:
            pass
        return sum(0.35 if c in " iIl.,:!" else 0.65 for c in text)*default_size

    return limit, measure


def line(widget, text, font=28):
    if getattr(widget, "instance", None) is None:
        widget.setText(text)
        return
    limit, measure = metrics(widget, font)
    short = layout.fit(text, limit, measure)
    widget.setText(short)
    widget.instance.setText(short)


class Caption(Screen):
    def __init__(self, session, cfg, preview=False):
        w, h = dimensions()
        self.skin = layout.overlay_skin(w, h, cfg)
        Screen.__init__(self, session)
        self.skinName = "AIONapisyPLCaption"
        self.font = max(15, round(layout.scale_for(w, h)*cfg["size"]))
        self.original = cfg["original"]
        self.step = round(self.font*1.35) + max(1, round(3*layout.scale_for(w, h)))
        for name in (("first", "second", "source") if self.original else ("first", "second")):
            self[name] = Label("")
        if preview:
            self["actions"] = ActionMap(["OkCancelActions", "ColorActions"],
                                        dict.fromkeys(("cancel", "ok", "red", "green", "yellow", "blue"),
                                                      self.close), -2)
            self.expiry, self.conn = timer(self.close)
            self.onClose.append(self.expiry.stop)
            self.onLayoutFinish.append(self.example)

    def example(self):
        self.put(layout.ORIGINAL, layout.SAMPLE)
        self.expiry.start(7500, True)

    def put(self, source, text):
        limit, measure = metrics(self["second"], self.font)
        lines = layout.split_lines(text, limit, measure) or [""]
        self.display(source, lines[:2])
        return [lines[i:i+2] for i in range(2, len(lines), 2)]

    def display(self, source, lines):
        if self.original:
            if source:
                self["source"].instance.move(ePoint(0, 0 if len(lines) > 1 else self.step))
                line(self["source"], source, int(self.font*0.68))
                self["source"].show()
            else:
                self["source"].hide()
        if len(lines) > 1:
            self["first"].setText(lines[0])
            self["first"].show()
        else:
            self["first"].hide()
        self["second"].setText(lines[-1])
        self["second"].instance.setText(lines[-1])


def sleeping():
    try:
        from Screens import Standby
        return bool(Standby.inStandby or getattr(Standby, "inTryQuitMainloop", False))
    except (ImportError, AttributeError):
        return False


class Controller:
    """One pipeline per Enigma2 session. Never reuse results across channel changes."""
    def __init__(self, session):
        self.session = session
        self.tick_timer, self.tick_conn = timer(self.tick)
        self.pipeline = None
        self.caption = None
        self.menu = False
        self.last_message = ""
        self.last_stats = {}
        self.ref = ""
        self.due = deque(maxlen=6)
        self.rest = deque()
        self.until = 0
        self.page_at = 0
        self.source = ""
        self.plan_name = ""
        self.last_visible = 0
        self.warned = False

    def start(self, channel_ref, plan, config, key):
        self.stop()
        if sleeping() or not channel_ref or service_ref(self.session) != channel_ref:
            raise Problem("Kanał się zmienił. Otwórz ponownie wtyczkę na wybranym kanale.")
        self.ref = channel_ref
        self.config = dict(config)
        self.last_message = ""
        self.warned = False
        self.last_stats = {}
        self.plan_name = plan["source"]
        try:
            self.caption = self.session.instantiateDialog(Caption, self.config)
            if self.caption is None:
                raise RuntimeError()
            self.caption.hide()
            self.pipeline = Pipeline(plan, key)
            self.pipeline.start()
            self.tick_timer.start(125)
        except Exception:
            self.stop()
            raise Problem("Nie udało się uruchomić nakładki. Sprawdź zgodność obrazu Enigma2.")

    def stop(self, reason=""):
        self.tick_timer.stop()
        if self.pipeline:
            self.pipeline.stop()
            self.last_stats = dict(self.pipeline.stats)
            self.pipeline = None
        if self.caption:
            try:
                self.session.deleteDialog(self.caption)
            except Exception:
                try:
                    self.caption.hide()
                except Exception:
                    pass
            self.caption = None
        self.due.clear()
        self.rest.clear()
        self.until = self.page_at = self.last_visible = 0
        self.source = self.ref = ""
        if reason:
            self.last_message = reason

    def pause_display(self, value):
        self.menu = value
        if self.caption and value:
            self.caption.hide()

    def tick(self):
        try:
            self._tick(time.monotonic())
        except Exception:
            self.stop("Błąd wyświetlania. Wybierz inny rozmiar napisów.")

    def show(self, text, source, now, seconds):
        self.rest = deque(self.caption.put(source, text))
        self.source = source
        self.page_at = now + min(3.0, max(1.3, seconds/(len(self.rest)+1)))
        self.until = now + seconds
        self.last_visible = now
        if not self.menu and not self.caption.shown:
            self.caption.show()

    def _tick(self, now):
        if not self.caption:
            return
        if sleeping() or service_ref(self.session) != self.ref:
            self.stop("Zatrzymano po zmianie kanału lub przejściu w stan czuwania.")
            return
        if self.pipeline:
            failure = self.pipeline.reason
            if failure:
                self.last_stats = dict(self.pipeline.stats)
                self.pipeline.stop()
                self.pipeline = None
                self.due.clear()
                self.last_message = failure
                self.show(failure, "", now, 8)
            else:
                self.consume(now)
        if self.until and now >= self.until:
            self.caption.hide()
            self.until = 0
            self.rest.clear()
            if not self.pipeline:
                self.stop()
                return
        if self.until and not self.menu:
            if self.rest and now >= self.page_at:
                self.caption.display(self.source, self.rest.popleft())
                self.page_at = now + max(1.0, (self.until-now)/(len(self.rest)+1))
            if not self.caption.shown:
                self.caption.show()

    def consume(self, now):
        delay = self.config["delay"]/1000.0
        while True:
            try:
                kind, timestamp, original, result = self.pipeline.events.get_nowait()
            except queue.Empty:
                break
            if kind == "status":
                self.last_message = result
                self.show(result, "", now, 4)
            else:
                self.due.append((timestamp+delay, original, result))
        newest = None
        while self.due and self.due[0][0] <= now:
            newest = self.due.popleft()
        if newest and now-newest[0] < self.config["hold"]:
            self.last_message = ""
            self.show(newest[2], newest[1], now, self.config["hold"])
        elif not self.last_visible and not self.menu:
            self.show("Nasłuchuję kanału…" if self.plan_name == "audio" else "Czekam na napisy…", "", now, 2)
        elif not self.warned and now-self.pipeline.started > 30 and not self.pipeline.stats["captured"]:
            self.warned = True
            self.show("Brak mowy lub tekstu. Sprawdź źródło w AIO Napisy PL.", "", now, 6)
