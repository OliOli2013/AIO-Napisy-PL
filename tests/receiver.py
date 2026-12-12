"""Small offline Enigma2 surface, intentionally without tuner or network access."""
import sys
import types
from pathlib import Path
from unittest.mock import Mock
from xml.etree import ElementTree as ET

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT/"src"))
RESOLUTION = (1920, 1080)
DVB = "1:0:19:2B66:3F3:1:C00000:0:0:0:"


def pair(value):
    return tuple(map(int, value.split(",")))


def module(name, **values):
    obj = types.ModuleType(name)
    vars(obj).update(values)
    sys.modules[name] = obj
    # Match the import machinery, including Python 3.10 mock.patch traversal.
    parent, dot, child = name.rpartition(".")
    if dot:
        setattr(sys.modules[parent], child, obj)
    return obj


class Point:
    def __init__(self, x, y):
        self.pair = x, y

    def x(self):
        return self.pair[0]

    def y(self):
        return self.pair[1]

    width = x
    height = y


class Native:
    def __init__(self, el):
        self.pos = Point(*pair(el.get("position")))
        self.dim = Point(*pair(el.get("size")))
        self.font = int(el.get("font", "Regular;20").split(";")[1])
        self.text = ""

    def size(self):
        return self.dim

    def move(self, point):
        self.pos = point

    def calculateSize(self):
        return Point(int(len(self.text)*self.font*.58), self.font)

    def setText(self, value):
        self.text = value


class Label:
    instance = None

    def __init__(self, text):
        self.visible = True
        self.setText(text)

    def setText(self, value):
        self.text = value
        if self.instance:
            self.instance.setText(value)

    def hide(self):
        self.visible = False

    def show(self):
        self.visible = True


class Screen(dict):
    def __init__(self, session):
        super().__init__()
        self.session = session
        self.onClose, self.onLayoutFinish = [], []
        self.shown = False

    def setTitle(self, title):
        self.title = title

    def layout(self):
        self.xml = ET.fromstring(self.skin)
        self.scale = ((1920, 1920), (1080, 1080))
        for el in self.xml.findall("widget"):
            w = self[el.get("name")]
            assert w.instance is None
            w.instance = Native(el)
        for fn in self.onLayoutFinish:
            fn()
        return self

    def show(self):
        list(self.values())  # Screen.show() iterates through all components
        self.shown = True

    def hide(self):
        self.shown = False

    def close(self):
        self.hide()
        for fn in self.onClose:
            fn()


class Timer:
    def __init__(self):
        self.callback = []
        self.active = False

    def start(self, *args):
        self.active = True

    def stop(self):
        self.active = False


class Navigation:
    def __init__(self):
        self.ref = DVB
        self.path = ""
        self.name = "Europa TV"
        self.subs = [(1, 103, 0x88, 0, "deu")]
        self.audio = ["deu", "eng"]
        self.pids = {1: 256, 2: 103}
        self.getRecordings = Mock(return_value=[])

    def getCurrentlyPlayingServiceReference(self):
        return self if self.ref else None

    def toString(self):
        return self.ref

    def getCurrentService(self):
        return self

    def getPath(self):
        return self.path

    def getName(self):
        return self.name

    def getInfo(self, tag):
        return self.pids[tag]

    def getNumberOfTracks(self):
        return len(self.audio)

    def getCurrentTrack(self):
        return 0

    def getTrackInfo(self, index):
        return types.SimpleNamespace(getLanguage=lambda: self.audio[index])

    def getSubtitleList(self):
        return self.subs

    subtitle = info = audioTracks = getCurrentService


class Session:
    def __init__(self):
        self.nav = Navigation()
        self.open = Mock()
        self.openWithCallback = Mock()
        self.deleted = []

    def instantiateDialog(self, cls, *args):
        return cls(self, *args).layout()

    def deleteDialog(self, dialog):
        self.deleted.append(dialog)
        dialog.close()


module("Plugins", __path__=[])
module("Plugins.Plugin", PluginDescriptor=Mock())
module("Screens", __path__=[])
module("Screens.Screen", Screen=Screen)
module("Screens.MessageBox", MessageBox=Mock())
module("Screens.ChoiceBox", ChoiceBox=Mock())
module("Screens.VirtualKeyBoard", VirtualKeyBoard=Mock())
module("Screens.Standby", inStandby=None, inTryQuitMainloop=False, TryQuitMainloop=Mock())
module("Components", __path__=[])
module("Components.ActionMap", ActionMap=lambda contexts, actions, *args: actions)
module("Components.Label", Label=Label)
module("Components.Input", Input=types.SimpleNamespace(PIN=1, TEXT=0))
module("enigma", eTimer=Timer, ePoint=Point, iServiceInformation=types.SimpleNamespace(sAudioPID=1, sTXTPID=2),
       getDesktop=lambda i: types.SimpleNamespace(size=lambda: Point(*RESOLUTION)))
