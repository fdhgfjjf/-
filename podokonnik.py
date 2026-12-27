"""Подоконник: закрепление окон, виджеты, прыжок панели задач, цвета Windows."""
import ctypes, json, math, os, sys, time, winreg
from ctypes import wintypes as W
from PySide6.QtCore import Qt, QTimer, QUrl, QSizeF, QLockFile, QDir
from PySide6.QtGui import QPixmap, QMovie, QColor, QIcon, QPainter
from PySide6.QtMultimedia import QMediaPlayer
from PySide6.QtMultimediaWidgets import QGraphicsVideoItem
from PySide6.QtWidgets import *
import extras, walls

u = ctypes.windll.user32
u.SetWindowPos.argtypes = [W.HWND, W.HWND] + [ctypes.c_int] * 4 + [W.UINT]
u.FindWindowW.restype = W.HWND
u.GetWindowRect.argtypes = [W.HWND, ctypes.POINTER(W.RECT)]

CFG = os.path.join(os.environ["APPDATA"], "podokonnik.json")
VIDEO = (".mp4", ".mov", ".avi", ".mkv", ".webm", ".wmv")
cfg = {"pins": [], "widgets": [], "bounce": True, "zoom": True, "height": 20, "ms": 450}
try:
    with open(CFG, encoding="utf-8") as f:
        cfg.update(json.load(f))
except (OSError, ValueError):
    pass

def save():
    with open(CFG, "w", encoding="utf-8") as f:
        json.dump(cfg, f, ensure_ascii=False)

# ---------- окна ----------
def windows():
    found = {}
    @ctypes.WINFUNCTYPE(W.BOOL, W.HWND, W.LPARAM)
    def each(h, _):
        n = u.GetWindowTextLengthW(h)
        if n and u.IsWindowVisible(h):
            buf = ctypes.create_unicode_buffer(n + 1)
            u.GetWindowTextW(h, buf, n + 1)
            if buf.value not in ("Program Manager", "Подоконник"):
                found[buf.value] = h
        return True
    u.EnumWindows(each, 0)
    return found

def topmost(h, on):
    u.SetWindowPos(h, W.HWND(-1 if on else -2), 0, 0, 0, 0, 0x13)

# ---------- виджеты из фото и видео ----------
class Desk(QWidget):
    def __init__(self, data):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint)
        self.data, self.start = data, None
        self.scene = QGraphicsScene(self)
        self.view = QGraphicsView(self.scene, self)
        self.view.setStyleSheet("border:0;background:black")
        self.view.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setVerticalScrollBarPolicy(Qt.ScrollBarAlwaysOff)
        self.view.setRenderHint(QPainter.SmoothPixmapTransform)
        self.view.setAttribute(Qt.WA_TransparentForMouseEvents)
        path = data["path"]
        if path.lower().endswith(VIDEO):
            self.item = QGraphicsVideoItem()
            self.player = QMediaPlayer(self)
            self.player.setVideoOutput(self.item)
            self.player.setSource(QUrl.fromLocalFile(path))
            self.player.setLoops(QMediaPlayer.Infinite)
            self.item.nativeSizeChanged.connect(lambda _: self.fit())
            self.player.play()
        else:
            self.item = QGraphicsPixmapItem(QPixmap(path))
            if path.lower().endswith(".gif"):
                self.movie = QMovie(path)
                self.movie.frameChanged.connect(
                    lambda _: self.item.setPixmap(self.movie.currentPixmap()))
                self.movie.start()
        self.scene.addItem(self.item)
        self.setGeometry(data["x"], data["y"], data["w"], data["h"])
        self.show()

    def fit(self):
        if isinstance(self.item, QGraphicsVideoItem):
            size = self.item.nativeSize()
            if not size.isEmpty():
                self.item.setSize(QSizeF(size))
        rect = self.item.boundingRect()
        self.scene.setSceneRect(rect)
        self.view.fitInView(rect, Qt.KeepAspectRatioByExpanding)

    def resizeEvent(self, e):
        self.view.resize(self.size())
        self.fit()

    def remember(self):
        self.data.update(x=self.x(), y=self.y(), w=self.width(), h=self.height())
        save()

    def mousePressEvent(self, e):
        if e.button() == Qt.LeftButton:
            self.start = e.globalPosition().toPoint() - self.pos()

    def mouseMoveEvent(self, e):
        if self.start:
            self.move(e.globalPosition().toPoint() - self.start)

    def mouseReleaseEvent(self, e):
        self.start = None
        self.remember()

    def wheelEvent(self, e):
        k = 1.1 if e.angleDelta().y() > 0 else 0.9
        self.resize(max(80, int(self.width() * k)), max(60, int(self.height() * k)))
        self.remember()

    def contextMenuEvent(self, e):
        m = QMenu(self)
        remove = m.addAction("Убрать виджет")
        if m.exec(e.globalPos()) == remove:
            cfg["widgets"].remove(self.data)
            save()
            if hasattr(self, "player"):
                self.player.stop()
            desks.remove(self)
            self.close()

# ---------- прыжок панели задач ----------
class Bounce:
    def __init__(self):
        self.t0, self.home, self.inside = None, None, False
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(16)

    def place(self, dy):
        h, r = self.home
        u.SetWindowPos(h, None, r.left, r.top - dy, 0, 0, 0x4015)

    def restore(self):
        if self.t0:
            self.place(0)
            self.t0 = None

    def tick(self):
        if self.t0:
            p = (time.monotonic() - self.t0) * 1000 / cfg["ms"]
            if p >= 1:
                self.restore()
            else:
                self.place(int(cfg["height"] * abs(math.sin(p * 2 * math.pi)) * (1 - p)))
            return
        h = u.FindWindowW("Shell_TrayWnd", None)
        r, c = W.RECT(), W.POINT()
        if not (cfg["bounce"] and h):
            return
        u.GetWindowRect(h, ctypes.byref(r))
        u.GetCursorPos(ctypes.byref(c))
        inside = r.left <= c.x < r.right and r.top <= c.y < r.bottom
        if inside and not self.inside:
            self.home, self.t0 = (h, r), time.monotonic()
        self.inside = inside

# ---------- тема и цвет ----------
BASE = r"Software\Microsoft\Windows\CurrentVersion"

def reg(path, name, value, kind=winreg.REG_DWORD):
    with winreg.CreateKey(winreg.HKEY_CURRENT_USER, path) as k:
        winreg.SetValueEx(k, name, 0, kind, value)

def refresh():
    for msg in ("ImmersiveColorSet", "WindowsThemeElement"):
        u.SendMessageTimeoutW(0xFFFF, 0x1A, 0, ctypes.c_wchar_p(msg), 2, 200, None)

def theme(light):
    for name in ("AppsUseLightTheme", "SystemUsesLightTheme"):
        reg(BASE + r"\Themes\Personalize", name, int(light))
    refresh()

def accent(c):
    abgr = 0xFF000000 | c.blue() << 16 | c.green() << 8 | c.red()
    argb = 0xC4000000 | c.red() << 16 | c.green() << 8 | c.blue()
    path = BASE + r"\Explorer\Accent"
    for name in ("AccentColorMenu", "StartColorMenu"):
        reg(path, name, abgr)
    reg(path, "AccentPalette", bytes([c.red(), c.green(), c.blue(), 0]) * 8, winreg.REG_BINARY)
    dwm = r"Software\Microsoft\Windows\DWM"
    reg(dwm, "AccentColor", abgr)
    reg(dwm, "ColorizationColor", argb)
    reg(dwm, "ColorPrevalence", 1)
    reg(BASE + r"\Themes\Personalize", "ColorPrevalence", 1)
    refresh()

# ---------- автозагрузка ----------
def autostart(on):
    exe = sys.executable.replace("python.exe", "pythonw.exe")
    cmd = f'"{exe}" "{os.path.abspath(__file__)}" --tray'
    if getattr(sys, "frozen", False):  # собранный .exe
        cmd = f'"{sys.executable}" --tray'
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE + r"\Run", 0, winreg.KEY_ALL_ACCESS) as k:
        if on:
            winreg.SetValueEx(k, "Podokonnik", 0, winreg.REG_SZ, cmd)
        else:
            try:
                winreg.DeleteValue(k, "Podokonnik")
            except OSError:
                pass

def has_autostart():
    try:
        with winreg.OpenKey(winreg.HKEY_CURRENT_USER, BASE + r"\Run") as k:
            return bool(winreg.QueryValueEx(k, "Podokonnik"))
    except OSError:
        return False

# ---------- главное окно ----------
class Main(QWidget):
    def __init__(self):
        super().__init__()
        self.setWindowTitle("Подоконник")
        self.resize(560, 620)
        tabs = QTabWidget()
        QVBoxLayout(self).addWidget(tabs)

        def tab(name):
            page = QWidget()
            tabs.addTab(page, name)
            return QVBoxLayout(page)

        def button(layout, text, fn):
            b = QPushButton(text)
            b.clicked.connect(lambda _: fn())
            layout.addWidget(b)

        a = tab("Окна")
        a.addWidget(QLabel("Отметьте окна, которые должны быть поверх остальных"))
        self.list = QListWidget()
        a.addWidget(self.list)
        self.list.itemChanged.connect(self.pin)
        button(a, "Обновить список", self.fill)

        b = tab("Виджеты")
        b.addWidget(QLabel("Мышью двигать, колесом менять размер,\nправой кнопкой убрать"))
        button(b, "Добавить фото или видео", self.add)
        b.addStretch()

        c = tab("Анимация")
        on = QCheckBox("Панель задач подпрыгивает при наведении")
        on.setChecked(cfg["bounce"])
        on.toggled.connect(lambda v: self.set("bounce", v))
        c.addWidget(on)
        for key, label, lo, hi in (("height", "Высота прыжка, px", 4, 60),
                                   ("ms", "Длительность, мс", 150, 1500)):
            c.addWidget(QLabel(label))
            s = QSpinBox()
            s.setRange(lo, hi)
            s.setValue(cfg[key])
            s.valueChanged.connect(lambda v, k=key: self.set(k, v))
            c.addWidget(s)
        c.addStretch()

        d = tab("Цвета")
        button(d, "Чёрная тема", lambda: theme(False))
        button(d, "Белая тема", lambda: theme(True))
        button(d, "Свой цвет панели и рамок", self.color)
        d.addStretch()

        extras.tabs(tabs, cfg, save)
        walls.tab(tabs, cfg, save)

        start = QCheckBox("Запускать вместе с Windows")
        start.setChecked(has_autostart())
        start.toggled.connect(autostart)
        self.layout().addWidget(start)
        self.fill()

    def set(self, key, value):
        cfg[key] = value
        save()

    def fill(self):
        self.list.blockSignals(True)
        self.list.clear()
        for title in windows():
            it = QListWidgetItem(title, self.list)
            it.setCheckState(Qt.Checked if title in cfg["pins"] else Qt.Unchecked)
        self.list.blockSignals(False)

    def pin(self, it):
        title, on = it.text(), it.checkState() == Qt.Checked
        cfg["pins"] = [p for p in cfg["pins"] if p != title] + ([title] if on else [])
        save()
        h = windows().get(title)
        if h:
            topmost(h, on)

    def add(self):
        path, _ = QFileDialog.getOpenFileName(
            self, "Выберите файл", "",
            "Фото и видео (*.png *.jpg *.jpeg *.bmp *.webp *.gif *.mp4 *.mov *.avi *.mkv *.webm *.wmv)")
        if path:
            data = dict(path=path, x=200, y=200, w=320, h=220)
            cfg["widgets"].append(data)
            save()
            desks.append(Desk(data))

    def color(self):
        c = QColorDialog.getColor(QColor("#1f1f1f"), self)
        if c.isValid():
            theme(False)  # цвет панели задач виден только в тёмной теме
            accent(c)

    def closeEvent(self, e):
        e.ignore()
        self.hide()

app = QApplication(sys.argv)
app.setQuitOnLastWindowClosed(False)
lock = QLockFile(QDir.temp().filePath("podokonnik.lock"))
if not lock.tryLock(100):
    sys.exit()

desks = [Desk(d) for d in cfg["widgets"] if os.path.exists(d["path"])]
main, bounce = Main(), Bounce()
panels, pet, zoom = extras.Panels(cfg), extras.Pet(cfg), extras.Zoom(cfg)

def logo():
    pm = QPixmap(256, 256)
    pm.fill(Qt.transparent)
    g = QPainter(pm)
    g.setRenderHint(QPainter.Antialiasing)
    g.scale(0.25, 0.25)
    g.setPen(Qt.NoPen)
    def box(color, x, y, w, h, r):
        g.setBrush(QColor(color))
        g.drawRoundedRect(x, y, w, h, r, r)
    box("#1d2b4a", 0, 0, 1024, 1024, 220)
    box("white", 232, 152, 560, 600, 36)
    box("#8fd3ff", 284, 204, 456, 496, 8)
    box("white", 492, 170, 40, 565, 0)
    box("white", 250, 432, 525, 40, 0)
    box("#ffc86b", 140, 772, 744, 88, 30)
    g.end()
    return QIcon(pm)

app.setWindowIcon(logo())

def repin():
    now = windows()
    for title in cfg["pins"]:
        if title in now:
            topmost(now[title], True)

pins = QTimer()
pins.timeout.connect(repin)
pins.start(3000)

tray = QSystemTrayIcon(logo())
menu = QMenu()
menu.addAction("Открыть", main.show)
menu.addAction("Выход", app.quit)
tray.setContextMenu(menu)
tray.setToolTip("Подоконник")
tray.activated.connect(
    lambda r: main.show() if r == QSystemTrayIcon.Trigger else None)
tray.show()
app.aboutToQuit.connect(bounce.restore)
if "--tray" not in sys.argv:
    main.show()
sys.exit(app.exec())
