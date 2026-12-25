"""A stand-in for flet, so the app's own logic (remote, kids mode, search, saved data) runs without a screen."""
import importlib.util
import os
import pathlib
import sys
import threading
import types

SRC = pathlib.Path(__file__).resolve().parents[1] / "src"


class Control:
    def __init__(self, kind, *args, **kw):
        self.kind, self.visible, self.open, self.value, self.key = kind, True, False, "", None
        self.controls, self.border, self.scrolled = [], None, None
        first = args[0] if args else None
        if kind in ("Row", "Column"):
            self.controls = first if first is not None else []
        elif kind in ("Container", "SafeArea"):
            self.content = first
        elif kind in ("Text", "TextButton", "ElevatedButton"):
            self.value = first
        self.args = args
        self.__dict__.update(kw)

    def scroll_to(self, **kw):
        self.scrolled = kw


class Name:
    def __init__(self, path):
        self.path = path

    def __getattr__(self, k):
        if k.startswith("__"):
            raise AttributeError(k)
        return Name(self.path + "." + k)

    def __call__(self, *a, **k):
        if self.path == "border.all":
            return ("border",) + a
        return Control(self.path.split(".")[-1], *a, **k)

    def __hash__(self):
        return hash(self.path)

    def __eq__(self, other):
        return isinstance(other, Name) and other.path == self.path


class Storage(dict):
    def set(self, k, v):
        self[k] = v


class Page:
    def __init__(self, w, h, storage=None):
        self.width, self.height = w, h
        self.client_storage = Storage() if storage is None else storage
        self.views, self.opened, self.dialogs, self.updates = [Control("View")], [], [], 0
        self.root = self.clip = self.media = None

    def add(self, c):
        self.root = c

    def update(self, *controls):
        self.updates += 1
        assert None not in controls

    def open(self, d):
        d.open = True
        self.dialogs.append(d)

    def launch_url(self, u):
        self.opened.append(u)

    def set_clipboard(self, t):
        self.clip = t


def start(store, net=None, w=960, h=540, storage=None):
    """Load src/main.py and open the app; net(name) stands for the list on GitHub (None = no internet)."""
    flet = types.ModuleType("flet")

    def attr(k):
        if k.startswith("__"):
            raise AttributeError(k)
        return (lambda target=None: None) if k == "app" else Name(k)
    flet.__getattr__ = attr
    sys.modules["flet"] = flet
    if str(SRC) not in sys.path:
        sys.path.insert(0, str(SRC))
    os.environ["FLET_APP_STORAGE_DATA"] = str(store)
    spec = importlib.util.spec_from_file_location("tv_main", SRC / "main.py")
    m = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(m)

    def fetch(name):
        if net is None:
            raise OSError("no internet")
        return net(name)

    def no_net(*a, **k):
        raise OSError("no internet")
    m.fetch, m.fetch_url = fetch, no_net
    page = Page(w, h, storage)
    m.app(page)
    settle()
    return m, page


def settle():
    for t in threading.enumerate():
        if t is not threading.current_thread() and t.daemon:
            t.join(20)


def inner(fn, name, _seen=None):
    """Read a variable of app() through the functions that use it."""
    seen = set() if _seen is None else _seen
    if id(fn) in seen or not hasattr(fn, "__code__"):
        return None
    seen.add(id(fn))
    cells = {}
    for n, c in zip(fn.__code__.co_freevars, fn.__closure__ or ()):
        try:
            cells[n] = c.cell_contents
        except ValueError:
            pass
    if name in cells:
        return cells[name]
    for v in cells.values():
        got = inner(v, name, seen)
        if got is not None:
            return got
    return None
