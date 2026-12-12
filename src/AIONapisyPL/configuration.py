# -*- coding: utf-8 -*-
"""Ustawienia odbiornika. Klucz nie jest częścią ustawień ani profilu stacji."""
import hashlib
import json
import os
import re
import tempfile

ROOT = "/etc/enigma2"
JSON_NAME = "aionapisypl.json"
KEY_NAME = "aionapisypl.key"
LANGUAGES = (
    ("auto", "Automatycznie", ""),
    ("en", "Angielski", "eng"), ("de", "Niemiecki", "deu ger"),
    ("fr", "Francuski", "fra fre"), ("it", "Włoski", "ita"),
    ("es", "Hiszpański", "spa"), ("pt", "Portugalski", "por"),
    ("nl", "Niderlandzki", "nld dut"), ("cs", "Czeski", "ces cze"),
    ("sk", "Słowacki", "slk slo"), ("uk", "Ukraiński", "ukr"),
    ("ru", "Rosyjski", "rus"), ("tr", "Turecki", "tur"),
    ("sv", "Szwedzki", "swe"), ("no", "Norweski", "nor nob"),
    ("da", "Duński", "dan"), ("fi", "Fiński", "fin"),
    ("hu", "Węgierski", "hun"), ("ro", "Rumuński", "ron rum"),
    ("el", "Grecki", "ell gre"), ("hr", "Chorwacki", "hrv"),
    ("bg", "Bułgarski", "bul"), ("ar", "Arabski", "ara"),
    ("ja", "Japoński", "jpn"), ("zh", "Chiński", "chi zho"),
    ("ko", "Koreański", "kor"), ("pl", "Polski", "pol"),
)
LANG_MAP = {word: short for short, _, extra in LANGUAGES for word in [short] + extra.split()}
LABELS = {short: name for short, name, _ in LANGUAGES}
OPTIONS = {
    "source": (("auto", "Automatycznie"), ("audio", "Mowa z kanału"),
               ("ttx", "Teletekst DVB"), ("text", "Napisy tekstowe")),
    "provider": (("auto", "Automatycznie"), ("memory", "MyMemory · tekst"),
                 ("groq", "Groq · klucz API"), ("home", "Serwer domowy")),
    "language": tuple((code, name) for code, name, _ in LANGUAGES),
    "pace": (("fast", "Szybki"), ("balanced", "Zrównoważony"), ("long", "Dłuższe zdania")),
    "size": ((38, "Średnie"), (44, "Duże"), (50, "Bardzo duże"), (32, "Małe")),
    "height": ((7, "7% od dołu"), (11, "11% od dołu"), (17, "17% od dołu"), (3, "3% od dołu")),
    "delay": tuple((v, "Bez korekty" if v == 0 else "+%g s" % (v / 1000)) for v in (0, 500, 1000, 1500, 2000, 3000, 5000)),
    "color": (("white", "Białe"), ("yellow", "Żółte"), ("mint", "Miętowe")),
    "backdrop": (("shade", "Półprzezroczyste"), ("dark", "Czarne"), ("none", "Sam cień")),
    "original": ((False, "Nie"), (True, "Tak")),
    "hold": tuple((v, "%d s" % v) for v in (5, 6, 8, 3, 4)),
    "track": ((-1, "Bieżąca"),) + tuple((i, "Ścieżka %d" % (i+1)) for i in range(8)),
    "subtitle": tuple((i, "Ścieżka %d" % (i+1)) for i in range(8)),
}
DEFAULTS = {name: choices[0][0] for name, choices in OPTIONS.items()}
DEFAULTS.update({"host": "", "port": 8001, "page": 0})
LOCAL_FIELDS = ("source", "language", "track", "subtitle", "page", "delay")
GROQ_KEY = re.compile(r"^gsk_[A-Za-z0-9_-]{16,190}$")


class Problem(Exception):
    """Only these curated messages may be displayed on the receiver."""
    def __init__(self, message, retry=0):
        super().__init__(message)
        self.retry = retry


def language_code(value):
    for item in re.split(r"[^a-z]", str(value or "").lower()):
        if item in LANG_MAP:
            return LANG_MAP[item]
    return "auto"


def home_address(value):
    # No DNS, URLs, credentials or public HTTP hosts for private LAN mode.
    try:
        parts = str(value).strip().split(".")
        a, b, c, d = (int(s) for s in parts)
        if any(n < 0 or n > 255 for n in (a, b, c, d)):
            return ""
        if a == 10 or (a == 172 and 16 <= b <= 31) or (a == 192 and b == 168) or (a, b, c, d) == (127, 0, 0, 1):
            return "%d.%d.%d.%d" % (a, b, c, d)
    except (ValueError, TypeError):
        pass
    return ""


def validate(values):
    out = dict(DEFAULTS)
    if not isinstance(values, dict):
        return out
    for name in OPTIONS:
        value = values.get(name)
        if type(value) is type(DEFAULTS[name]) and value in dict(OPTIONS[name]):
            out[name] = value
    for key, low, high in (("port", 1, 65535), ("page", 100, 899)):
        n = values.get(key)
        if type(n) is int and low <= n <= high:
            out[key] = n
    out["host"] = home_address(values.get("host"))
    return out


def atomic(path, content):
    parent = os.path.dirname(path)
    os.makedirs(parent, exist_ok=True)
    fd, tmp = tempfile.mkstemp(prefix=".aionapisy-", dir=parent)
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as handle:
            handle.write(content)
            handle.flush()
            os.fsync(handle.fileno())
        os.replace(tmp, path)
    finally:
        if os.path.exists(tmp):
            os.unlink(tmp)


class Settings:
    def __init__(self, root=ROOT):
        self.path = os.path.join(root, JSON_NAME)
        self.secret = os.path.join(root, KEY_NAME)
        try:
            with open(self.path, encoding="utf-8") as f:
                data = json.loads(f.read(131072))
        except (OSError, ValueError):
            data = {}
        if not isinstance(data, dict):
            data = {}
        self.base = validate(data.get("base"))
        profiles = data.get("channels")
        self.profiles = {}
        if isinstance(profiles, dict):
            for ident, values in profiles.items():
                if re.fullmatch(r"[a-f0-9]{32}", ident) and isinstance(values, dict):
                    clean = validate(values)
                    self.profiles[ident] = {k: clean[k] for k in LOCAL_FIELDS}

    @staticmethod
    def ident(ref):
        return hashlib.sha256(ref.encode("utf-8", "replace")).hexdigest()[:32]

    def channel(self, ref):
        result = dict(self.base)
        result.update(self.profiles.get(self.ident(ref), {}))
        return result

    def save(self, values, ref="", remember=False):
        clean = validate(values)
        ident = self.ident(ref)
        profiles = dict(self.profiles)
        base = dict(clean)
        if remember and ref:
            for name in LOCAL_FIELDS:
                base[name] = self.base[name]
            profiles[ident] = {n: clean[n] for n in LOCAL_FIELDS}
            if len(profiles) > 250:
                profiles.pop(next(key for key in profiles if key != ident))
        else:
            profiles.pop(ident, None)
        atomic(self.path, json.dumps({"base": base, "channels": profiles}, ensure_ascii=False))
        self.base, self.profiles = base, profiles

    def key(self):
        try:
            with open(self.secret, encoding="ascii") as f:
                value = f.read(256).strip()
            return value if GROQ_KEY.fullmatch(value) else ""
        except (OSError, ValueError):
            return ""

    def set_key(self, value):
        value = value.strip()
        if not GROQ_KEY.fullmatch(value):
            raise Problem("Nieprawidłowy klucz Groq. Oczekuję klucza zaczynającego się od gsk_.")
        atomic(self.secret, value + "\n")

    def forget_key(self):
        if os.path.exists(self.secret):
            os.unlink(self.secret)
