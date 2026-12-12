import functools
import http.server
import shutil
import struct
import subprocess
import threading
import unittest
from contextlib import contextmanager, closing

import receiver
from AIONapisyPL import capture, teletext
from AIONapisyPL.configuration import Problem


def reverse(val):
    return int(format(val, "08b")[::-1], 2)


def ham(val):
    words = bytes.fromhex("15 02 49 5e 64 73 38 2f d0 c7 8c 9b a1 b6 fd ea")
    return reverse(words[val])


def page_packet(lines, counter=0, pid=103):
    def unit(row, data):
        address = row << 3  # magazine 8
        return bytes([3, 44, 0, 0xe4, ham(address & 15), ham(address >> 4)]) + data

    header = unit(0, bytes([ham(8), ham(8)] + [ham(0)]*38))
    units = [header]
    for index, line in enumerate(lines):
        data = bytes(reverse(c | (128 if bin(c).count("1") % 2 == 0 else 0))
                     for c in line.encode("ascii").ljust(40))
        units.append(unit(20+index, data))
    payload = b"\x10"+b"".join(units)+header
    packet = b"\0\0\1\xbd"+struct.pack(">H", len(payload)+3)+b"\x80\0\0"+payload
    out = b""
    for i in range(0, len(packet), 184):
        ts = bytes([0x47, 0x40 if not i else 0, pid, 0x10 | (counter % 16)])
        out += ts + packet[i:i+184].ljust(184, b"\xff")
        counter += 1
    return out


@contextmanager
def serve(payload, status=200):
    class Source(http.server.BaseHTTPRequestHandler):
        def do_GET(self):
            self.send_response(status)
            self.send_header("Content-Length", str(len(payload)))
            self.end_headers()
            self.wfile.write(payload)

        def log_message(self, *args):
            pass

    with http.server.HTTPServer(("127.0.0.1", 0), Source) as server:
        worker = threading.Thread(target=functools.partial(server.serve_forever, poll_interval=0.03), daemon=True)
        worker.start()
        try:
            yield server.server_port
        finally:
            server.shutdown()
            worker.join(1)


class Teletext(unittest.TestCase):
    def test_fragmented_transport_and_national_characters(self):
        data = b"bad" + page_packet(["Guten Tag,", "sch|ne Welt!"], counter=15)
        reader = teletext.TransportStream(103, 888, "de")
        result = []
        for i in range(0, len(data), 13):
            result.extend(reader.feed(data[i:i+13], 1))
        self.assertEqual(result, ["Guten Tag, schöne Welt!"])

    def test_wrong_pid_page_and_repeats(self):
        data = page_packet(["Welcome"])
        for pid, page in [(100, 888), (103, 889)]:
            self.assertFalse(list(teletext.TransportStream(pid, page, "en").feed(data, 3)))
        parser = teletext.TransportStream(103, 888, "en")
        self.assertEqual(list(parser.feed(data+data+page_packet(["Welcome"], 1), 2)), ["Welcome"])

    def test_real_http(self):
        with serve(page_packet(["Das ist ein Test."])) as port:
            plan = dict(port=port, path="/"+receiver.DVB, pid=103, page=888, language="de")
            with closing(teletext.read_teletext(plan, threading.Event())) as stream:
                self.assertEqual(next(stream), "Das ist ein Test.")

    def test_denied_access(self):
        with serve(b"", 401) as port:
            plan = dict(port=port, path="/"+receiver.DVB, pid=103, page=888, language="de")
            with self.assertRaisesRegex(Problem, "autoryzacji"):
                next(teletext.read_teletext(plan, threading.Event()))


class Chunks(unittest.TestCase):
    def test_ignore_silence_and_chunk_lengths(self):
        quiet = bytes(capture.FRAME)
        speech = b"\x00\x04" * (capture.FRAME//2)
        for online, frames in [(False, 23), (True, 33)]:
            parser = capture.AudioChunks("fast", online)
            self.assertEqual(list(parser.feed(quiet*90)), [])
            self.assertEqual(len(next(parser.feed(speech*frames))), capture.FRAME*frames)

    def test_break_at_quiet_boundary(self):
        sound = b"\x00\x04" * (capture.FRAME//2)
        parser = capture.AudioChunks("fast", False)
        self.assertEqual(list(parser.feed(sound*14)), [])
        self.assertEqual(len(next(parser.feed(bytes(capture.FRAME*2)))), capture.FRAME*16)

    def test_split_srt(self):
        parser = capture.TextChunks()
        sample = "1\r\n00:00:01,040 --> 00:00:03,510\r\n<i>Frühling</i>\r\nim Park\r\n\r\n".encode()
        self.assertEqual([x for b in sample for x in parser.feed(bytes([b]))], ["Frühling im Park"])


@unittest.skipUnless(shutil.which("ffmpeg"), "Brak FFmpeg")
class Integration(unittest.TestCase):
    def get(self, payload, source, selector, direct):
        with serve(payload) as port:
            plan = dict(source=source, pace="fast", provider="groq", ffmpeg=shutil.which("ffmpeg"),
                        input="http://127.0.0.1:%s/stream" % port, direct=direct, map=selector)
            with closing(capture.read_media(plan, threading.Event())) as stream:
                return next(stream)

    def test_local_dvb_audio_to_pcm(self):
        ts = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "lavfi", "-i",
                                      "sine=frequency=440:sample_rate=48000:duration=4", "-c:a", "mp2",
                                      "-b:a", "128k", "-f", "mpegts", "pipe:1"], timeout=8)
        pcm = self.get(ts, "audio", "0:i:256", False)
        self.assertEqual(len(pcm), 33*capture.FRAME)
        self.assertGreater(capture.energy(pcm), 200)

    def test_iptv_matroska_to_text(self):
        raw = b"1\n00:00:00,000 --> 00:00:00,450\nHello world!\n\n"
        mkv = subprocess.check_output(["ffmpeg", "-v", "error", "-f", "srt", "-i", "pipe:0",
                                       "-c:s", "srt", "-f", "matroska", "pipe:1"], input=raw, timeout=8)
        self.assertEqual(self.get(mkv, "text", "0:s:0", True), "Hello world!")
