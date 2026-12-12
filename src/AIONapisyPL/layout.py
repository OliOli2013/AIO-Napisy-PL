# -*- coding: utf-8 -*-
"""Ekran ustawień i nakładka. Cała grafika interfejsu korzysta z elementów Enigma2."""
from xml.sax.saxutils import quoteattr

from . import AUTHOR, VERSION
from .configuration import OPTIONS

INK = "091423"
CARD = "11253C"
PAPER = "F3F8FF"
MUTED = "A8BDD3"
MINT = "52E4BE"
GOLD = "FFCD7B"
COLORS = {"white": PAPER, "yellow": "FFDB6B", "mint": MINT}
BACKGROUNDS = {"shade": "48040A12", "none": "FF000000", "dark": "00000000"}

PAGES = (
    (("source", "Źródło"), ("provider", "Tłumacz"), ("language", "Język kanału"),
     ("pace", "Podział mowy"), ("track", "Dźwięk"), ("subtitle", "Napisy tekstowe"),
     ("remember", "Profil kanału")),
    (("size", "Wielkość liter"), ("color", "Kolor"), ("backdrop", "Tło"),
     ("height", "Położenie"), ("delay", "Korekta czasu"), ("hold", "Czas na ekranie"),
     ("original", "Pokaż oryginał")),
    (("key", "Klucz Groq"), ("host", "Serwer domowy"), ("port", "Port DVB"),
     ("page", "Strona teletekstu"), ("test", "Test tłumacza"),
     ("diagnostics", "Diagnostyka"), ("update", "Aktualizacja")),
)
TAB_NAMES = ("Kanał", "Wygląd", "Usługi")
HINTS = {
    "source": "Automat wybiera dostępny teletekst DVB lub napisy tekstowe IPTV, a w pozostałych przypadkach dźwięk.",
    "provider": "MyMemory obsługuje tekst bez klucza. Dla mowy wybierz Groq lub serwer domowy.",
    "language": "Gdy kanał podaje błędny język, wskaż go ręcznie. Napisy wynikowe zawsze są po polsku.",
    "pace": "Krótsze fragmenty zmniejszają opóźnienie. Dłuższe ułatwiają tłumaczenie całych zdań.",
    "track": "Ścieżka używana do rozpoznawania mowy. Oryginalny dźwięk telewizora pozostaje bez zmian.",
    "subtitle": "Numer ścieżki tekstowej w strumieniu. Napisy obrazkowe DVB wymagają trybu mowy.",
    "remember": "Zapisz źródło, język, obie ścieżki, stronę i korektę czasu osobno dla tego kanału.",
    "size": "Żółty przycisk pokaże rzeczywistą wielkość tekstu na obrazie TV.",
    "color": "Wybierz kolor polskich napisów. Oryginał ma osobny, mniejszy wiersz.",
    "backdrop": "Na jasnym obrazie najlepiej sprawdza się czarne lub przyciemnione tło.",
    "height": "Przesuń napisy wyżej, jeśli zasłaniają pasek wiadomości lub wynik meczu.",
    "delay": "Dodaj opóźnienie, jeśli napisy pojawiają się za wcześnie. Wtyczka nie zatrzymuje obrazu TV.",
    "hold": "Maksymalny czas wyświetlania. Nowa wypowiedź zastąpi poprzedni napis.",
    "original": "Wyświetl dodatkowy wiersz z tekstem źródłowym nad tłumaczeniem.",
    "key": "OK otwiera wprowadzanie klucza. Możesz też zapisać go w pliku /etc/enigma2/aionapisypl.key.",
    "host": "Prywatny adres IPv4 komputera z whisper.cpp i LibreTranslate. Pusta wartość wyłącza tę opcję.",
    "port": "Lokalny strumień TV. Domyślny port to 8001. Wtyczka nie zmienia ustawień odbiornika.",
    "page": "Podaj trzy cyfry, np. 888. Zero przywraca automatyczne wykrywanie strony.",
    "test": "Sprawdź połączenie z tłumaczem na przykładowym zdaniu. Test nie pobiera audio.",
    "diagnostics": "Sprawdź wykryte ścieżki, FFmpeg, liczbę tłumaczeń i czas odpowiedzi.",
    "update": "Sprawdź wersję i pobierz właściwy pakiet z GitHub. Instalacja wymaga potwierdzenia.",
}
SAMPLE = "Dziś wyruszamy w podróż nad Bałtyk."
ORIGINAL = "Today we are heading to the Baltic Sea."


def scale_for(width, height):
    return min(width/1920.0, height/1080.0)


def _node(tag, **attrs):
    return "<%s %s />" % (tag, " ".join("%s=%s" % (k, quoteattr(str(v))) for k, v in sorted(attrs.items())))


def row_y(index):
    return 222 + 77*index


def menu_skin(width, height):
    scale = scale_for(width, height)
    px = lambda n: int(round(n*scale))
    pair = lambda x, y: "%d,%d" % (px(x), px(y))
    nodes = ['<screen name="AIONapisyPLMain" position="center,center" size="%s" '
             'backgroundColor="#00%s" flags="wfNoBorder" title="AIO Napisy PL">' % (pair(1740, 962), INK)]

    def block(x, y, w, h, color, z=1):
        nodes.append(_node("eLabel", position=pair(x, y), size=pair(w, h),
                           backgroundColor="#00"+color, zPosition=z))

    def line(key, x, y, w, h, size=26, color=PAPER, align="left", wrap=False, z=5):
        nodes.append(_node("widget", name=key, position=pair(x, y), size=pair(w, h),
                           font="Regular;%d" % max(9, px(size)), foregroundColor="#00"+color,
                           halign=align, valign="center", transparent=1, noWrap=0 if wrap else 1, zPosition=z))

    block(0, 0, 1740, 110, "102338")
    block(38, 24, 84, 61, MINT, 2)
    for x, y, w in ((49, 41, 18), (73, 41, 37), (49, 60, 34), (89, 60, 21)):
        block(x, y, w, 7, INK, 3)
    line("title", 146, 17, 394, 74, 47)
    line("version", 552, 32, 215, 48, 25, MUTED)
    line("activity", 794, 26, 626, 56, 27, MINT, "right")
    block(1456, 32, 2, 48, "355268", 2)
    line("clock", 1484, 17, 211, 74, 40, PAPER, "right")

    block(28, 135, 925, 638, CARD)
    for i in range(3):
        x = 56 + 295*i
        line("tab%d" % i, x, 146, 276, 56, 27, PAPER, "center")
    block(56, 205, 864, 2, "355269", 2)
    nodes.append(_node("widget", name="underline", position=pair(56, 203), size=pair(276, 6),
                       backgroundColor="#00"+MINT, zPosition=3, font="Regular;10"))
    for name, x, w, color, z in (("focus", 46, 888, "1D4154", 2), ("stripe", 46, 7, MINT, 3)):
        nodes.append(_node("widget", name=name, position=pair(x, row_y(0)), size=pair(w, 70),
                           backgroundColor="#00"+color, zPosition=z, font="Regular;10"))
    for index in range(7):
        y = row_y(index)
        line("label%d" % index, 74, y+1, 396, 68, 28)
        line("value%d" % index, 481, y+1, 424, 68, 27, MINT, "right")

    block(978, 135, 734, 274, CARD)
    line("channel_hint", 1010, 151, 396, 40, 21, GOLD)
    line("kind", 1422, 151, 253, 40, 22, MINT, "right")
    line("channel", 1010, 193, 660, 66, 39)
    line("input", 1010, 265, 664, 46, 25, MUTED)
    block(1010, 321, 660, 2, "2D465F", 2)
    line("mode", 1010, 337, 663, 50, 26, MINT)

    block(978, 431, 734, 342, "10233A")
    line("preview_title", 1010, 446, 660, 44, 21, GOLD)
    block(1009, 506, 672, 146, "1D3D55", 2)
    for i, size in enumerate((16, 25, 38, 20, 39, 57, 25, 44, 39, 16, 25, 12, 31, 40, 54, 29, 13, 30, 45, 28, 17, 38, 46, 29, 38, 20, 26, 40, 23, 16, 34, 41, 23, 14, 31, 21, 14)):
        block(1020+i*18, 646-size*2, 11, size*2, "28526A", 3)
    block(1035, 550, 620, 84, "091928", 4)
    line("preview_text", 1051, 553, 588, 78, 26, PAPER, "center", True)
    line("detail", 1010, 662, 660, 94, 23, MUTED, "left", True)
    line("hint", 42, 780, 1658, 63, 24, MUTED, "left", True)
    for i, color in enumerate(("FC6973", "50DA9E", "F5CE65", "5CA6FC")):
        x = 28+i*425
        block(x, 854, 409, 57, "192E47")
        block(x, 854, 7, 57, color, 2)
        line("button%d" % i, x+11, 856, 386, 51, 26, PAPER, "center")
    line("footer", 43, 917, 816, 39, 21, MUTED)
    line("shortcuts", 870, 917, 830, 39, 21, MUTED, "right")
    nodes.append("</screen>")
    return "\n".join(nodes)


def menu_data(page, cursor, values, remember, channel, has_key, mode, detail, running, clock):
    data = {"title": "AIO Napisy PL", "version": "v"+VERSION, "clock": clock,
            "activity": "Tłumaczenie aktywne" if running else "Gotowe do konfiguracji",
            "channel_hint": "BIEŻĄCY KANAŁ", "channel": channel["name"], "kind": channel["kind"] or "—",
            "input": "Audio  %d     •     Teletekst  %d     •     Tekst  %d" % (
                len(channel["tracks"]), len(channel["teletext"]), len(channel["text"])),
            "mode": mode, "detail": detail, "hint": HINTS[PAGES[page][cursor][0]],
            "preview_title": "PODGLĄD NAPISÓW", "preview_text": SAMPLE,
            "footer": "AIO Napisy PL %s    /    %s    /    AIO Team" % (VERSION, AUTHOR),
            "shortcuts": "OK   Wybierz       MENU   Usługi       0   Aktualizacja",
            "button0": "Zatrzymaj" if running else "Zamknij", "button1": "Uruchom ponownie" if running else "Tłumacz",
            "button2": "Podgląd na TV", "button3": "Dalej   /   "+TAB_NAMES[(page+1) % 3]}
    other = {"remember": "Tylko ten kanał" if remember else "Wspólny",
             "host": values["host"] or "Nie ustawiono", "key": "Zapisany" if has_key else "Dodaj klucz",
             "page": str(values["page"] or "Automatycznie"), "port": str(values["port"]),
             "diagnostics": "Sprawdź", "test": "Wyślij przykład", "update": "Sprawdź wersję"}
    for i, title in enumerate(TAB_NAMES):
        data["tab%d" % i] = "%d   %s" % (i+1, title)
    for index, (field, title) in enumerate(PAGES[page]):
        data["label%d" % index] = title
        data["value%d" % index] = dict(OPTIONS[field])[values[field]] if field in OPTIONS else other[field]
    return data


def overlay_skin(width, height, config):
    scale = scale_for(width, height)
    font = max(15, round(config["size"]*scale))
    source_font = max(12, round(font*0.68))
    gap = max(1, round(3*scale))
    line_h = round(font*1.35)
    source_h = round(source_font*1.4) if config["original"] else 0
    w = round(width*0.88)
    h = line_h*2+source_h+2*gap
    y = height-h-round(height*config["height"]/100)
    parts = ['<screen name="AIONapisyPLCaption" position="%d,%d" size="%d,%d" '
             'backgroundColor="#ff000000" flags="wfNoBorder" zPosition="9" title="">' %
             ((width-w)//2, y, w, h)]
    for name, top, size, high, color in (
            ("source", 0, source_font, source_h, "DFE9F7"),
            ("first", source_h+gap, font, line_h, COLORS[config["color"]]),
            ("second", source_h+gap+line_h+gap, font, line_h, COLORS[config["color"]])):
        if high:
            parts.append(_node("widget", name=name, position="0,%d" % top, size="%d,%d" % (w, high),
                               font="Regular;%d" % size, halign="center", valign="center",
                               transparent=1 if config["backdrop"] == "none" else 0, noWrap=1,
                               backgroundColor="#"+BACKGROUNDS[config["backdrop"]], foregroundColor="#00"+color,
                               shadowColor="#00000000", shadowOffset="%d,%d" % (gap, gap), zPosition=2))
    parts.append("</screen>")
    return "\n".join(parts)


def fit(text, limit, measure):
    if not text or measure(text) <= limit:
        return text
    left, right = 0, len(text)
    while left < right:
        mid = (left+right+1)//2
        if measure(text[:mid]+"…") <= limit:
            left = mid
        else:
            right = mid-1
    return text[:left].rstrip()+"…"


def split_lines(text, limit, measure):
    """Bound the number of resizes even for long, malformed, unbroken strings."""
    remaining = " ".join(text[:600].split())
    lines = []
    while remaining and len(lines) < 6:
        if measure(remaining) <= limit:
            lines.append(remaining)
            break
        if len(lines) == 5:
            lines.append(fit(remaining, limit, measure))
            break
        cut = max(1, len(fit(remaining, limit, measure))-1)
        space = remaining.rfind(" ", 0, cut+1)
        if space > cut//2:
            cut = space
        lines.append(remaining[:cut].rstrip())
        remaining = remaining[cut:].lstrip()
    return lines
