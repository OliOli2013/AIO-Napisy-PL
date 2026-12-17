# -*- coding: utf-8 -*-
"""Translation and speech adapters. All I/O runs outside the Enigma2 main loop."""
import html
import http.client
import json
import os
import re
import struct
from collections import OrderedDict
from urllib.parse import urlencode

from . import VERSION
from .configuration import Problem, home_address

MAX_REPLY = 256 * 1024


def clean(text):
    if not isinstance(text, str):
        return ""
    text = re.sub(r"<[^>]{1,120}>|\{\\[^}]*\}", " ", text[:2048])
    text = re.sub(r"[\x00-\x1f\x7f-\x9f\u202a-\u202e\u2066-\u2069]", " ", html.unescape(text))
    return " ".join(text.split())[:600]


def fragments(text, limit=480):
    while text:
        if len(text.encode("utf-8")) <= limit:
            yield text
            return
        piece = text.encode("utf-8")[:limit].decode("utf-8", "ignore")
        pos = piece.rfind(" ")
        n = pos if pos > len(piece)//2 else len(piece)
        yield text[:n]
        text = text[n:].lstrip()


def wav(samples):
    # Mono, 16-bit little-endian PCM at 16 kHz. No temporary audio files.
    return struct.pack("<4sI4s4sIHHIIHH4sI", b"RIFF", len(samples)+36, b"WAVE",
                       b"fmt ", 16, 1, 1, 16000, 32000, 2, 16, b"data", len(samples)) + samples


def multipart(samples, fields):
    boundary = "AIO" + os.urandom(16).hex()
    parts = []
    for field, value in fields.items():
        parts.append(('--%s\r\nContent-Disposition: form-data; name="%s"\r\n\r\n%s\r\n'
                      % (boundary, field, value)).encode())
    parts.append(('--%s\r\nContent-Disposition: form-data; name="file"; filename="tv.wav"\r\n'
                  'Content-Type: audio/wav\r\n\r\n' % boundary).encode())
    parts.extend((wav(samples), ("\r\n--%s--\r\n" % boundary).encode()))
    return b"".join(parts), "multipart/form-data; boundary=" + boundary


def _error(code, wait):
    if code in (401, 403):
        raise Problem("Brak dostępu. Sprawdź adres dozwolonego tunera na serwerze.")
    if code == 429:
        try:
            delay = int(float(wait)) + 1
        except (ValueError, TypeError, OverflowError):
            delay = 30
        if delay > 90:
            raise Problem("Silnik jest zajęty. Spróbuj ponownie.")
        raise Problem("Silnik jest zajęty. Wstrzymuję wysyłanie.", max(5, delay))
    if code >= 500 or code == 408:
        raise Problem("Usługa chwilowo niedostępna.", 5)
    raise Problem("Usługa odrzuciła zapytanie (HTTP %d). Sprawdź tryb i język." % code)


class Transport:
    """One reusable connection per host. Never forward a key through redirects."""
    def __init__(self):
        self.connections = {}

    def close(self):
        for connection in self.connections.values():
            connection.close()
        self.connections.clear()

    def request(self, host, path, body=None, mime="application/json", key="", port=None):
        headers = {"User-Agent": "AIONapisyPL/" + VERSION, "Accept": "application/json"}
        if key or port not in (8080, 5000, 8765) or not host or home_address(host) != host:
            raise Problem("Dozwolone są wyłącznie lokalne serwery bez klucza.")
        if body is not None:
            headers["Content-Type"] = mime
        target = (host, port)
        try:
            conn = self.connections.get(target)
            if conn is None:
                conn = http.client.HTTPConnection(host, port, timeout=9)
                self.connections[target] = conn
            conn.request("GET" if body is None else "POST", path, body=body, headers=headers)
            response = conn.getresponse()
            raw = response.read(MAX_REPLY+1)
            if response.status != 200:
                _error(response.status, response.getheader("Retry-After"))
            if len(raw) > MAX_REPLY:
                raise Problem("Za duża odpowiedź usługi.", 3)
            data = json.loads(raw.decode("utf-8"))
            if not isinstance(data, dict):
                raise ValueError()
            return data
        except Problem:
            self.close()
            raise
        except (ValueError, OSError, http.client.HTTPException):
            self.close()
            raise Problem("Brak poprawnej odpowiedzi. Sprawdź połączenie z usługą.", 3)


class Services:
    def __init__(self, provider, language, key="", host="", transport=None):
        if provider not in ("local", "home"):
            raise Problem("Wybierz lokalny silnik tłumaczenia.")
        self.provider, self.language = provider, language
        self.host = home_address(host)
        self.net = transport or Transport()
        self.cache = OrderedDict()
        self.detected_language = ""

    def close(self):
        self.net.close()

    def pace(self, action, stop):
        # Local requests use bounded queues; there are no external service quotas.
        return

    def health(self):
        data = self.net.request(self.host, "/health", port=8765)
        if data.get("ready") is not True:
            raise Problem("Silnik AIO Local nie jest gotowy. Sprawdź modele na komputerze.")
        return data

    def translate_audio(self, samples):
        data = self.net.request(self.host, "/v1/speech?" + urlencode({"source": self.language}),
                                wav(samples), "audio/wav", port=8765)
        self.detected_language = clean(data.get("language"))[:12]
        text, translated = clean(data.get("text")), clean(data.get("translatedText"))
        if text and not translated:
            raise Problem("Silnik nie zwrócił tłumaczenia.", 2)
        return text, translated

    def recognize(self, samples):
        if self.provider == "local":
            return self.translate_audio(samples)[0]
        fields = {"response_format": "json", "language": self.language, "temperature": "0"}
        body, mime = multipart(samples, fields)
        data = self.net.request(self.host, "/inference", body, mime, port=8080)
        segments = data.get("segments")
        if isinstance(segments, list) and segments:
            try:
                if all(float(s.get("no_speech_prob", 0)) > 0.80 for s in segments):
                    return ""
            except (TypeError, AttributeError, ValueError):
                pass
        result = clean(data.get("text"))
        if result.lower().strip("[]() .!") in ("music", "applause", "silence", "musik", "muzyka", "cisza"):
            return ""
        return result

    def translate(self, text):
        text = clean(text)
        if not text or self.language == "pl":
            return text
        if text in self.cache:
            self.cache.move_to_end(text)
            return self.cache[text]
        if self.provider == "local":
            args = {"text": text, "source": self.language}
            data = self.net.request(self.host, "/v1/translate", json.dumps(args).encode(), port=8765)
            self.detected_language = clean(data.get("language"))[:12]
        else:
            args = {"q": text, "source": self.language, "target": "pl", "format": "text"}
            data = self.net.request(self.host, "/translate", json.dumps(args).encode(), port=5000)
        translated = clean(data.get("translatedText"))
        if not translated:
            raise Problem("Silnik nie zwrócił tłumaczenia.", 2)
        self.cache[text] = translated
        if len(self.cache) > 160:
            self.cache.popitem(last=False)
        return translated
