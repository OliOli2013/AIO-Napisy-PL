# -*- coding: utf-8 -*-
"""Take a receiver snapshot on the main thread. No Enigma2 object leaves it."""
import os
import re
from urllib.parse import urlsplit

from . import teletext
from .configuration import Problem, language_code

SOURCES = {"ttx": "Teletekst", "text": "Tekst", "audio": "Mowa"}
PROVIDERS = {"memory": "MyMemory", "home": "Serwer domowy", "groq": "Groq"}


def ffmpeg_path():
    for path in ("/usr/bin/ffmpeg", "/usr/local/bin/ffmpeg", "/bin/ffmpeg"):
        if os.path.isfile(path) and os.access(path, os.X_OK):
            return path
    return ""


def service_ref(session):
    try:
        ref = session.nav.getCurrentlyPlayingServiceReference()
        return ref.toString() if ref is not None else ""
    except Exception:
        return ""


def snapshot(session):
    from enigma import iServiceInformation as info
    ref = service_ref(session)
    result = {"ref": ref, "kind": "", "name": "Brak kanału", "url": "", "path": "",
              "teletext": [], "text": [], "bitmap": 0, "tracks": [], "current": 0,
              "audio_pid": -1, "txt_pid": -1, "ffmpeg": ffmpeg_path()}
    if not ref:
        return result
    nav = session.nav
    current = nav.getCurrentlyPlayingServiceReference()
    service = nav.getCurrentService()
    try:
        path = current.getPath() or ""
    except Exception:
        path = ""
    parts = ref.split(":", 10)
    if not path and len(parts) == 11:
        path = re.sub("%3[aA]", ":", parts[10].split(":", 1)[0])
    try:
        parsed = urlsplit(path)
        if parsed.scheme in ("http", "https") and parsed.hostname and not re.search(r"[\x00-\x20\x7f]", path):
            result.update(kind="IPTV", name="Kanał IPTV", url=path)
        elif not path and len(parts) == 11 and parts[0] == "1" and all(
                re.fullmatch(r"[a-fA-F0-9]{1,10}", p) for p in parts[:10]):
            result.update(kind="DVB", name="Kanał DVB", path="/" + ":".join(parts[:10]) + ":")
    except ValueError:
        pass
    if not service:
        result["kind"] = ""
        return result
    try:
        meta = service.info()
        name = str(meta.getName() or "").replace("\x86", "").replace("\x87", "").strip()
        if name and not re.search(r"(?i)https?|://|%3a|[/\\?@]", name):
            result["name"] = " ".join(name.split())[:55]
        for field, attr in (("audio_pid", "sAudioPID"), ("txt_pid", "sTXTPID")):
            if hasattr(info, attr):
                result[field] = int(meta.getInfo(getattr(info, attr)))
    except Exception:
        pass
    try:
        tracks = service.audioTracks()
        result["current"] = max(0, int(tracks.getCurrentTrack()))
        for i in range(min(32, tracks.getNumberOfTracks())):
            track = tracks.getTrackInfo(i)
            result["tracks"].append(language_code(track.getLanguage()))
    except Exception:
        pass
    try:
        subs = service.subtitle().getSubtitleList() or []
    except Exception:
        subs = []
    for item in subs:
        try:
            kind, pid, page, mag = (int(val) for val in item[:4])
            lang = language_code(item[4]) if len(item) > 4 else "auto"
            if kind == 1 and 0 <= page <= 255:
                number = 100*((mag & 7) or 8) + int("%02x" % page)
                if pid <= 0:
                    pid = result["txt_pid"]
                if 0 < pid < 8191:
                    result["teletext"].append((pid, number, lang))
            elif kind == 0:
                result["bitmap"] += 1
            elif kind == 2:
                result["text"].append(lang)
        except (IndexError, ValueError, TypeError):
            continue
    return result


def make_plan(channel, cfg, key):
    if not channel["kind"]:
        raise Problem("Włącz kanał TV na żywo. Nagrania i aplikacje VOD nie są obsługiwane.")
    direct = channel["kind"] == "IPTV"
    source, provider, language = cfg["source"], cfg["provider"], cfg["language"]
    current = channel["current"]
    index = cfg["track"] if cfg["track"] >= 0 else current
    tracks = channel["tracks"]
    detected = tracks[index] if index < len(tracks) else "auto"
    pages = list(channel["teletext"])
    if cfg["page"]:
        pages = [p for p in pages if p[1] == cfg["page"]]
        if not pages and 0 < channel["txt_pid"] < 8191:
            pages = [(channel["txt_pid"], cfg["page"], language)]
    if not direct and language != "auto":
        pages.sort(key=lambda p: p[2] != language)
    best = next((p for p in pages if teletext.available(p[2]) and p[2] != "pl" and
                 (language in ("auto", p[2]) or (p[2] == "auto" and teletext.available(language)))), None)
    if source == "auto":
        if not direct and best:
            source = "ttx"
        elif channel["text"] and direct:
            source = "text"
        else:
            source = "audio"
    plan = {"source": source, "direct": direct, "port": cfg["port"], "path": channel["path"],
            "pace": cfg["pace"], "ffmpeg": channel["ffmpeg"], "host": cfg["host"],
            "input": channel["url"] if direct else "http://127.0.0.1:%d%s" % (cfg["port"], channel["path"])}
    if source == "ttx":
        if direct or not pages:
            raise Problem("Brak strony teletekstu DVB. Wybierz Mowa z kanału lub wskaż stronę ręcznie.")
        pid, page, detected = best or pages[0]
        if not teletext.available(detected if language == "auto" else language):
            raise Problem("Ten alfabet wymaga trybu Mowa z kanału.")
        plan.update(pid=pid, page=page)
    elif source == "text":
        if channel["bitmap"] and not channel["text"] and not direct:
            raise Problem("To napisy obrazkowe. Wybierz Mowa z kanału.")
        i = cfg["subtitle"]
        detected = channel["text"][i] if i < len(channel["text"]) else "auto"
        plan["map"] = "0:s:%d" % i
    else:
        if index >= len(tracks) and tracks:
            raise Problem("Kanał nie ma wybranej ścieżki audio.")
        pid = channel["audio_pid"]
        if not direct and cfg["track"] == -1 and 0 < pid < 8191:
            plan["map"] = "0:i:%d" % pid
        else:
            plan["map"] = "0:a:%d" % index
    if language == "auto":
        language = detected
    if language == "pl":
        raise Problem("Wykryto polski język. Wybierz zagraniczną ścieżkę lub wskaż właściwy język.")
    if provider == "auto":
        provider = "groq" if key else ("home" if cfg["host"] else "memory")
    if provider == "memory":
        if source == "audio":
            raise Problem("Do tłumaczenia mowy dodaj klucz Groq w MENU lub podaj adres serwera domowego.")
        if language == "auto":
            raise Problem("Brak oznaczenia języka. Dla MyMemory ustaw język ręcznie.")
    if provider == "home" and not cfg["host"]:
        raise Problem("W MENU podaj prywatny adres IP serwera domowego.")
    if provider == "groq" and not key:
        raise Problem("W MENU dodaj swój klucz z console.groq.com/keys.")
    if source != "ttx" and not plan["ffmpeg"]:
        raise Problem("Brak FFmpeg. Zainstaluj pakiet ffmpeg w systemie tunera lub użyj teletekstu DVB.")
    plan.update(provider=provider, language=language)
    return plan


def disclosure(plan):
    data = "fragmenty dźwięku i rozpoznany tekst" if plan["source"] == "audio" else "tekst napisów"
    if plan["provider"] == "home":
        target = "serwer domowy %s przez nieszyfrowane połączenie LAN" % plan["host"]
    else:
        target = "usługa " + PROVIDERS[plan["provider"]] + " przez HTTPS"
    text = "Odbiorca danych to %s. Wysyłane będą %s." % (target, data)
    if plan["provider"] == "memory":
        text += " Bez klucza obowiązuje limit MyMemory."
    if plan["provider"] == "groq":
        text += " Obowiązują limity i taryfa Twojego konta Groq."
    if plan["direct"]:
        text += "\n\nIPTV otworzy drugie połączenie z kanałem. Sprawdź, czy pozwala na to Twój pakiet."
    return text + "\n\nZmiana kanału zatrzyma tłumaczenie. Uruchomić?"
