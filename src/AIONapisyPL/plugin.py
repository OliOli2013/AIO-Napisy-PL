# -*- coding: utf-8 -*-
import queue
import re
import subprocess
import threading
import time

from Components.ActionMap import ActionMap
from Components.Label import Label
from Plugins.Plugin import PluginDescriptor
from Screens.ChoiceBox import ChoiceBox
from Screens.MessageBox import MessageBox
from Screens.Screen import Screen
from enigma import ePoint

from . import NAME, VERSION, layout, updater
from .channel import PROVIDERS, SOURCES, disclosure, make_plan, service_ref, snapshot
from .configuration import LABELS, OPTIONS, Problem, Settings, home_address
from .overlay import Caption, Controller, dimensions, line, timer
from .services import Services

_controller = None


def get_controller(session):
    global _controller
    if _controller is None or _controller.session is not session:
        if _controller is not None:
            _controller.stop()
        _controller = Controller(session)
    return _controller


def cleanup(reason, **kwargs):
    global _controller
    if reason == 1 and _controller is not None:
        _controller.stop()
        _controller = None


def run_job(out, fn, args):
    try:
        out.put((True, fn(*args)))
    except Problem as error:
        out.put((False, str(error)))
    except Exception:
        out.put((False, "Operacja nie powiodła się. Sprawdź połączenie, datę, certyfikaty i wolne miejsce."))


def sample(provider, key, host):
    service = Services(provider, "en", key, host)
    try:
        return service.translate("Good morning. Welcome to our programme.")
    finally:
        service.close()


def health(host):
    service = Services("local", "en", host=host)
    try:
        info = service.health()
        return "Silnik gotowy.\nModel mowy: %s\nJęzyki tłumaczenia: %s" % (
            str(info.get("model", "?"))[:60], ", ".join(info.get("languages", []))[:350])
    finally:
        service.close()


def install(info):
    path = updater.download(info)
    try:
        result = subprocess.call([info["tool"], info["flag"], path], stdin=subprocess.DEVNULL,
                                 stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL)
        if result:
            raise Problem("Instalator zwrócił kod %d. Sprawdź wolne miejsce i blokadę menedżera pakietów." % result)
    finally:
        updater.remove(path)
    return info["version"]


class Main(Screen):
    def __init__(self, session):
        self.width_px, self.height_px = dimensions()
        self.ui_scale = layout.scale_for(self.width_px, self.height_px)
        self.skin = layout.menu_skin(self.width_px, self.height_px)
        Screen.__init__(self, session)
        self.skinName = "AIONapisyPLMain"
        self.setTitle(NAME)
        self.ctrl = get_controller(session)
        self.cfg = Settings()
        self.channel = snapshot(session)
        self.ref = self.channel["ref"]
        self.plugin_values = self.cfg.channel(self.ref)
        self.remember = self.cfg.ident(self.ref) in self.cfg.profiles
        self.dirty = False
        self.has_key = False
        self.page = self.cursor = 0
        self.job = None
        self.pending_update = None
        self.output = queue.Queue()
        self.previous_state = None
        self.widgets = re.findall(r'<widget [^>]*?name="([^"]+)"', self.skin)
        for name in self.widgets:
            self[name] = Label("")
        self["actions"] = ActionMap(
            ["OkCancelActions", "ColorActions", "DirectionActions", "MenuActions",
             "NumberActions", "InfobarEPGActions", "InfoActions"],
            {"ok": self.choose, "cancel": self.leave, "red": self.stop_or_leave,
             "green": self.start, "yellow": self.preview, "blue": self.next_page,
             "up": lambda: self.move(-1), "down": lambda: self.move(1),
             "left": lambda: self.adjust(-1), "right": lambda: self.adjust(1),
             "menu": lambda: self.switch(2), "0": self.check_update,
             "1": lambda: self.switch(0), "2": lambda: self.switch(1), "3": lambda: self.switch(2),
             "info": self.diagnostics, "showEventInfo": self.diagnostics}, -2)
        self.poll, self.poll_conn = timer(self.refresh)
        self.onLayoutFinish.append(self.ready)
        self.onClose.append(self.finished)

    def ready(self):
        self.ctrl.pause_display(True)
        self.render()
        self.poll.start(350)

    def finished(self):
        self.poll.stop()
        self.ctrl.pause_display(False)

    def message(self, text, error=False):
        self.session.open(MessageBox, text, MessageBox.TYPE_ERROR if error else MessageBox.TYPE_INFO)

    def confirm(self, text, callback):
        self.session.openWithCallback(callback, MessageBox, text, MessageBox.TYPE_YESNO, default=False)

    def move(self, step):
        if not self.job:
            self.cursor = (self.cursor+step) % len(layout.PAGES[self.page])
            self.render()

    def switch(self, index):
        if not self.job:
            self.page, self.cursor = index, 0
            self.render()

    def next_page(self):
        self.switch((self.page+1) % 3)

    def field(self):
        return layout.PAGES[self.page][self.cursor][0]

    def adjust(self, step):
        if self.job:
            return
        field = self.field()
        if field == "remember":
            self.remember = not self.remember
        elif field in OPTIONS:
            items = [value for value, name in OPTIONS[field]]
            current = items.index(self.plugin_values[field])
            self.plugin_values[field] = items[(current+step) % len(items)]
        else:
            return
        self.dirty = True
        self.render()

    def choose(self):
        if self.job:
            return
        field = self.field()
        if field in OPTIONS:
            items = [(title, value) for value, title in OPTIONS[field]]
            index = [item[1] for item in items].index(self.plugin_values[field])
            self.session.openWithCallback(self.option_chosen, ChoiceBox,
                                          title=layout.PAGES[self.page][self.cursor][1],
                                          list=items, selection=index)
        elif field == "remember":
            self.adjust(1)
        elif field == "setup":
            self.session.openWithCallback(self.setup_action, ChoiceBox, title="AIO Local • bez klucza",
                                          list=[("Instrukcja instalacji na komputerze", "help"), ("Sprawdź gotowość AIO Local", "health"),
                                                ("Usuń nieużywany klucz z wersji 1.x", "clear")])
        elif field in ("port", "host", "page"):
            self.keyboard(field)
        elif field == "test":
            self.test()
        elif field == "update":
            self.check_update()
        elif field == "diagnostics":
            self.diagnostics()

    def option_chosen(self, item):
        if item and self.field() in OPTIONS:
            self.plugin_values[self.field()] = item[1]
            self.dirty = True
            self.render()

    def setup_action(self, answer):
        if not answer:
            return
        if answer[1] == "help":
            self.message("Na komputerze z Linuxem lub Windows uruchom AIO Local według instrukcji w repozytorium:\n"
                         "github.com/OliOli2013/AIO-Napisy-PL\n\n"
                         "Pobierz modele jeden raz, uruchom serwer na prywatnym IP, wpisz ten adres tutaj. "
                         "Port silnika: 8765. Po przygotowaniu działa bez internetu i bez kluczy. "
                         "Komputer musi pozostać uruchomiony.")
        elif answer[1] == "clear":
            self.confirm("Usunąć nieużywany klucz zapisany przez wersję 1.x?", self.clear_key)
        else:
            host = self.plugin_values["host"]
            if not host:
                self.message("Najpierw wpisz prywatny adres IP komputera.", True)
            else:
                self.work("health", health, host)

    def clear_key(self, yes):
        if yes:
            self.ctrl.stop("Tłumaczenie zatrzymane.")
            try:
                self.cfg.forget_key()
                self.has_key = False
            except OSError:
                self.message("Brak możliwości usunięcia pliku z kluczem.", True)
            self.render()

    def keyboard(self, field):
        try:
            from Screens.VirtualKeyBoard import VirtualKeyBoard
            from Components.Input import Input
        except ImportError:
            self.message("W systemie brakuje klawiatury ekranowej. Użyj plików konfiguracyjnych.", True)
            return
        titles = {"host": "Prywatny adres IPv4 komputera", "port": "Lokalny port streamingu DVB",
                  "page": "Strona napisów 100–899 lub 0 dla automatu"}
        self.session.openWithCallback(lambda text: self.input_done(field, text), VirtualKeyBoard,
                                      title=titles[field], text=str(self.plugin_values[field]),
                                      type=Input.TEXT)

    def input_done(self, field, value):
        if value is None:
            return
        value = value.strip()
        try:
            if field == "host":
                if value and not home_address(value):
                    raise Problem("Wskaż prywatny adres IPv4, np. 192.168.1.25, lub zostaw puste pole.")
                self.plugin_values[field] = home_address(value)
            elif field in ("port", "page"):
                if not value.isdigit() or len(value) > 5:
                    raise Problem("Podaj liczbę.")
                n = int(value)
                if field == "page" and n != 0 and not 100 <= n <= 899:
                    raise Problem("Strona musi mieć numer od 100 do 899 lub 0.")
                if field == "port" and not 1 <= n <= 65535:
                    raise Problem("Port musi mieć numer od 1 do 65535.")
                self.plugin_values[field] = n
            self.dirty = True
            self.render()
        except Problem as error:
            self.message(str(error), True)
        except (OSError, ValueError):
            self.message("Błąd wartości lub zapisu ustawienia.", True)

    def save(self):
        if self.dirty:
            try:
                self.cfg.save(self.plugin_values, self.ref, self.remember)
                self.dirty = False
            except OSError:
                self.message("Nie udało się zapisać ustawień w /etc/enigma2. Sprawdź uprawnienia i wolne miejsce.", True)
                return False
        return True

    def leave(self):
        if self.job:
            return
        if self.save():
            self.close()
        else:
            self.dirty = False

    def stop_or_leave(self):
        if self.ctrl.pipeline:
            self.ctrl.stop("Tłumaczenie zatrzymane.")
            self.render()
        elif not self.job:
            self.leave()

    def preview(self):
        if not self.job:
            self.session.open(Caption, dict(self.plugin_values), True)

    def get_plan(self):
        self.channel = snapshot(self.session)
        if self.channel["ref"] != self.ref:
            raise Problem("Zmieniono kanał. Wróć do TV i ponownie otwórz wtyczkę.")
        return make_plan(self.channel, self.plugin_values, "")

    def start(self):
        if self.job:
            return
        try:
            plan = self.get_plan()
        except Problem as error:
            self.render()
            self.message(str(error), True)
            return
        self.confirm(disclosure(plan), lambda ok: self.begin(ok, plan))

    def begin(self, ok, plan):
        if not ok or not self.save():
            return
        try:
            if self.get_plan() != plan:
                raise Problem("Zmieniła się ścieżka lub usługa. Wybierz Tłumacz ponownie.")
            self.ctrl.start(self.ref, plan, self.plugin_values, "")
            self.close()
        except Problem as error:
            self.message(str(error), True)

    def diagnostics(self):
        if self.job:
            return
        c = snapshot(self.session)
        try:
            plan = make_plan(c, self.plugin_values, "")
            result = "%s   /   %s   /   %s" % (SOURCES[plan["source"]], PROVIDERS[plan["provider"]],
                                              LABELS[plan["language"]])
        except Problem as issue:
            result = str(issue)
        pages = ", ".join("%s (%s)" % (page, lang) for _, page, lang in c["teletext"])
        counts = self.ctrl.pipeline.stats if self.ctrl.pipeline else self.ctrl.last_stats
        data = ["AIO Napisy PL  "+VERSION, c["name"]+"   "+c["kind"], result,
                "FFmpeg  " + (c["ffmpeg"] or "brak w systemie"), "Port DVB  %d" % self.plugin_values["port"],
                "Dźwięk  " + (", ".join(c["tracks"]) or "brak danych"),
                "Strony napisów  " + (pages or "brak w opisie kanału"),
                "Tekst  %d     Obrazkowe  %d" % (len(c["text"]), c["bitmap"]),
                "Fragmenty  %d     Przetłumaczone  %d     Pominięte  %d" %
                tuple(counts.get(k, 0) for k in ("captured", "translated", "skipped")),
                "Ostatnia odpowiedź  %d ms (od końca fragmentu)" % counts.get("latency", 0)]
        if counts.get("language"):
            data.append("Wykryty język: " + LABELS.get(counts["language"], counts["language"]))
        if self.ctrl.last_message:
            data.append(self.ctrl.last_message)
        self.message("\n".join(data))

    def test(self):
        provider = self.plugin_values["provider"]
        key, host = "", self.plugin_values["host"]
        if not host:
            self.message("Najpierw wpisz adres lokalnego serwera.", True)
            return
        self.confirm("Wysłać przykład po angielsku do usługi %s? Test nie używa dźwięku kanału." % PROVIDERS[provider],
                     lambda ok: self.work("test", sample, provider, key, host) if ok else None)

    def check_update(self):
        if not self.job:
            self.work("check", updater.check)

    def work(self, job, fn, *args):
        if self.job:
            return
        self.job = job
        self.render()
        try:
            threading.Thread(target=run_job, args=(self.output, fn, args), daemon=True).start()
        except RuntimeError:
            self.job = None
            self.render()
            self.message("Brak zasobów do uruchomienia zadania.", True)

    def job_done(self, job, success, result):
        if not success:
            self.message(result, True)
        elif job == "health":
            self.message(result)
        elif job == "test":
            self.message("Good morning. Welcome to our programme.\n\n"+result)
        elif job == "check":
            if not result:
                self.message("Masz aktualną wersję "+VERSION+".")
                return
            self.pending_update = result
            self.confirm("Dostępna wersja %s (%s).\n\n%s\n\nZatrzymać napisy, pobrać i zainstalować aktualizację?" %
                         (result["version"], result["ext"].upper(), result["notes"]), self.accept_update)
        elif job == "install":
            self.confirm("Zainstalowano wersję %s. Restart GUI przerwie oglądanie. Uruchomić GUI ponownie?" % result,
                         self.restart)

    def accept_update(self, yes):
        info, self.pending_update = self.pending_update, None
        if yes and info and self.save():
            self.ctrl.stop("Tłumaczenie zatrzymane.")
            self.work("install", install, info)

    def restart(self, yes):
        if yes:
            try:
                if self.session.nav.getRecordings():
                    self.message("Trwa nagranie. Uruchom GUI ponownie po jego zakończeniu.")
                    return
                from Screens.Standby import TryQuitMainloop
                self.session.open(TryQuitMainloop, 3)
            except Exception:
                self.message("Uruchom interfejs Enigma2 ponownie z menu zasilania.")

    def refresh(self):
        if not getattr(self, "execing", True):
            return
        if self.job:
            try:
                success, value = self.output.get_nowait()
            except queue.Empty:
                return
            job, self.job = self.job, None
            self.render()
            self.job_done(job, success, value)
            return
        if self.previous_state != self.state():
            self.render()
        else:
            self["clock"].setText(time.strftime("%H:%M:%S"))

    def state(self):
        return (bool(self.ctrl.pipeline), self.ctrl.last_message,
                self.ctrl.pipeline.stats["translated"] if self.ctrl.pipeline else 0)

    def render(self):
        self.previous_state = self.state()
        active = self.ctrl.pipeline
        try:
            plan = make_plan(self.channel, self.plugin_values, self.has_key)
            mode = "%s   /   %s   /   %s" % (SOURCES[plan["source"]], PROVIDERS[plan["provider"]],
                                           LABELS[plan["language"]])
            detail = "Zielony przycisk uruchamia tłumaczenie. Zmiana kanału zatrzymuje napisy."
        except Problem as error:
            mode, detail = "Wymaga konfiguracji", str(error)
        if self.ctrl.last_message and not self.dirty and mode != "Wymaga konfiguracji":
            detail = self.ctrl.last_message
        if active and not self.ctrl.last_message:
            detail = "Przetłumaczono  %d    •    Odpowiedź  %d ms\nZmiany zastosujesz zielonym przyciskiem." % (
                active.stats["translated"], active.stats["latency"])
        data = layout.menu_data(self.page, self.cursor, self.plugin_values, self.remember, self.channel, False,
                                mode, detail, bool(active), time.strftime("%H:%M:%S"))
        if self.job:
            data["activity"] = {"test": "Testuję tłumacza…", "check": "Sprawdzam GitHub…",
                                "install": "Instaluję aktualizację…"}[self.job]
            data["hint"] = "Poczekaj na zakończenie operacji."
        for name, value in data.items():
            if name in ("detail", "hint", "preview_text"):
                self[name].setText(value)
            else:
                line(self[name], value, int(27*self.ui_scale))
        for name, x, y in (("focus", 46, layout.row_y(self.cursor)), ("stripe", 46, layout.row_y(self.cursor)),
                           ("underline", 56+self.page*295, 203)):
            self[name].instance.move(ePoint(round(x*self.ui_scale), round(y*self.ui_scale)))


def main(session, **kwargs):
    session.open(Main)


def Plugins(**kwargs):
    desc = "Polskie napisy na żywo z mowy, teletekstu i ścieżek tekstowych."
    return [PluginDescriptor(name=NAME, description=desc, where=PluginDescriptor.WHERE_PLUGINMENU,
                             icon="plugin.png", fnc=main),
            PluginDescriptor(name=NAME, description=desc, where=PluginDescriptor.WHERE_EXTENSIONSMENU, fnc=main),
            PluginDescriptor(where=PluginDescriptor.WHERE_SESSIONSTART, fnc=cleanup)]
