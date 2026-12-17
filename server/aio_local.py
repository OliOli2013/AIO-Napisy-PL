#!/usr/bin/env python3
"""AIO Local: limited, LAN-only Polish subtitle inference; no external API calls."""
import argparse
import io
import ipaddress
import json
import os
from pathlib import Path
import threading
import wave
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from urllib.parse import parse_qs, urlsplit

MAX_WAV = 320000
MAX_TEXT = 8192
LANGS = frozenset("en de fr it es pt nl cs sk uk ru tr sv no da fi hu ro el hr bg ar ja zh ko pl".split())
LAN = tuple(ipaddress.ip_network(s) for s in ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16", "127.0.0.0/8"))


def private_ipv4(value):
    addr = ipaddress.IPv4Address(value)
    if not any(addr in net for net in LAN):
        raise ValueError("Use a private IPv4 address, not a public interface.")
    return str(addr)


class Invalid(ValueError):
    pass


def source_lang(value):
    if not isinstance(value, str) or value not in LANGS | {"auto"}:
        raise Invalid("Unsupported source language")
    return value


def validate_wav(body):
    try:
        with wave.open(io.BytesIO(body), "rb") as f:
            if (f.getnchannels(), f.getsampwidth(), f.getframerate(), f.getcomptype()) != (1, 2, 16000, "NONE"):
                raise Invalid("WAV must be mono PCM16 16 kHz")
            frames = f.getnframes()
            if not 0 < frames <= 150000 or len(f.readframes(frames)) != frames * 2:
                raise Invalid("Invalid WAV length")
    except (wave.Error, EOFError):
        raise Invalid("Invalid WAV")


def prepare(root, model, languages):
    from faster_whisper.utils import download_model
    os.environ["ARGOS_MODEL_PROVIDER"] = "OPENNMT"
    from argostranslate import package
    root.mkdir(parents=True, exist_ok=True)
    download_model(model, output_dir=str(root / model))
    package.update_package_index()
    available = {(p.from_code, p.to_code): p for p in package.get_available_packages()}
    installed = {(p.from_code, p.to_code) for p in package.get_installed_packages()}
    def install(pair):
        if pair in installed:
            return True
        if pair not in available:
            return False
        package.install_from_path(available[pair].download())
        installed.add(pair)
        return True
    install(("en", "pl"))
    for lang in languages:
        if lang == "pl":
            continue
        if not install((lang, "pl")) and not (install((lang, "en")) and install(("en", "pl"))):
            print("No translation model for:", lang)
    print("Models prepared. Inference now runs locally.")


class Engine:
    def __init__(self, path, threads):
        # Offline guards apply to the model loaders, even if a model is missing.
        os.environ["HF_HUB_OFFLINE"] = "1"
        os.environ["TRANSFORMERS_OFFLINE"] = "1"
        os.environ["ARGOS_MODEL_PROVIDER"] = "OPENNMT"
        os.environ["ARGOS_CHUNK_TYPE"] = "NONE"
        os.environ["ARGOS_DEVICE_TYPE"] = "cpu"
        os.environ["ARGOS_INTRA_THREADS"] = str(threads)
        os.environ["ARGOS_INTER_THREADS"] = "1"
        from faster_whisper import WhisperModel
        from argostranslate import translate
        from langdetect import detect, DetectorFactory
        DetectorFactory.seed = 0
        self.detect = detect
        self.whisper = WhisperModel(str(path), device="cpu", compute_type="int8",
                                    cpu_threads=threads, local_files_only=True)
        self.model = path.name
        self.langs = {l.code: l for l in translate.get_installed_languages()}
        self.routes = {"pl": None}
        target = self.langs.get("pl")
        if not target:
            raise RuntimeError("No Polish translation model. Run --prepare first.")
        for code, language in self.langs.items():
            if code not in LANGS or code == "pl":
                continue
            try:
                route = language.get_translation(target)
                if route:
                    self.routes[code] = route
            except (ValueError, KeyError):
                continue
        if len(self.routes) <= 1:
            raise RuntimeError("No usable translation model. Run --prepare first.")

    def health(self):
        return {"ready": True, "model": self.model, "languages": sorted(self.routes), "api": 1}

    def translate(self, text, lang):
        if not isinstance(text, str) or not text.strip() or len(text) > 1024:
            raise Invalid("Invalid subtitle text")
        lang = source_lang(lang)
        if lang == "auto":
            try:
                lang = self.detect(text)
            except Exception:
                raise Invalid("Select the source language manually")
            lang = {"zh-cn": "zh", "zh-tw": "zh"}.get(lang, lang)
        if lang not in self.routes:
            raise Invalid("No model for source language; install it with --prepare")
        result = text if lang == "pl" else self.routes[lang].translate(text)
        return {"text": text, "translatedText": result, "language": lang}

    def speech(self, body, lang):
        validate_wav(body)
        lang = source_lang(lang)
        segments, info = self.whisper.transcribe(io.BytesIO(body), language=None if lang == "auto" else lang,
                                                beam_size=1, vad_filter=True,
                                                condition_on_previous_text=False)
        text = " ".join(s.text.strip() for s in segments if s.no_speech_prob < .8).strip()[:1024]
        if not text:
            return {"text": "", "translatedText": "", "language": info.language}
        return self.translate(text, info.language if lang == "auto" else lang)


class Handler(BaseHTTPRequestHandler):
    def setup(self):
        super().setup()
        self.connection.settimeout(12)

    def log_message(self, *_):
        pass  # No channel, dialogue, IP or audio logs.

    def reply(self, status, value):
        raw = json.dumps(value, ensure_ascii=False).encode()
        self.send_response(status)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Content-Length", str(len(raw)))
        self.send_header("Cache-Control", "no-store")
        self.send_header("Connection", "close")
        self.end_headers()
        self.wfile.write(raw)
        self.close_connection = True

    def allowed(self):
        return self.client_address[0] in self.server.allowed

    def do_GET(self):
        if not self.allowed():
            return self.reply(403, {"error": "Client not allowed"})
        if self.path != "/health":
            return self.reply(404, {"error": "Not found"})
        return self.reply(200, self.server.engine.health())

    def do_POST(self):
        if not self.allowed():
            return self.reply(403, {"error": "Client not allowed"})
        path = urlsplit(self.path)
        if path.path not in ("/v1/speech", "/v1/translate"):
            return self.reply(404, {"error": "Not found"})
        is_audio = path.path == "/v1/speech"
        try:
            n = int(self.headers.get("Content-Length", "0"))
            if not 0 < n <= (MAX_WAV if is_audio else MAX_TEXT):
                raise Invalid("Invalid request length")
            expected = "audio/wav" if is_audio else "application/json"
            if self.headers.get_content_type() != expected or self.headers.get("Transfer-Encoding"):
                raise Invalid("Invalid content type")
            if not self.server.gate.acquire(blocking=False):
                return self.reply(429, {"error": "Inference busy; try again"})
            try:
                body = self.rfile.read(n)
                if len(body) != n:
                    raise Invalid("Incomplete request")
                if is_audio:
                    params = parse_qs(path.query)
                    result = self.server.engine.speech(body, params.get("source", ["auto"])[0])
                else:
                    value = json.loads(body)
                    if not isinstance(value, dict):
                        raise Invalid("Invalid request")
                    result = self.server.engine.translate(value.get("text"), value.get("source", "auto"))
                return self.reply(200, result)
            finally:
                self.server.gate.release()
        except (Invalid, ValueError, UnicodeError) as e:
            return self.reply(400, {"error": str(e)[:160]})
        except (OSError, TimeoutError):
            self.close_connection = True
        except Exception:
            return self.reply(503, {"error": "Local inference failed; check model installation"})


class LocalServer(ThreadingHTTPServer):
    daemon_threads = True
    def __init__(self, address, engine, allowed):
        self.engine, self.allowed = engine, set(allowed) | {"127.0.0.1"}
        self.gate = threading.BoundedSemaphore(1)
        self.connections = threading.BoundedSemaphore(8)
        super().__init__(address, Handler)

    def process_request(self, request, client_address):
        if not self.connections.acquire(blocking=False):
            self.shutdown_request(request)
            return
        try:
            super().process_request(request, client_address)
        except Exception:
            self.connections.release()
            raise

    def process_request_thread(self, request, client_address):
        try:
            super().process_request_thread(request, client_address)
        finally:
            self.connections.release()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--prepare", action="store_true", help="Download models once; needs Internet")
    parser.add_argument("--models", type=Path, default=Path.home()/".aio-napisy-pl"/"models")
    parser.add_argument("--model", choices=("tiny", "base", "small", "medium"), default="base")
    parser.add_argument("--languages", default="en,de,fr,it,es,uk,ru,cs,sk")
    parser.add_argument("--bind", default="127.0.0.1", type=private_ipv4)
    parser.add_argument("--allow-client", action="append", default=[], type=private_ipv4)
    parser.add_argument("--threads", type=int, default=min(4, os.cpu_count() or 2))
    args = parser.parse_args()
    if args.prepare:
        languages = [source_lang(l.strip()) for l in args.languages.split(",")]
        if "auto" in languages:
            parser.error("--languages requires explicit codes")
        prepare(args.models, args.model, languages)
        return
    if args.bind != "127.0.0.1" and not args.allow_client:
        parser.error("LAN bind needs at least one --allow-client TUNER_IP")
    if not 1 <= args.threads <= 64:
        parser.error("--threads must be 1..64")
    model_path = args.models / args.model
    if not model_path.is_dir():
        parser.error("Missing speech model; run --prepare first.")
    engine = Engine(model_path, args.threads)
    print("AIO Local ready: http://%s:8765/health; languages: %s" % (args.bind, ", ".join(engine.routes)), flush=True)
    with LocalServer((args.bind, 8765), engine, args.allow_client) as server:
        server.serve_forever()


if __name__ == "__main__":
    main()
