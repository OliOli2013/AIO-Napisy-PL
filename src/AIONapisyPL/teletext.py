# -*- coding: utf-8 -*-
"""Small ETS 300 472 transport and Latin G0 teletext subtitle receiver."""
import http.client
import re
import time

from .configuration import Problem

# The wire carries the high bit first. Hamming 8/4 codewords include parity.
_REVERSE = bytes(int(format(n, "08b")[::-1], 2) for n in range(256))
_WORDS = (0x15, 0x02, 0x49, 0x5E, 0x64, 0x73, 0x38, 0x2F,
          0xD0, 0xC7, 0x8C, 0x9B, 0xA1, 0xB6, 0xFD, 0xEA)
_HAM = {_REVERSE[word ^ bit]: digit for digit, word in enumerate(_WORDS)
        for bit in (0, 1, 2, 4, 8, 16, 32, 64, 128)}
_POSITIONS = "#$@[\\]^_\x60{|}~"
_SETS = {
    "en": "£$@←½→↑#–¼‖¾÷", "de": "#$§ÄÖÜ^_°äöüß",
    "fr": "éïàëêùî#èâôûç", "it": "£$é°ç→↑#ùàòèì",
    "es": "ç$¡áéíóú¿üñèà", "pt": "ç$¡áéíóú¿üñèà",
    "cs": "#ůčťžýířéáěúš", "sk": "#ůčťžýířéáěúš",
    "sv": "#¤ÉÄÖÅÜ_éäöåü", "fi": "#¤ÉÄÖÅÜ_éäöåü",
    "pl": "#ńąŻŚŁćóężśłź",
}
_LATIN = {"de", "en", "es", "it", "fr", "nl", "cs", "sk", "sv", "no", "fi",
          "da", "pt", "hu", "ro", "hr", "pl", "tr", "auto"}


def available(language):
    return language in _LATIN


class Page:
    def __init__(self, number, language):
        self.mag = (number//100) % 8
        self.number = int("%02d" % (number % 100), 16)
        self.active = False
        self.rows = {}
        self.dirty = 0
        self.last = ""
        self.mapping = dict(zip(_POSITIONS, _SETS.get(language, "")))

    def take(self):
        if not self.dirty:
            return ""
        self.dirty = 0
        text = " ".join(self.rows[n] for n in sorted(self.rows) if self.rows[n])
        if text == self.last:
            return ""
        self.last = text
        return text

    def unit(self, data, stamp):
        if len(data) != 44 or data[1] != 0xe4:
            return ""
        try:
            address = _HAM[data[2]] | (_HAM[data[3]] << 4)
            magazine, row = address & 7, address >> 3
            if row == 0:
                serial = _HAM[data[11]] & 1
                if magazine != self.mag and not serial:
                    return ""
                number = _HAM[data[4]] | (_HAM[data[5]] << 4)
                result = self.take()
                self.active = magazine == self.mag and number == self.number
                self.rows.clear()
                return result
        except KeyError:
            return ""
        if self.active and magazine == self.mag and 1 <= row <= 24:
            chars = []
            for ch in data[4:].translate(_REVERSE):
                ch &= 127
                c = chr(ch) if 32 <= ch < 127 else " "
                chars.append(self.mapping.get(c, c))
            text = " ".join("".join(chars).split())
            if re.fullmatch(r"\d{1,3}\s+\d\d[:.]\d\d[:.]\d\d", text):
                text = ""
            self.rows[row] = text
            self.dirty = stamp
        return ""

    def pes(self, packet, stamp):
        if len(packet) < 10 or packet[:4] != b"\x00\x00\x01\xbd":
            return
        pos = 9 + packet[8]
        if pos >= len(packet) or not 0x10 <= packet[pos] <= 0x1f:
            return
        pos += 1
        while pos+2 <= len(packet):
            kind, length = packet[pos], packet[pos+1]
            pos += 2
            if kind in (2, 3) and length == 44:
                text = self.unit(packet[pos:pos+length], stamp)
                if text:
                    yield text
            pos += length


class TransportStream:
    def __init__(self, pid, page, language):
        self.pid = pid
        self.page = Page(page, language)
        self.buffer = b""
        self.pes = bytearray()
        self.counter = None
        self.seen = False

    def feed(self, chunk, stamp):
        data = self.buffer + chunk
        off = 0
        while len(data)-off >= 188:
            if data[off] != 0x47 or (len(data)-off >= 376 and data[off+188] != 0x47):
                sync = data.find(b"\x47", off+1)
                if sync < 0:
                    off = len(data)
                    break
                off = sync
                continue
            start = off
            off += 188
            hi = data[start+1]
            if ((hi & 31) << 8 | data[start+2]) != self.pid:
                continue
            flags = data[start+3]
            if hi & 0x80 or flags & 0xc0 or not flags & 0x10:
                continue
            self.seen = True
            cc = flags & 15
            if self.counter == cc:
                continue
            if self.counter is not None and (self.counter+1) % 16 != cc:
                self.pes.clear()
                self.page.active = False
                self.page.rows.clear()
            self.counter = cc
            idx = start + 4
            if flags & 0x20:
                idx += 1 + data[idx]
            if idx >= off:
                continue
            if hi & 0x40:
                self.pes.clear()
            elif not self.pes:
                continue
            self.pes.extend(data[idx:off])
            if len(self.pes) >= 6:
                size = 6 + (self.pes[4] << 8) + self.pes[5]
                if len(self.pes) >= size:
                    yield from self.page.pes(bytes(self.pes[:size]), stamp)
                    self.pes.clear()
        self.buffer = data[off:]
        if self.page.dirty and stamp-self.page.dirty > 0.18:
            text = self.page.take()
            if text:
                yield text


def read_teletext(plan, stop):
    """Read only the local Enigma2 TV stream. No forwarding or redirects."""
    parser = TransportStream(plan["pid"], plan["page"], plan["language"])
    conn = http.client.HTTPConnection("127.0.0.1", plan["port"], timeout=5)
    try:
        conn.request("GET", plan["path"], headers={"Connection": "close"})
        reply = conn.getresponse()
        if reply.status in (401, 403):
            raise Problem("Tuner wymaga autoryzacji lokalnego strumienia. Sprawdź ustawienia obrazu.")
        if reply.status != 200:
            raise Problem("Tuner nie udostępnił kanału na porcie %d." % plan["port"])
        start = time.monotonic()
        while not stop.is_set():
            data = reply.read(32768)
            if not data:
                raise Problem("Zakończono lokalny strumień TV.", 3)
            now = time.monotonic()
            yield from parser.feed(data, now)
            if not parser.seen and now-start > 12:
                raise Problem("W strumieniu nie ma wskazanego teletekstu. Wybierz Mowa z kanału.")
    except (OSError, http.client.HTTPException):
        raise Problem("Brak strumienia DVB na porcie %d. Sprawdź lokalny streaming." % plan["port"], 4)
    finally:
        conn.close()
