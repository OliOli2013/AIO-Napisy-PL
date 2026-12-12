#!/usr/bin/env python3
"""Compare installed paths, bytes, metadata and updater downloads to the sources."""
import ast
import hashlib
import json
from pathlib import Path
import subprocess
import sys
import tempfile
from unittest.mock import patch

from build import BASE, FILENAME, PACKAGE, ROOT, VERSION, files
from AIONapisyPL import updater


def check(dest, manifest):
    expected = dict(files())
    metadata = json.loads(manifest.read_text(encoding="utf-8"))
    assert metadata["package"] == PACKAGE and metadata["version"] == VERSION
    for name, data in expected.items():
        if name.endswith(".py"):
            ast.parse(data.decode(), filename=name, feature_version=(3, 6))
    subprocess.run(["sha256sum", "--check", "SHA256SUMS"], check=True, cwd=dest)
    for ext in ("ipk", "deb"):
        path = dest/(FILENAME+"."+ext)
        digest = metadata["sha256_"+ext]
        assert metadata[ext] == BASE+path.name
        assert hashlib.sha256(path.read_bytes()).hexdigest() == digest
        updater.verify(path.read_bytes(), VERSION, digest)
        members = subprocess.check_output(["ar", "t", str(path)]).decode().splitlines()
        assert members == ["debian-binary", "control.tar.gz", "data.tar.gz"]
        with tempfile.TemporaryDirectory() as tmp:
            subprocess.run(["dpkg-deb", "-x", str(path), tmp], check=True)
            actual = {str(f.relative_to(tmp)): f.read_bytes() for f in Path(tmp).rglob("*") if f.is_file()}
            assert actual == expected, "Unexpected install contents or stale source"
        def fetch(name, limit):
            if name == "update.json":
                return manifest.read_bytes()
            assert name == "packages/"+path.name
            return path.read_bytes()
        with patch.object(updater, "fetch", fetch), patch.object(updater, "manager", return_value=(ext, "/bin/unused", "")):
            assert updater.check() is None
            with patch.object(updater, "VERSION", "0.9.0"):
                info = updater.check()
                assert info["version"] == VERSION and info["sha"] == digest
                tmpfile = updater.download(info)
                try:
                    assert Path(tmpfile).read_bytes() == path.read_bytes()
                finally:
                    updater.remove(tmpfile)
                assert not Path(tmpfile).exists()
        print("OK", ext, len(actual), "files, verified extraction and simulated update")


if __name__ == "__main__":
    if "--published" in sys.argv:
        check(ROOT/"packages", ROOT/"update.json")
    else:
        check(ROOT/"build", ROOT/"build/update.json")
