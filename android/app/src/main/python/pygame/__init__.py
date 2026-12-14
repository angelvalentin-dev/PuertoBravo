"""Capa de compatibilidad de pygame para ejecutar el motor completo de Puerto Bravo en Android.

Conserva exactamente los mismos códigos de tecla y eventos que pygame-ce/SDL2 en Windows para que
las 290+ piezas de ``juego/``, las configuraciones guardadas, los mods y los mandos funcionen sin
cambios.
"""
import collections
import threading
import time as _time
import types

import android_host

# ----------------------------------------------------------------- excepciones
class error(RuntimeError):
    pass


# ----------------------------------------------------------------- eventos SDL2
QUIT = 256
KEYDOWN = 768
KEYUP = 769
TEXTINPUT = 771
VIDEORESIZE = 32769
WINDOWFOCUSGAINED = 32784
WINDOWFOCUSLOST = 32785

CONTROLLERAXISMOTION = 1616
CONTROLLERBUTTONDOWN = 1617
CONTROLLERBUTTONUP = 1618
CONTROLLERDEVICEADDED = 1619
CONTROLLERDEVICEREMOVED = 1620
CONTROLLERDEVICEREMAPPED = 1621
CONTROLLERTOUCHPADDOWN = 1622
CONTROLLERTOUCHPADMOTION = 1623
CONTROLLERTOUCHPADUP = 1624
CONTROLLERSENSORUPDATE = 1625

CONTROLLER_AXIS_INVALID = -1
CONTROLLER_AXIS_LEFTX = 0
CONTROLLER_AXIS_LEFTY = 1
CONTROLLER_AXIS_RIGHTX = 2
CONTROLLER_AXIS_RIGHTY = 3
CONTROLLER_AXIS_TRIGGERLEFT = 4
CONTROLLER_AXIS_TRIGGERRIGHT = 5
CONTROLLER_AXIS_MAX = 6

CONTROLLER_BUTTON_INVALID = -1
CONTROLLER_BUTTON_A = 0
CONTROLLER_BUTTON_B = 1
CONTROLLER_BUTTON_X = 2
CONTROLLER_BUTTON_Y = 3
CONTROLLER_BUTTON_BACK = 4
CONTROLLER_BUTTON_GUIDE = 5
CONTROLLER_BUTTON_START = 6
CONTROLLER_BUTTON_LEFTSTICK = 7
CONTROLLER_BUTTON_RIGHTSTICK = 8
CONTROLLER_BUTTON_LEFTSHOULDER = 9
CONTROLLER_BUTTON_RIGHTSHOULDER = 10
CONTROLLER_BUTTON_DPAD_UP = 11
CONTROLLER_BUTTON_DPAD_DOWN = 12
CONTROLLER_BUTTON_DPAD_LEFT = 13
CONTROLLER_BUTTON_DPAD_RIGHT = 14
CONTROLLER_BUTTON_MAX = 21

# ----------------------------------------------------------------- flags de pantalla
FULLSCREEN = -2147483648
RESIZABLE = 16

# ----------------------------------------------------------------- modificadores
KMOD_NONE = 0
KMOD_LSHIFT = 1
KMOD_RSHIFT = 2
KMOD_SHIFT = 3
KMOD_LCTRL = 64
KMOD_RCTRL = 128
KMOD_CTRL = 192
KMOD_LALT = 256
KMOD_RALT = 512
KMOD_ALT = 768
KMOD_LGUI = 1024
KMOD_LMETA = 1024
KMOD_RGUI = 2048
KMOD_RMETA = 2048
KMOD_GUI = 3072
KMOD_META = 3072
KMOD_NUM = 4096
KMOD_CAPS = 8192
KMOD_MODE = 16384

# ----------------------------------------------------------------- teclas SDL2
K_UNKNOWN = 0
K_BACKSPACE = 8
K_TAB = 9
K_RETURN = 13
K_ESCAPE = 27
K_SPACE = 32
K_EXCLAIM = 33
K_QUOTEDBL = 34
K_HASH = 35
K_DOLLAR = 36
K_PERCENT = 37
K_AMPERSAND = 38
K_QUOTE = 39
K_LEFTPAREN = 40
K_RIGHTPAREN = 41
K_ASTERISK = 42
K_PLUS = 43
K_COMMA = 44
K_MINUS = 45
K_PERIOD = 46
K_SLASH = 47
K_0 = 48
K_1 = 49
K_2 = 50
K_3 = 51
K_4 = 52
K_5 = 53
K_6 = 54
K_7 = 55
K_8 = 56
K_9 = 57
K_COLON = 58
K_SEMICOLON = 59
K_LESS = 60
K_EQUALS = 61
K_GREATER = 62
K_QUESTION = 63
K_AT = 64
K_LEFTBRACKET = 91
K_BACKSLASH = 92
K_RIGHTBRACKET = 93
K_CARET = 94
K_UNDERSCORE = 95
K_BACKQUOTE = 96
K_a = 97
K_b = 98
K_c = 99
K_d = 100
K_e = 101
K_f = 102
K_g = 103
K_h = 104
K_i = 105
K_j = 106
K_k = 107
K_l = 108
K_m = 109
K_n = 110
K_o = 111
K_p = 112
K_q = 113
K_r = 114
K_s = 115
K_t = 116
K_u = 117
K_v = 118
K_w = 119
K_x = 120
K_y = 121
K_z = 122
K_DELETE = 127

K_CAPSLOCK = 1073741881
K_F1 = 1073741882
K_F2 = 1073741883
K_F3 = 1073741884
K_F4 = 1073741885
K_F5 = 1073741886
K_F6 = 1073741887
K_F7 = 1073741888
K_F8 = 1073741889
K_F9 = 1073741890
K_F10 = 1073741891
K_F11 = 1073741892
K_F12 = 1073741893
K_F13 = 1073741928
K_F14 = 1073741929
K_F15 = 1073741930
K_PRINT = 1073741894
K_PRINTSCREEN = 1073741894
K_SCROLLLOCK = 1073741895
K_SCROLLOCK = 1073741895
K_PAUSE = 1073741896
K_BREAK = 1073741896
K_INSERT = 1073741897
K_HOME = 1073741898
K_PAGEUP = 1073741899
K_END = 1073741901
K_PAGEDOWN = 1073741902
K_RIGHT = 1073741903
K_LEFT = 1073741904
K_DOWN = 1073741905
K_UP = 1073741906
K_NUMLOCK = 1073741907
K_NUMLOCKCLEAR = 1073741907
K_KP_DIVIDE = 1073741908
K_KP_MULTIPLY = 1073741909
K_KP_MINUS = 1073741910
K_KP_PLUS = 1073741911
K_KP_ENTER = 1073741912
K_KP1 = 1073741913
K_KP2 = 1073741914
K_KP3 = 1073741915
K_KP4 = 1073741916
K_KP5 = 1073741917
K_KP6 = 1073741918
K_KP7 = 1073741919
K_KP8 = 1073741920
K_KP9 = 1073741921
K_KP0 = 1073741922
K_KP_1 = 1073741913
K_KP_2 = 1073741914
K_KP_3 = 1073741915
K_KP_4 = 1073741916
K_KP_5 = 1073741917
K_KP_6 = 1073741918
K_KP_7 = 1073741919
K_KP_8 = 1073741920
K_KP_9 = 1073741921
K_KP_0 = 1073741922
K_KP_PERIOD = 1073741923
K_KP_EQUALS = 1073741927
K_POWER = 1073741926
K_HELP = 1073741941
K_MENU = 1073741942
K_SYSREQ = 1073741978
K_CLEAR = 1073741980
K_CURRENCYUNIT = 1073742004
K_EURO = 1073742004
K_CURRENCYSUBUNIT = 1073742005
K_LCTRL = 1073742048
K_LSHIFT = 1073742049
K_LALT = 1073742050
K_LGUI = 1073742051
K_LMETA = 1073742051
K_LSUPER = 1073742051
K_RCTRL = 1073742052
K_RSHIFT = 1073742053
K_RALT = 1073742054
K_RGUI = 1073742055
K_RMETA = 1073742055
K_RSUPER = 1073742055
K_MODE = 1073742081
K_AC_BACK = 1073742094

_NOMBRES_TECLAS = {
    K_BACKSPACE: "backspace", K_TAB: "tab", K_RETURN: "return", K_ESCAPE: "escape",
    K_SPACE: "space", K_DELETE: "delete", K_UP: "up", K_DOWN: "down",
    K_LEFT: "left", K_RIGHT: "right", K_HOME: "home", K_END: "end",
    K_PAGEUP: "page up", K_PAGEDOWN: "page down", K_INSERT: "insert",
    K_LSHIFT: "left shift", K_RSHIFT: "right shift", K_LCTRL: "left ctrl",
    K_RCTRL: "right ctrl", K_LALT: "left alt", K_RALT: "right alt",
    K_LGUI: "left gui", K_RGUI: "right gui", K_CAPSLOCK: "caps lock",
    K_NUMLOCK: "numlock", K_PRINTSCREEN: "print screen", K_KP_ENTER: "enter",
}
for _i in range(1, 13):
    _NOMBRES_TECLAS[K_F1 + _i - 1] = f"f{_i}"
for _c in range(33, 127):
    _NOMBRES_TECLAS.setdefault(_c, chr(_c))


# ----------------------------------------------------------------- cola de eventos
class Event:
    def __init__(self, ev_type, dict_attrs=None, **kwargs):
        self.type = ev_type
        if dict_attrs:
            for k, v in dict_attrs.items():
                setattr(self, k, v)
        for k, v in kwargs.items():
            setattr(self, k, v)


_cola = collections.deque()
_cola_lock = threading.Lock()
_inicio = _time.monotonic()
_titulo = "Puerto Bravo"
_tamano = (900, 420)
_superficie = None
_portapapeles_local = ""


class _Superficie:
    def __init__(self, size=(900, 420)):
        self._size = tuple(size)
        self.fondo = (0, 0, 0)
        self.lineas = []

    def get_size(self):
        return self._size

    def get_width(self):
        return self._size[0]

    def get_height(self):
        return self._size[1]

    def fill(self, color):
        self.fondo = tuple(color[:3])
        self.lineas = []

    def blit(self, surf, pos):
        texto = getattr(surf, "_texto", None)
        if texto:
            self.lineas.append((texto, getattr(surf, "_color", (255, 255, 255)), pos))


class _Fuente:
    def __init__(self, tam=26, bold=False):
        self.tam = max(8, int(tam))
        self.bold = bool(bold)

    def size(self, texto):
        s = str(texto or "")
        return (int(len(s) * self.tam * 0.56), int(self.tam * 1.25))

    def get_linesize(self):
        return int(self.tam * 1.25)

    def render(self, texto, antialias, color):
        s = _Superficie(self.size(texto))
        s._texto = str(texto or "")
        s._color = tuple(color[:3])
        return s


# ----------------------------------------------------------------- submódulos
event = types.SimpleNamespace()


def _event_get():
    with _cola_lock:
        out = list(_cola)
        _cola.clear()
    return out


def _event_post(ev):
    with _cola_lock:
        _cola.append(ev)


def _event_clear():
    with _cola_lock:
        _cola.clear()


event.Event = Event
event.get = _event_get
event.post = _event_post
event.clear = _event_clear

key = types.SimpleNamespace()
key.name = lambda k: _NOMBRES_TECLAS.get(int(k), "")
key.set_repeat = lambda *a, **kw: None
key.get_mods = lambda: 0

display = types.SimpleNamespace()


def _set_mode(size=(900, 420), flags=0):
    global _superficie, _tamano
    w, h = size if size and size[0] > 0 and size[1] > 0 else (900, 420)
    _tamano = (int(w), int(h))
    _superficie = _Superficie(_tamano)
    return _superficie


def _set_caption(title):
    global _titulo
    _titulo = str(title or "")


display.set_mode = _set_mode
display.set_caption = _set_caption
display.flip = lambda: None
display.get_wm_info = lambda: {}
display.get_surface = lambda: _superficie

draw = types.SimpleNamespace()
draw.rect = lambda surface, color, rect, width=0: None

font = types.SimpleNamespace()
font.SysFont = lambda name, size, bold=False, italic=False: _Fuente(size, bold)
font.Font = lambda path, size: _Fuente(size, False)

mixer = types.SimpleNamespace()
mixer.quit = lambda: None


class _Clock:
    def __init__(self):
        self._ultimo = _time.monotonic()

    def tick(self, fps=0):
        ahora = _time.monotonic()
        dt = ahora - self._ultimo
        if fps and dt < 1.0 / fps:
            _time.sleep(max(0.0, 1.0 / fps - dt))
            ahora = _time.monotonic()
            dt = ahora - self._ultimo
        self._ultimo = ahora
        return int(dt * 1000.0)


time = types.SimpleNamespace()
time.Clock = _Clock
time.wait = lambda ms: _time.sleep(max(0.0, float(ms) / 1000.0))
time.get_ticks = lambda: int((_time.monotonic() - _inicio) * 1000.0)

scrap = types.SimpleNamespace()


def _scrap_put(texto):
    global _portapapeles_local
    _portapapeles_local = str(texto)
    android_host.copiar_portapapeles(_portapapeles_local)


def _scrap_get():
    r = android_host.leer_portapapeles()
    return r if r else _portapapeles_local


scrap.init = lambda: None
scrap.put_text = _scrap_put
scrap.get_text = _scrap_get


def init():
    return (0, 0)


def quit():
    _event_clear()


from . import _sdl2  # noqa: E402, F401
