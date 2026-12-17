#!/usr/bin/env python3
"""Build a pair of AIO Napisy PL installers from the same Python source."""
import argparse
import gzip
import hashlib
import io
import json
from pathlib import Path
import sys
import tarfile

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
from AIONapisyPL import AUTHOR, NAME, PACKAGE, REPO, VERSION

PLUGIN = ROOT/"src/AIONapisyPL"
PREFIX = "usr/lib/enigma2/python/Plugins/Extensions/AIONapisyPL"
BASE = "https://raw.githubusercontent.com/%s/main/packages/" % REPO
FILENAME = "%s_%s_all" % (PACKAGE, VERSION)
NOTES = ("Polskie napisy na żywo z teletekstu DVB, ścieżek tekstowych i mowy. "
         "AIO Local: rozpoznawanie i tłumaczenie w LAN bez kluczy i limitów.")


def files():
    for path in sorted(list(PLUGIN.glob("*.py"))+[PLUGIN/"plugin.png"]):
        if not path.is_file() or path.is_symlink():
            raise ValueError("Invalid source file %s" % path.name)
        yield PREFIX+"/"+path.name, path.read_bytes()


def archive(entries):
    buf = io.BytesIO()
    with gzip.GzipFile(fileobj=buf, mode="wb", mtime=0, compresslevel=9) as gz:
        with tarfile.open(fileobj=gz, mode="w", format=tarfile.GNU_FORMAT) as tar:
            dirs = set()
            for name, data in entries:
                for parent in reversed(Path(name).parents):
                    if str(parent) != "." and str(parent) not in dirs:
                        dirs.add(str(parent))
                        entry = tarfile.TarInfo(str(parent)+"/")
                        entry.mode = 0o755
                        entry.type = tarfile.DIRTYPE
                        entry.uname = entry.gname = "root"
                        tar.addfile(entry)
                entry = tarfile.TarInfo(name)
                entry.mode = 0o644
                entry.size = len(data)
                entry.uname = entry.gname = "root"
                tar.addfile(entry, io.BytesIO(data))
    return buf.getvalue()


def member(name, data):
    header = ("%-16s%-12s%-6s%-6s%-8s%-10s" % (name+"/", 0, 0, 0, "100644", len(data))).encode("ascii")
    return header + bytes([96, 10]) + data + (b"\n" if len(data) % 2 else b"")


def build(dest, manifest):
    dest.mkdir(exist_ok=True, parents=True)
    data = list(files())
    metadata = dict(package=PACKAGE, name=NAME, version=VERSION, notes=NOTES,
                    project="https://github.com/"+REPO)
    checks = []
    for ext in ("ipk", "deb"):
        dependency = "python3-core" if ext == "ipk" else "python3"
        control = (
            "Package: %s\nVersion: %s\nArchitecture: all\n" % (PACKAGE, VERSION)
            + "Maintainer: %s <aio-iptv@wp.pl>\n" % AUTHOR
            + "Section: base\nPriority: optional\nDepends: enigma2, %s\n" % dependency
            + "Suggests: ffmpeg, ca-certificates\n"
            + "Installed-Size: %d\n" % sum((len(content)+1023)//1024 for _, content in data)
            + "Homepage: https://github.com/%s\n" % REPO
            + "Description: Polskie napisy na żywo dla Enigma2 z Pythonem 3\n"
            + " Tłumaczenie teletekstu, tekstu i mowy na język polski.\n"
        ).encode()
        package = (b"!<arch>\n" + member("debian-binary", b"2.0\n") +
                   member("control.tar.gz", archive([("control", control)])) +
                   member("data.tar.gz", archive(data)))
        path = dest/(FILENAME+"."+ext)
        path.write_bytes(package)
        digest = hashlib.sha256(package).hexdigest()
        metadata["sha256_"+ext] = digest
        metadata[ext] = BASE+path.name
        checks.append("%s  %s\n" % (digest, path.name))
        print(path.name, len(package), digest)
    (dest/"SHA256SUMS").write_text("".join(checks), encoding="ascii")
    manifest.write_text(json.dumps(metadata, ensure_ascii=False, indent=2)+"\n", encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--publish", action="store_true", help="Update the checked-in packages and manifest")
    args = parser.parse_args()
    if args.publish:
        build(ROOT/"packages", ROOT/"update.json")
    else:
        build(ROOT/"build", ROOT/"build/update.json")
