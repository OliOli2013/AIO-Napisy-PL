import http.client
import json
from pathlib import Path
import sys
import threading
import unittest
from unittest.mock import Mock, patch

import receiver
from AIONapisyPL.services import wav
from AIONapisyPL.configuration import validate
sys.path.insert(0, str(Path(__file__).resolve().parents[1]/"server"))
import aio_local


class ServerTests(unittest.TestCase):
    def setUp(self):
        self.engine = Mock()
        self.engine.health.return_value = {"ready": True, "languages": ["en", "pl"], "model": "base"}
        self.engine.translate.return_value = {"text": "Good morning", "translatedText": "Dzień dobry", "language": "en"}
        self.engine.speech.return_value = self.engine.translate.return_value
        self.server = aio_local.LocalServer(("127.0.0.1", 0), self.engine, [])
        self.worker = threading.Thread(target=self.server.serve_forever, daemon=True)
        self.worker.start()
        self.addCleanup(self.server.server_close)
        self.addCleanup(self.server.shutdown)

    def call(self, method, path, body=None, typ="application/json"):
        c = http.client.HTTPConnection("127.0.0.1", self.server.server_port, timeout=3)
        try:
            c.request(method, path, body=body, headers={"Content-Type": typ})
            r = c.getresponse()
            return r.status, json.loads(r.read())
        finally:
            c.close()

    def test_gateway(self):
        self.assertEqual(self.call("GET", "/health")[0], 200)
        status, reply = self.call("POST", "/v1/translate", b'{"text":"Good morning","source":"en"}')
        self.assertEqual((status, reply["translatedText"]), (200, "Dzień dobry"))
        self.engine.translate.assert_called_once_with("Good morning", "en")
        payload = wav(bytes(32000))
        self.assertEqual(self.call("POST", "/v1/speech?source=de", payload, "audio/wav")[0], 200)
        self.engine.speech.assert_called_once_with(payload, "de")

    def test_bad_requests(self):
        self.assertEqual(self.call("POST", "/v1/translate", b"[]")[0], 400)
        self.assertEqual(self.call("POST", "/v1/translate", b"x"*9000)[0], 400)
        self.assertEqual(self.call("POST", "/v1/speech", b"data", "text/plain")[0], 400)
        self.assertEqual(self.call("GET", "/other")[0], 404)
        self.engine.translate.assert_not_called()
        self.engine.speech.assert_not_called()

    def test_allowlist_and_busy(self):
        self.server.allowed.clear()
        self.assertEqual(self.call("GET", "/health")[0], 403)
        self.server.allowed.add("127.0.0.1")
        self.server.gate.acquire()
        try:
            self.assertEqual(self.call("POST", "/v1/translate", b'{"text":"Hello"}')[0], 429)
        finally:
            self.server.gate.release()

    def test_local_only_migration_and_audio(self):
        for provider in ("memory", "groq", "auto"):
            self.assertEqual(validate({"provider":provider})["provider"], "local")
        self.assertEqual(aio_local.private_ipv4("192.168.1.2"), "192.168.1.2")
        with self.assertRaises(ValueError):
            aio_local.private_ipv4("0.0.0.0")
        with self.assertRaises(aio_local.Invalid):
            aio_local.validate_wav(b"wrong")
        aio_local.validate_wav(wav(bytes(32000)))

    def test_engine_uses_recognized_language(self):
        engine = aio_local.Engine.__new__(aio_local.Engine)
        engine.whisper = Mock()
        engine.whisper.transcribe.return_value = ([Mock(text="Guten Morgen", no_speech_prob=.1)], Mock(language="de"))
        route = Mock()
        route.translate.return_value = "Dzień dobry"
        engine.routes = {"de": route, "pl": None}
        result = engine.speech(wav(bytes(32000)), "auto")
        self.assertEqual(result["language"], "de")
        self.assertEqual(result["translatedText"], "Dzień dobry")
        route.translate.assert_called_once_with("Guten Morgen")
