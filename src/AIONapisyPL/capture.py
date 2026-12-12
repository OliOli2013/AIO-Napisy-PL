# -*- coding: utf-8 -*-
"""CPU-light audio segmentation and text track reading. Never decode video."""
import os
import re
import select
import struct
import subprocess
import time

from .configuration import Problem
from .services import clean

FRAME = 3200  # 100 ms of 16-kHz mono s16le


def energy(frame):
    # Sample every tenth point. No audioop dependency on Python 3.13+.
    values = struct.unpack_from("<" + "h18x"*160, frame)
    return sum(abs(val) for val in values) // 160


class AudioChunks:
    def __init__(self, pace, online):
        self.low, self.high = {"fast": (15, 23), "balanced": (30, 45), "long": (48, 65)}[pace]
        if online:
            # Leave room below the 20 requests/minute Whisper limit.
            self.low = max(31, self.low)
            self.high = max(33, self.high)
        self.pending = bytearray()
        self.sound = bytearray()
        self.active = self.quiet = 0

    def feed(self, data):
        self.pending.extend(data)
        while len(self.pending) >= FRAME:
            frame = self.pending[:FRAME]
            del self.pending[:FRAME]
            self.sound.extend(frame)
            if energy(frame) > 85:
                self.active += 1
                self.quiet = 0
            else:
                self.quiet += 1
            count = len(self.sound) // FRAME
            if count >= self.high or (count >= self.low and self.quiet >= 2):
                packet = bytes(self.sound) if self.active >= 2 else b""
                # Preserve a short boundary when a sentence has not ended.
                carry = self.sound[-2*FRAME:] if not self.quiet else b""
                self.sound = bytearray(carry)
                self.active = self.quiet = 0
                if packet:
                    yield packet
            elif not self.active and count > 3:
                del self.sound[:-2*FRAME]


class TextChunks:
    def __init__(self):
        self.lines = b""

    def feed(self, data):
        self.lines = (self.lines + data).replace(b"\r\n", b"\n")
        while b"\n\n" in self.lines:
            block, self.lines = self.lines.split(b"\n\n", 1)
            lines = block.decode("utf-8-sig", "replace").splitlines()
            for i, line in enumerate(lines):
                if re.match(r"\d+:\d\d:\d\d[.,]\d+ -->", line):
                    text = clean(" ".join(lines[i+1:]))
                    if text:
                        yield text
                    break
        if len(self.lines) > 32768:
            raise Problem("Nieprawidłowy format napisów. Wybierz Mowa z kanału.")


def command(plan):
    args = [plan["ffmpeg"], "-nostdin", "-hide_banner", "-loglevel", "error",
            "-protocol_whitelist", "http,https,tcp,tls,crypto", "-rw_timeout", "8000000",
            "-probesize", "2500000", "-analyzeduration", "1300000"]
    if plan["direct"]:
        args += ["-re"]
    args += ["-i", plan["input"], "-map", plan["map"], "-vn", "-dn"]
    if plan["source"] == "audio":
        args += ["-sn", "-ac", "1", "-ar", "16000", "-c:a", "pcm_s16le", "-f", "s16le"]
    else:
        args += ["-an", "-c:s", "srt", "-f", "srt"]
    return args + ["-flush_packets", "1", "pipe:1"]


def read_media(plan, stop):
    audio = plan["source"] == "audio"
    parser = AudioChunks(plan["pace"], plan["provider"] == "groq") if audio else TextChunks()
    # Do not log FFmpeg command lines or stderr (IPTV URLs can contain credentials).
    try:
        proc = subprocess.Popen(command(plan), stdin=subprocess.DEVNULL, stdout=subprocess.PIPE,
                                stderr=subprocess.DEVNULL, close_fds=True, bufsize=0)
    except OSError:
        raise Problem("Nie można uruchomić FFmpeg. Sprawdź instalację.")
    try:
        last = time.monotonic()
        received = False
        while not stop.is_set():
            ready = select.select([proc.stdout], [], [], 0.20)[0]
            if not ready:
                if audio and time.monotonic()-last > 15:
                    raise Problem("Brak danych audio. Sprawdź źródło i lokalny streaming.", 4)
                continue
            block = os.read(proc.stdout.fileno(), 16384)
            if not block:
                if stop.is_set():
                    return
                if not received:
                    if audio:
                        raise Problem("FFmpeg nie uzyskał dźwięku. Sprawdź port, ścieżkę i dostęp do kanału.")
                    raise Problem("Brak napisów tekstowych. Zmień ścieżkę lub wybierz tryb mowy.")
                raise Problem("Przerwano strumień TV.", 3)
            last = time.monotonic()
            received = True
            for item in parser.feed(block):
                if stop.is_set():
                    return
                yield item
    finally:
        if proc.poll() is None:
            try:
                proc.terminate()
                proc.wait(timeout=1)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.wait()
            except OSError:
                pass
        proc.stdout.close()
