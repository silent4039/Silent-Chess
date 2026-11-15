"""Windows notification-area controls; callbacks never touch Tk from a worker."""
import queue
import threading

from PIL import Image
import pystray

from core import resource


class DesktopTray:
    def __init__(self):
        self.commands = queue.SimpleQueue()
        self.ready = threading.Event()
        self.stopped = threading.Event()
        self.closing = threading.Event()
        self.error = None
        self.watching = True
        with Image.open(resource("icon.png")) as image:
            logo = image.convert("RGBA")
        self.icon = pystray.Icon("SilentChess", logo, "Silent Chess · Watching",
            menu=pystray.Menu(
                pystray.MenuItem("Show controls", self._action("show"), default=True),
                pystray.MenuItem("Hide controls", self._action("hide")),
                pystray.MenuItem(lambda item: "Pause watching" if self.watching else "Resume watching",
                                 self._action("toggle")),
                pystray.Menu.SEPARATOR,
                pystray.MenuItem("Quit Silent Chess", self._action("quit"))))
        self.thread = threading.Thread(target=self._run, name="SilentChess-tray", daemon=True)

    def _action(self, command):
        def selected(icon, item):
            if not self.closing.is_set():
                self.commands.put(command)
        return selected

    def start(self):
        self.thread.start()

    def _setup(self, icon):
        try:
            if not self.closing.is_set():
                icon.visible = True
                self.ready.set()
            if self.closing.is_set():
                icon.stop()
        except Exception as exc:
            self.error = str(exc)
            icon.stop()

    def _run(self):
        try:
            self.icon.run(self._setup)
        except Exception as exc:
            self.error = str(exc)
        finally:
            self.stopped.set()

    def set_watching(self, watching):
        self.watching = bool(watching)
        if self.ready.is_set() and not self.closing.is_set() and not self.stopped.is_set():
            try:
                self.icon.title = "Silent Chess · " + ("Watching" if watching else "Paused")
                self.icon.update_menu()
            except Exception as exc:
                self.error = str(exc)

    def stop(self):
        self.closing.set()
        if self.ready.is_set() and not self.stopped.is_set():
            self.icon.visible = False
        self.icon.stop()
