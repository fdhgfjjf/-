"""Обои: библиотека, конструктор, лёгкая анимация позади значков."""
import ctypes, math, os, random
from ctypes import wintypes as W
from PySide6.QtCore import Qt, QTimer, QPointF, QSize
from PySide6.QtGui import QPainter, QColor, QImage, QPixmap, QIcon, QLinearGradient, QPolygonF
from PySide6.QtWidgets import *

u = ctypes.windll.user32
for f in (u.FindWindowW, u.FindWindowExW, u.GetForegroundWindow):
    f.restype = W.HWND
u.FindWindowExW.argtypes = [W.HWND, W.HWND, W.LPCWSTR, W.LPCWSTR]
u.SetParent.argtypes = [W.HWND, W.HWND]

STYLES = ["Градиент", "Горы", "Звёзды", "Пузыри", "Снег", "Волны"]
LIBRARY = [("Ночь", "Звёзды", "#050816", "#1b2a5a"), ("Закат", "Горы", "#ff7e5f", "#3a1c71"),
           ("Океан", "Волны", "#021b3a", "#0f8fb3"), ("Зима", "Снег", "#1f3550", "#8fb3d9"),
           ("Лава", "Пузыри", "#1a0000", "#c2410c"), ("Лес", "Горы", "#a8e6cf", "#0b3d2e"),
           ("Чёрные", "Градиент", "#000000", "#1c1c1c"), ("Розовые", "Пузыри", "#ffb6d5", "#8e54e9")]

def paint(p, w, h, style, c1, c2, t):
    g = QLinearGradient(0, 0, 0, h)
    g.setColorAt(0, QColor(c1))
    g.setColorAt(1, QColor(c2))
    p.fillRect(0, 0, w, h, g)
    p.setRenderHint(QPainter.Antialiasing)
    p.setPen(Qt.NoPen)
    rnd = random.Random(7)
    if style in ("Звёзды", "Пузыри", "Снег"):
        for _ in range(90 if style != "Пузыри" else 35):
            x, y, s = rnd.random() * w, rnd.random() * h, rnd.random()
            alpha, r = 200, 1 + s * w / 700
            if style == "Звёзды":
                alpha = int(130 + 120 * math.sin(t * 2 + s * 40))
            elif style == "Снег":
                y = (y + t * h * (0.02 + s * 0.04)) % h
            else:
                y, r, alpha = (y - t * h * (0.01 + s * 0.03)) % h, r * 8, 50
            p.setBrush(QColor(255, 255, 255, max(0, alpha)))
            p.drawEllipse(QPointF(x, y), r, r)
    elif style in ("Волны", "Горы"):
        for i in range(3):
            base = h * (0.55 + i * 0.13)
            pts = [QPointF(0, h)]
            for k in range(41):
                x = w * k / 40
                if style == "Волны":
                    y = base + h * 0.04 * math.sin(k / 4 + t * (1 + i * 0.4) + i * 2)
                else:
                    y = base - rnd.random() * h * 0.18
                pts.append(QPointF(x, y))
            pts.append(QPointF(w, h))
            p.setBrush(QColor(0, 0, 0, 60 + i * 35))
            p.drawPolygon(QPolygonF(pts))

def image(w, h, style, c1, c2):
    img = QImage(w, h, QImage.Format_RGB32)
    p = QPainter(img)
    paint(p, w, h, style, c1, c2, 0)
    p.end()
    return img

def set_wallpaper(path):
    u.SystemParametersInfoW(20, 0, os.path.normpath(path), 3)

class Live(QWidget):
    """15 кадров в секунду; замирает, когда окно развёрнуто на весь экран."""
    def __init__(self, data):
        super().__init__(None, Qt.FramelessWindowHint | Qt.Tool)
        self.data, self.t = data, 0.0
        self.attach()
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(66)

    def attach(self):
        hwnd = W.HWND(int(self.winId()))
        progman = u.FindWindowW("Progman", None)
        u.SendMessageTimeoutW(progman, 0x052C, 0, 0, 0, 1000, None)
        icons = u.FindWindowExW(progman, None, "SHELLDLL_DefView", None)
        parent = progman
        if not icons:  # старые версии: значки лежат в одном из WorkerW
            top = u.FindWindowExW(None, None, "WorkerW", None)
            while top and not u.FindWindowExW(top, None, "SHELLDLL_DefView", None):
                top = u.FindWindowExW(None, top, "WorkerW", None)
            parent = u.FindWindowExW(None, top, "WorkerW", None) or progman
        self.show()
        u.SetParent(hwnd, parent)
        if icons:  # Windows 11 24H2: кладём окно сразу под значки
            u.SetWindowLongW(hwnd, -20, u.GetWindowLongW(hwnd, -20) | 0x80000)
            u.SetLayeredWindowAttributes(hwnd, 0, 255, 2)
        u.SetWindowPos(hwnd, W.HWND(icons or 0), -u.GetSystemMetrics(76), -u.GetSystemMetrics(77),
                       u.GetSystemMetrics(0), u.GetSystemMetrics(1), 0x10)

    def tick(self):
        if not u.IsZoomed(u.GetForegroundWindow()):
            self.t += 0.066
            self.update()

    def paintEvent(self, e):
        p = QPainter(self)
        paint(p, self.width(), self.height(), *self.data, self.t)

live = []

def stop():
    while live:
        w = live.pop()
        w.timer.stop()
        w.close()
        w.deleteLater()

def tab(widget, cfg, save):
    page = QWidget()
    box = QVBoxLayout(page)
    lib = QListWidget()
    lib.setViewMode(QListView.IconMode)
    lib.setIconSize(QSize(96, 54))
    lib.setMovement(QListView.Static)
    lib.setResizeMode(QListView.Adjust)
    for name, style, c1, c2 in LIBRARY:
        item = QListWidgetItem(QIcon(QPixmap.fromImage(image(320, 180, style, c1, c2))), name, lib)
        item.setData(Qt.UserRole, [style, c1, c2])
    box.addWidget(QLabel("Библиотека (или соберите свои ниже)"))
    box.addWidget(lib)
    colors = ["#101030", "#7040c0"]
    style = QComboBox()
    style.addItems(STYLES)
    box.addWidget(style)
    moving = QCheckBox("Анимированные (для звёзд, пузырей, снега и волн)")
    box.addWidget(moving)

    def button(layout, text, fn):
        b = QPushButton(text)
        b.clicked.connect(lambda _: fn())
        layout.addWidget(b)

    def pick(i):
        c = QColorDialog.getColor(QColor(colors[i]), page)
        if c.isValid():
            colors[i] = c.name()

    def apply(data):
        stop()
        size = QApplication.primaryScreen()
        k = size.devicePixelRatio()
        path = os.path.join(os.environ["APPDATA"], "podokonnik_wall.png")
        image(int(size.size().width() * k), int(size.size().height() * k), *data).save(path)
        set_wallpaper(path)
        cfg["live"] = data if moving.isChecked() and data[0] not in ("Градиент", "Горы") else None
        save()
        if cfg["live"]:
            live.append(Live(data))

    def photo():
        path, _ = QFileDialog.getOpenFileName(page, "Фото", "", "Фото (*.jpg *.jpeg *.png *.bmp)")
        if path:
            stop()
            cfg["live"] = None
            save()
            set_wallpaper(path)

    lib.itemClicked.connect(lambda i: apply(i.data(Qt.UserRole)))
    row = QHBoxLayout()
    box.addLayout(row)
    button(row, "Верхний цвет", lambda: pick(0))
    button(row, "Нижний цвет", lambda: pick(1))
    button(box, "Поставить свои обои", lambda: apply([style.currentText(), *colors]))
    button(box, "Обои из своего фото", photo)
    widget.addTab(page, "Обои")
    if cfg.get("live"):
        moving.setChecked(True)
        live.append(Live(cfg["live"]))
