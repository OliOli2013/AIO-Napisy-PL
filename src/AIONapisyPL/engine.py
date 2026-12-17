# -*- coding: utf-8 -*-
"""Bounded in-memory pipeline, with independent lifetime for each channel."""
import queue
import threading
import time

from .capture import read_media
from .configuration import Problem
from .services import Services, clean
from .teletext import read_teletext


def offer(target, value):
    try:
        target.put_nowait(value)
    except queue.Full:
        try:
            target.get_nowait()
        except queue.Empty:
            pass
        try:
            target.put_nowait(value)
        except queue.Full:
            pass
        return False
    return True


def remove_overlap(previous, text):
    # Some teletext pages repeat the previous line while adding the next.
    before, after = previous.split(), text.split()
    for n in range(min(len(before), len(after), 20), 1, -1):
        if before[-n:] == after[:n]:
            return " ".join(after[n:])
    return text


class Pipeline:
    def __init__(self, plan, key="", reader=None, services=None):
        self.plan = plan
        self.audio = plan["source"] == "audio"
        self.reader = reader or (read_teletext if plan["source"] == "ttx" else read_media)
        self.services = services or Services(plan["provider"], plan["language"], key, plan["host"])
        self.stop_event = threading.Event()
        self.pending = queue.Queue(maxsize=2)
        self.events = queue.Queue(maxsize=8)
        self.stats = {"captured": 0, "translated": 0, "skipped": 0, "latency": 0}
        self.workers = []
        self.reason = ""
        self.started = time.monotonic()
        self.paused_until = 0

    def start(self):
        for callback in (self.translate, self.capture):
            thread = threading.Thread(target=callback, daemon=True)
            thread.start()
            self.workers.append(thread)

    def stop(self):
        self.stop_event.set()

    def fail(self, reason):
        if not self.stop_event.is_set():
            self.reason = reason
            self.stop_event.set()

    def status(self, text):
        if not self.stop_event.is_set():
            offer(self.events, ("status", time.monotonic(), "", text))

    def capture(self):
        failures = 0
        while not self.stop_event.is_set():
            try:
                for item in self.reader(self.plan, self.stop_event):
                    if self.stop_event.is_set():
                        return
                    failures = 0
                    stamp = time.monotonic()
                    self.stats["captured"] += 1
                    if stamp < self.paused_until or not offer(self.pending, (stamp, item)):
                        self.stats["skipped"] += 1
                return
            except Problem as error:
                failures += 1
                if not error.retry or failures > 2:
                    self.fail(str(error))
                    return
                self.status("%s Ponawiam za %d s." % (error, error.retry))
                self.stop_event.wait(error.retry)
            except Exception:
                self.fail("Nie udało się odczytać sygnału. Sprawdź rodzaj kanału i ścieżkę.")
                return

    def translate(self):
        previous, stamp_before = "", 0
        errors = 0
        try:
            while not self.stop_event.is_set():
                try:
                    stamp, data = self.pending.get(timeout=0.25)
                except queue.Empty:
                    continue
                if stamp < self.paused_until or time.monotonic()-stamp > 5:
                    self.stats["skipped"] += 1
                    continue
                try:
                    combined = None
                    if self.audio:
                        self.services.pace("speech", self.stop_event)
                        if self.stop_event.is_set():
                            break
                        if self.plan.get("provider") == "local":
                            text, combined = self.services.translate_audio(data)
                        else:
                            text = self.services.recognize(data)
                    else:
                        text = clean(data)
                    if not text or self.stop_event.is_set():
                        continue
                    source = text
                    if stamp-stamp_before < 7:
                        if text == previous and (not self.audio or stamp-stamp_before < 2.5):
                            continue
                        if text != previous and self.plan["source"] == "ttx":
                            source = remove_overlap(previous, text)
                    if not source:
                        continue
                    self.services.pace("text", self.stop_event)
                    if self.stop_event.is_set():
                        break
                    if time.monotonic()-stamp > 7:
                        self.stats["skipped"] += 1
                        continue
                    translated = combined if combined is not None else self.services.translate(source)
                    language = getattr(self.services, "detected_language", "")
                    if isinstance(language, str) and language:
                        self.stats["language"] = language
                    errors = 0
                    done = time.monotonic()
                    if self.stop_event.is_set():
                        break
                    if done-stamp > 9:
                        self.stats["skipped"] += 1
                        continue
                    previous, stamp_before = text, stamp
                    self.stats.update(translated=self.stats["translated"]+1, latency=int((done-stamp)*1000))
                    offer(self.events, ("caption", done, source, translated))
                except Problem as error:
                    errors += 1
                    if not error.retry or errors >= 3:
                        self.fail(str(error))
                        break
                    self.paused_until = time.monotonic()+error.retry
                    self.status("%s Przerwa %d s." % (error, error.retry))
                    self.stop_event.wait(error.retry)
        except Exception:
            self.fail("Nieoczekiwana odpowiedź usługi. Sprawdź dostawcę tłumaczenia.")
        finally:
            self.services.close()
