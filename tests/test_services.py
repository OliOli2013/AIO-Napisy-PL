import io
import json
import queue
import threading
import time
import unittest
import wave
from unittest.mock import Mock, patch
from urllib.parse import parse_qs, urlsplit

import receiver
from AIONapisyPL import engine, services
from AIONapisyPL.configuration import Problem


class Translators(unittest.TestCase):
    def test_speech_to_polish(self):
        net = Mock()
        net.request.side_effect = [dict(text="Hello there!"), {"choices": [{"message": {"content": "Cześć!"}}]}]
        client = services.Services("groq", "en", "key", transport=net)
        sound = bytes(105600)
        with wave.open(io.BytesIO(services.wav(sound))) as f:
            self.assertEqual((f.getframerate(), f.getnchannels(), f.getsampwidth(), f.getnframes()), (16000, 1, 2, 52800))
        text = client.recognize(sound)
        self.assertEqual(client.translate(text), "Cześć!")
        self.assertEqual(client.translate(text), "Cześć!")
        self.assertEqual(net.request.call_count, 2)
        stt, chat = net.request.call_args_list
        self.assertEqual(stt[0][0:2], (services.CLOUD, "/openai/v1/audio/transcriptions"))
        self.assertIn(b"whisper-large-v3-turbo", stt[0][2])
        self.assertIn(services.wav(sound), stt[0][2])
        self.assertEqual(chat[1]["key"], "key")
        args = json.loads(chat[0][2])
        self.assertEqual(args["messages"][1]["content"], "Hello there!")
        self.assertIn("Polish", args["messages"][0]["content"])

    def test_silence(self):
        net = Mock()
        net.request.return_value = {"text": "words", "segments": [{"no_speech_prob": .95}]}
        self.assertFalse(services.Services("groq", "auto", transport=net).recognize(bytes(2048)))

    def test_private_host(self):
        net = Mock()
        net.request.side_effect = [{"text": "Good morning!"}, {"translatedText": "Dzień dobry!"}]
        client = services.Services("home", "en", "unused", "192.168.10.11", net)
        self.assertEqual(client.translate(client.recognize(bytes(300))), "Dzień dobry!")
        self.assertEqual([call[1]["port"] for call in net.request.call_args_list], [8080, 5000])
        self.assertNotIn("unused", str(net.request.call_args_list))
        self.assertEqual(json.loads(net.request.call_args[0][2])["target"], "pl")

    def test_memory_limits(self):
        net = Mock()
        net.request.return_value = {"responseData": {"translatedText": "Dzień&nbsp;dobry!"}, "responseStatus": 200}
        client = services.Services("memory", "de", "ignored", transport=net)
        self.assertEqual(client.translate("<i>Schön</i>"), "Dzień dobry!")
        self.assertEqual(net.request.call_args[0][0], services.MEMORY)
        query = parse_qs(urlsplit(net.request.call_args[0][1]).query)
        self.assertEqual(query, {"langpair": ["de|pl"], "q": ["Schön"]})
        self.assertNotIn("ignored", str(net.request.call_args))
        net.request.return_value = {"quotaFinished": True}
        with self.assertRaisesRegex(Problem, "Limit"):
            client.translate("Guten Morgen")
        pieces = list(services.fragments("好"*600))
        self.assertTrue(all(len(item.encode()) <= 480 for item in pieces))
        self.assertEqual("".join(pieces), "好"*600)

    def test_invalid_destinations_and_rate_limit(self):
        transport = services.Transport()
        for host, port in [(services.MEMORY, None), ("10.0.0.1", 5000), ("elsewhere.invalid", None)]:
            with self.assertRaises(Problem):
                transport.request(host, "/", key="private", port=port)
        with self.assertRaises(Problem):
            transport.request("8.8.8.8", "/", port=5000)
        for status, retry in [(401, 0), (429, 13), (500, 5), (302, 0)]:
            with self.assertRaises(Problem) as issue:
                services._error(status, "12")
            self.assertEqual(issue.exception.retry, retry)

    def test_tls_and_bad_responses(self):
        with patch.object(services.http.client, "HTTPSConnection") as https:
            response = https.return_value.getresponse.return_value
            response.status = 200
            response.read.return_value = b"invalid"
            with self.assertRaisesRegex(Problem, "odpowiedzi"):
                services.Transport().request(services.CLOUD, "/", key="private")
            self.assertTrue(https.call_args[1]["context"].check_hostname)
            https.return_value.close.assert_called_once()

    def test_filter(self):
        self.assertEqual(services.clean("{\\i1}<b>Hello</b>\u202e &amp; you\n"), "Hello & you")


class Live(unittest.TestCase):
    def test_queue_prefers_fresh_content(self):
        q = queue.Queue(2)
        engine.offer(q, "old")
        engine.offer(q, "mid")
        self.assertFalse(engine.offer(q, "new"))
        self.assertEqual([q.get_nowait(), q.get_nowait()], ["mid", "new"])

    def test_rollup(self):
        self.assertEqual(engine.remove_overlap("Once upon a time", "a time there was"), "there was")

    def test_pipeline(self):
        def read(plan, stop):
            yield "Hello"
            yield "Hello"
            stop.wait(1)

        net = Mock()
        net.translate.return_value = "Cześć"
        p = engine.Pipeline({"source": "ttx"}, reader=read, services=net)
        p.start()
        self.assertEqual(p.events.get(timeout=2)[2:], ("Hello", "Cześć"))
        p.stop()
        for task in p.workers:
            task.join(2)
            self.assertFalse(task.is_alive())
        self.assertEqual(p.stats["translated"], 1)
        net.close.assert_called_once()

    def test_cancel_during_stt(self):
        fired = threading.Event()
        wake = threading.Event()
        net = Mock()
        def recognize(sound):
            fired.set()
            wake.wait(2)
            return "Stop"
        net.recognize.side_effect = recognize
        p = engine.Pipeline({"source": "audio"}, reader=lambda plan, stop: [b"pcm"], services=net)
        p.start()
        self.assertTrue(fired.wait(1))
        p.stop()
        wake.set()
        for task in p.workers:
            task.join(2)
        net.translate.assert_not_called()
        self.assertTrue(p.events.empty())

    def test_fail_closed(self):
        net = Mock()
        net.translate.side_effect = Problem("Wyczerpano limit")
        p = engine.Pipeline({"source": "text"}, reader=lambda plan, stop: ["Test"], services=net)
        p.start()
        self.assertTrue(p.stop_event.wait(2))
        self.assertIn("limit", p.reason)
