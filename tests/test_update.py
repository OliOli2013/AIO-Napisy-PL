import hashlib
import json
from pathlib import Path
import sys
import unittest
from unittest.mock import patch

import receiver
from AIONapisyPL import PACKAGE, VERSION, plugin, updater
from AIONapisyPL.configuration import Problem

sys.path.insert(0, str(receiver.ROOT/"tools"))
from build import archive, files, member


def sample_package(extra=None, control_extra=None):
    control = [("control", ("Package: %s\nVersion: %s\nArchitecture: all\n" % (PACKAGE, VERSION)).encode())]
    return (b"!<arch>\n" + member("debian-binary", b"2.0\n") +
            member("control.tar.gz", archive(control+(control_extra or []))) +
            member("data.tar.gz", archive(list(files())+(extra or []))))


class Updates(unittest.TestCase):
    def test_manifest(self):
        for version in ["1", "1.1", "v2.0.0", "1.2.3/evil", 5]:
            with self.assertRaises(Problem):
                updater.version(version)
        self.assertGreater(updater.version("1.10.0"), updater.version("1.9.9"))
        with patch.object(updater, "fetch", return_value=json.dumps({"package": "another"}).encode()):
            with self.assertRaises(Problem):
                updater.check()

    def test_sha_and_version(self):
        blob = sample_package()
        digest = hashlib.sha256(blob).hexdigest()
        updater.verify(blob, VERSION, digest)
        with self.assertRaisesRegex(Problem, "SHA-256"):
            updater.verify(blob[:-1], VERSION, digest)
        with self.assertRaisesRegex(Problem, "wersja"):
            updater.verify(blob, "9.0.0", digest)

    def test_unrelated_data_is_rejected(self):
        blob = sample_package(extra=[("etc/enigma2/aionapisypl.key", b"invalid")])
        with self.assertRaisesRegex(Problem, "nieoczekiwany"):
            updater.verify(blob, VERSION, hashlib.sha256(blob).hexdigest())

    def test_control_scripts_rejected(self):
        blob = sample_package(control_extra=[("postinst", b"example")])
        with self.assertRaisesRegex(Problem, "skrypt"):
            updater.verify(blob, VERSION, hashlib.sha256(blob).hexdigest())

    def test_failed_install_cleanup(self):
        info = {"tool": "/bin/unused", "flag": "-i", "version": VERSION}
        with patch.object(updater, "download", return_value="/tmp/test.ipk"), \
                patch.object(updater, "remove") as remove, patch.object(plugin.subprocess, "call", return_value=1):
            with self.assertRaisesRegex(Problem, "kod 1"):
                plugin.install(info)
            remove.assert_called_once_with("/tmp/test.ipk")
