"""Render the actual scaled XML using a substitute font and the test receiver."""
from functools import lru_cache
import math
from pathlib import Path
import random
import sys
import tempfile
from unittest.mock import patch

from PIL import Image, ImageDraw, ImageFont

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"tests"))
import receiver as e2
from AIONapisyPL import layout, plugin, overlay
from AIONapisyPL.configuration import Settings, DEFAULTS

DOCS = ROOT/"docs"


@lru_cache(maxsize=64)
def font(size, bold=False):
    return ImageFont.truetype("DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf", size)


def icon():
    factor = 4
    im = Image.new("RGBA", (100*factor, 60*factor))
    draw = ImageDraw.Draw(im)
    def rect(x0, y0, x1, y1, radius, color):
        draw.rounded_rectangle(tuple(n*factor for n in (x0, y0, x1, y1)), radius*factor, "#"+color)
    rect(2, 1, 98, 59, 11, layout.INK)
    rect(8, 8, 62, 47, 6, layout.MINT)
    draw.polygon([(17*factor, 45*factor), (17*factor, 54*factor), (29*factor, 45*factor)], "#"+layout.MINT)
    for x, y, w in [(15, 20, 12), (31, 20, 23), (15, 30, 21), (40, 30, 14)]:
        rect(x, y, x+w, y+5, 1, layout.INK)
    draw.text((79*factor, 25*factor), "PL", font=font(19*factor, True), fill="white", anchor="mm")
    rect(67, 39, 91, 42, 0, "FFFFFF")
    rect(67, 42, 91, 45, 0, "EF3653")
    im.resize((100, 60), Image.Resampling.LANCZOS).save(ROOT/"src/AIONapisyPL/plugin.png", optimize=True)


def scene(size):
    # Synthetic picture for showing the position of the caption on a TV.
    w, h = size
    im = Image.new("RGB", size)
    draw = ImageDraw.Draw(im)
    s = h/720
    rng = random.Random(30)
    def gradient(y0, y1, a, b):
        for y in range(y0, y1):
            t = (y-y0)/float(y1-y0)
            draw.line((0, y, w, y), fill=tuple(round((1-t)*lo+t*hi) for lo, hi in zip(a, b)))
    horizon = int(h*.55)
    gradient(0, int(h*.33), (9, 37, 69), (125, 162, 187))
    gradient(int(h*.33), horizon, (125, 162, 187), (255, 190, 129))
    gradient(horizon, h, (77, 132, 160), (10, 30, 51))
    x0 = int(w*.68)
    rad = round(43*s)
    cy = horizon-round(58*s)
    draw.ellipse((x0-rad, cy-rad, x0+rad, cy+rad), fill="#ffe5ae")
    for x, y in [(870, 256), (801, 220), (733, 248), (1110, 266), (1030, 246)]:
        draw.line([(round((x+xx)*s), round((y+yy)*s)) for xx, yy in
                   [(-12, -3), (-6,-4), (0,0), (6,-4), (12,-5)]], width=round(2*s), fill="#24354b")
    for j in range(3):
        coast = [(0,horizon)]
        for x in range(w+1):
            val = math.sin(7*x/w+j*1.6)+math.sin(11*x/w+j*.9)*.3+math.sin(24*x/w+j)*.08
            coast.append((x, horizon-round((1.1+val)*s*(24-4*j))+j*6))
        coast += [(w, horizon+j*7), (0,horizon+j*7)]
        draw.polygon(coast, fill=("#707388", "#4b5e76", "#2d5067")[j])
    for n in range(1350):
        y = rng.randrange(horizon+16, h)
        depth = (y-horizon)/(h-horizon)
        x = rng.randrange(w)
        length = int(s*rng.uniform(3, 15)*(depth*3+0.6))
        if abs(x-x0) < s*rng.uniform(20, 110)*(1+depth) and rng.random() > depth*.75:
            color = rng.choice(["#ffd49e", "#ffa674", "#edb292"])
        else:
            color = rng.choice(["#5b839d", "#345972", "#97aec0"]) if depth < .55 else "#284660"
        draw.line((x,y,x+length,y), fill=color, width=1+int(depth*s*2))
    def poly(points, color):
        draw.polygon([(round(x*s),round(y*s)) for x,y in points], fill=color)
    poly([(170,455), (367,455), (343,476), (205,476)], "#0C263C")
    poly([(277,226), (277,448), (186,448), (207,409), (246,312)], "#F5ECE1")
    poly([(284,253), (284,448), (353,448)], "#D3D7D5")
    poly([(277,217), (281,217), (281,459), (277,459)], "#0C263C")
    poly([(281,218), (320,230), (281,234)], "#fb7767")
    return im


def rgb(code):
    return "#"+code[-6:]


def draw_screen(dialog, size):
    root = dialog.xml
    w, h = e2.pair(root.get("size"))
    if root.get("position") == "center,center":
        im = Image.new("RGB", size, "#030A13")
        left, top = (size[0]-w)//2, (size[1]-h)//2
        ImageDraw.Draw(im).rectangle((left,top,left+w-1,top+h-1), fill=rgb(root.get("backgroundColor")))
    else:
        im = scene(size)
        left, top = e2.pair(root.get("position"))
    draw = ImageDraw.Draw(im, "RGBA")
    for el in sorted(root, key=lambda a: int(a.get("zPosition", "0"))):
        widget = dialog[el.get("name")] if el.tag == "widget" else None
        if widget and not widget.visible:
            continue
        x, y = widget.instance.pos.pair if widget else e2.pair(el.get("position"))
        x, y = x+left, y+top
        w, h = e2.pair(el.get("size"))
        bg = el.get("backgroundColor")
        if bg:
            draw.rectangle((x,y,x+w-1,y+h-1), fill=rgb(bg)+"%02x" % (255-int(bg[1:3], 16)))
        if not widget or not widget.text:
            continue
        f = font(widget.instance.font)
        lines = []
        for para in widget.text.splitlines():
            if el.get("noWrap") == "1":
                lines.append(para)
                continue
            current = ""
            for word in para.split():
                test = (current+" "+word).strip()
                if f.getlength(test) > w and current:
                    lines.append(current)
                    current = word
                else:
                    current = test
            lines.append(current)
        dy = round(f.size*1.21)
        if len(lines)*dy > h+2:
            raise ValueError("Text too high: "+el.get("name"))
        for j, line in enumerate(lines):
            align = el.get("halign")
            anchor, px = {"left": ("lm",x), "center": ("mm",x+w//2), "right": ("rm",x+w)}[align]
            py = round(y + h/2 + dy*(j-(len(lines)-1)/2))
            if el.get("shadowOffset"):
                dx, off = e2.pair(el.get("shadowOffset"))
                draw.text((px+dx, py+off), line, font=f, fill="#02070e", anchor=anchor)
            draw.text((px,py), line, font=f, fill=rgb(el.get("foregroundColor")), anchor=anchor)
    return im


def preview():
    DOCS.mkdir(exist_ok=True)
    icon()
    e2.Native.calculateSize = lambda self: e2.Point(round(font(self.font).getlength(self.text)), self.font)
    for size, name in [((1280,720), "hd"), ((1920,1080), "fhd")]:
        e2.RESOLUTION = size
        session = e2.Session()
        with tempfile.TemporaryDirectory() as root, patch.object(plugin, "Settings", return_value=Settings(root)):
            with patch.object(plugin.time, "strftime", return_value="19:45:08"):
                menu = session.instantiateDialog(plugin.Main)
                menu.show()
                for page in range(3):
                    menu.switch(page)
                    for i in range(7):
                        menu.move(1)
                        render = draw_screen(menu, size)
                    if page == 0:
                        render.save(DOCS/("panel-"+name+".png"), optimize=True)
                    if page == 2 and name == "hd":
                        render.save(DOCS/"uslugi.png", optimize=True)
                    if page == 1 and name == "hd":
                        render.save(DOCS/"wyglad.png", optimize=True)
                menu.close()
            plugin.cleanup(1)
        if name == "hd":
            cfg = dict(DEFAULTS, original=True, size=44)
            overlay_view = session.instantiateDialog(overlay.Caption, cfg, True)
            overlay_view.show()
            overlay_view.put("Today we'll follow the Baltic coast all the way to the old lighthouse.",
                             "Dziś popłyniemy wzdłuż wybrzeża Bałtyku aż do starej latarni morskiej.")
            draw_screen(overlay_view, size).save(DOCS/"napisy.png", optimize=True)
            overlay_view.close()


if __name__ == "__main__":
    preview()
