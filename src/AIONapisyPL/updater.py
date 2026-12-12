# -*- coding: utf-8 -*-
"""Only install the package for this plugin from its release manifest."""
import hashlib
import http.client
import io
import json
import os
import re
import ssl
import tempfile

from . import PACKAGE, REPO, VERSION
from .configuration import Problem

MAX_BYTES = 8 * 1024 * 1024
BASE = "/" + REPO + "/main/"
HOST = "raw.githubusercontent.com"


def version(value):
    if not isinstance(value, str) or not re.fullmatch(r"\d{1,4}\.\d{1,4}\.\d{1,4}", value):
        raise Problem("Nieprawidłowy numer wersji.")
    return tuple(int(v) for v in value.split("."))


def manager():
    for suffix, tool, flag in (("ipk", "opkg", "install"), ("deb", "dpkg", "-i")):
        for folder in ("/usr/bin", "/bin", "/usr/sbin"):
            path = os.path.join(folder, tool)
            if os.access(path, os.X_OK):
                return suffix, path, flag
    raise Problem("Brak OPKG lub DPKG. Użyj ręcznej instalacji.")


def fetch(path, limit):
    conn = http.client.HTTPSConnection(HOST, timeout=15, context=ssl.create_default_context())
    try:
        conn.request("GET", BASE+path, headers={"User-Agent": "AIONapisyPL/"+VERSION})
        reply = conn.getresponse()
        if reply.status != 200:
            raise Problem("GitHub nie zwrócił pliku (HTTP %d)." % reply.status)
        data = reply.read(limit+1)
        if not data or len(data) > limit:
            raise Problem("Nieprawidłowy rozmiar pobranego pliku.")
        return data
    finally:
        conn.close()


def check():
    data = json.loads(fetch("update.json", 32768).decode("utf-8"))
    if not isinstance(data, dict) or data.get("package") != PACKAGE:
        raise Problem("Niezgodny manifest aktualizacji.")
    remote = data.get("version")
    if version(remote) <= version(VERSION):
        return None
    ext, tool, flag = manager()
    filename = "%s_%s_all.%s" % (PACKAGE, remote, ext)
    sha = data.get("sha256_"+ext, "")
    if not isinstance(sha, str) or not re.fullmatch("[0-9a-f]{64}", sha):
        raise Problem("Brak poprawnej sumy SHA-256.")
    return dict(ext=ext, tool=tool, flag=flag, filename=filename, sha=sha,
                version=remote, notes=str(data.get("notes", ""))[:420])


def verify(blob, expected, digest):
    import tarfile
    if not blob.startswith(b"!<arch>\n") or len(blob) > MAX_BYTES or hashlib.sha256(blob).hexdigest() != digest:
        raise Problem("Pakiet uszkodzony lub niezgodny z sumą SHA-256.")
    offset, members = 8, {}
    while offset < len(blob):
        header = blob[offset:offset+60]
        if len(header) != 60 or header[58:] != bytes((96, 10)):
            raise Problem("Uszkodzony nagłówek archiwum.")
        name = header[:16].decode("ascii").strip().rstrip("/")
        length = int(header[48:58].strip())
        offset += 60
        if name in members or length < 1 or offset+length > len(blob):
            raise Problem("Niepoprawna struktura archiwum.")
        members[name] = blob[offset:offset+length]
        offset += length + length%2
    if (members.get("debian-binary") != b"2.0\n" or
            set(members) != {"debian-binary", "control.tar.gz", "data.tar.gz"} or
            len(members["control.tar.gz"]) > 65536):
        raise Problem("Niezgodny format paczki.")
    with tarfile.open(fileobj=io.BytesIO(members["control.tar.gz"]), mode="r|gz") as archive:
        entry = archive.next()
        if not entry or entry.name not in ("control", "./control") or not entry.isfile() or entry.size > 16384:
            raise Problem("Brak opisu pakietu.")
        text = archive.extractfile(entry).read(16384).decode("utf-8")
        if archive.next() is not None:
            raise Problem("Nieoczekiwany skrypt w pakiecie.")
    fields = dict(line.split(": ", 1) for line in text.splitlines() if ": " in line)
    if fields.get("Package") != PACKAGE or fields.get("Version") != expected or fields.get("Architecture") != "all":
        raise Problem("Niewłaściwa nazwa, wersja lub architektura paczki.")

    prefix = "usr/lib/enigma2/python/Plugins/Extensions/AIONapisyPL/"
    found = set()
    total = 0
    with tarfile.open(fileobj=io.BytesIO(members["data.tar.gz"]), mode="r|gz") as archive:
        for entry in archive:
            if entry.isdir() and prefix.startswith(entry.name.rstrip("/")+"/"):
                continue
            path = entry.name
            total += entry.size
            if (not entry.isfile() or path in found or total > MAX_BYTES or len(found) >= 128
                    or not path.startswith(prefix)
                    or not re.fullmatch(r"[a-zA-Z0-9_]+[.]py|plugin[.]png", path[len(prefix):])):
                raise Problem("Aktualizacja zawiera nieoczekiwany plik.")
            found.add(path)
    if not {prefix+"plugin.py", prefix+"__init__.py", prefix+"plugin.png"}.issubset(found):
        raise Problem("Pakiet nie zawiera całej wtyczki.")


def download(info):
    blob = fetch("packages/"+info["filename"], MAX_BYTES)
    verify(blob, info["version"], info["sha"])
    handle = tempfile.NamedTemporaryFile(prefix="aionapisy-", suffix="."+info["ext"], dir="/tmp", delete=False)
    try:
        with handle:
            handle.write(blob)
        return handle.name
    except Exception:
        remove(handle.name)
        raise


def remove(path):
    if path and re.fullmatch(r"/tmp/aionapisy-[A-Za-z0-9_-]+\.(ipk|deb)", path):
        try:
            os.unlink(path)
        except OSError:
            pass
