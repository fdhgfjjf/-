import asyncio, ctypes, os, threading, time, webbrowser, winreg
from PySide6.QtCore import Qt, QTimer, QPoint, QRect, QBuffer
from PySide6.QtGui import QPainter, QColor, QImage, QPolygon, QPen, QCursor
from PySide6.QtWidgets import *

FLAGS = Qt.FramelessWindowHint | Qt.Tool | Qt.WindowStaysOnTopHint | Qt.WindowDoesNotAcceptFocus
DARK = "QWidget{background:#000;color:#fff} QPushButton{border:0;font-size:18px;padding:4px 10px}"

def screen():
    return QApplication.primaryScreen()

# ---------- значки на панели задач ----------
class Zoom(QLabel):
    def __init__(self, cfg):
        super().__init__(None, FLAGS | Qt.WindowTransparentForInput)
        import uiautomation
        self.auto, self.cfg, self.last = uiautomation, cfg, None
        self.setStyleSheet("background:#222;border:2px solid #4cc2ff;border-radius:8px")
        self.setAlignment(Qt.AlignCenter)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(100)

    def tick(self):
        p, area = QCursor.pos(), screen().availableGeometry()
        if not self.cfg.get("zoom") or p.y() <= area.bottom():
            self.last = None
            self.hide()
            return
        try:
            c = self.auto.ControlFromCursor()
            r, kind = c.BoundingRectangle, c.ControlTypeName
        except Exception:
            return
        k = screen().devicePixelRatio()
        box = QRect(int(r.left / k), int(r.top / k), int(r.width() / k), int(r.height() / k))
        if kind != "ButtonControl" or box.width() > 200 or box == self.last:
            return
        self.last = box
        pic = screen().grabWindow(0, box.x(), box.y(), box.width(), box.height())
        w, h = int(box.width() * 1.4), int(box.height() * 1.4)
        pic = pic.scaled(int(w * k), int(h * k), Qt.KeepAspectRatio, Qt.SmoothTransformation)
        pic.setDevicePixelRatio(k)
        self.setPixmap(pic)
        self.setGeometry(box.center().x() - w // 2, area.bottom() - h - 4, w, h)
        self.show()

# ---------- музыка и видео ----------
class Media:
    def __init__(self):
        self.text, self.cmd = "", None
        threading.Thread(target=lambda: asyncio.run(self.loop()), daemon=True).start()

    async def loop(self):
        from winrt.windows.media.control import (
            GlobalSystemMediaTransportControlsSessionManager as Manager)
        manager = await Manager.request_async()
        while True:
            try:
                s = manager.get_current_session()
                cmd, self.cmd = self.cmd, None
                if s and cmd:
                    await getattr(s, cmd)()
                if s:
                    i = await s.try_get_media_properties_async()
                    self.text = " — ".join(x for x in (i.artist, i.title) if x)
                else:
                    self.text = ""
            except Exception:
                self.text = ""
            await asyncio.sleep(0.4)

class Panels:
    """Таблетка сверху и плеер в правом нижнем углу."""
    def __init__(self, cfg):
        self.cfg, self.media = cfg, Media()
        self.pill = QLabel()
        self.pill.setWindowFlags(FLAGS)
        self.pill.setAlignment(Qt.AlignCenter)
        self.pill.setStyleSheet("background:#000;color:#fff;border-radius:17px;padding:0 16px")
        self.player = QWidget(None, FLAGS)
        self.player.setStyleSheet(DARK)
        row = QHBoxLayout(self.player)
        for text, cmd in (("⏮", "try_skip_previous_async"),
                          ("⏯", "try_toggle_play_pause_async"),
                          ("⏭", "try_skip_next_async")):
            b = QPushButton(text)
            b.clicked.connect(lambda _, c=cmd: setattr(self.media, "cmd", c))
            row.addWidget(b)
        self.timer = QTimer()
        self.timer.timeout.connect(self.tick)
        self.timer.start(400)

    def tick(self):
        a = screen().availableGeometry()
        text = self.pill.fontMetrics().elidedText(self.media.text, Qt.ElideRight, 360)
        self.pill.setVisible(bool(self.cfg.get("pill") and text))
        self.pill.setText("♪ " + text)
        w = self.pill.fontMetrics().horizontalAdvance(self.pill.text()) + 40
        self.pill.setGeometry(a.center().x() - w // 2, a.top() + 6, w, 34)
        self.player.setVisible(bool(self.cfg.get("player")))
        self.player.adjustSize()
        self.player.move(a.right() - self.player.width() - 12,
                         a.bottom() - self.player.height() - 12)

# ---------- пиксельный питомец ----------
CAT = ["..X......X..",
       "..XX....XX..",
       "..XXXXXXXX..",
       "..XOXXXXOX..",
       "..XXXPPXXX..",
       "X..XXXXXX...",
       "X.XXXXXXXX..",
       "XXXXXXXXXX..",
       "...XX..XX..."]

class Pet(QWidget):
    def __init__(self, cfg):
        super().__init__(None, FLAGS)
        self.cfg, self.x_, self.step, self.happy = cfg, 100, 2, 0
        self.setAttribute(Qt.WA_TranslucentBackground)
        self.setMouseTracking(True)
        self.resize(72, 72)
        self.timer = QTimer(self)
        self.timer.timeout.connect(self.tick)
        self.timer.start(80)

    def tick(self):
        self.setVisible(bool(self.cfg.get("pet")))
        a = screen().availableGeometry()
        if time.monotonic() > self.happy:
            self.x_ += self.step
            if not a.left() < self.x_ < a.right() - 72:
                self.step = -self.step
        self.move(self.x_, a.bottom() - 71)
        self.update()

    def mouseMoveEvent(self, e):
        self.happy = time.monotonic() + 1.5

    def paintEvent(self, e):
        p, happy = QPainter(self), time.monotonic() < self.happy
        # почти прозрачный фон, чтобы мышь ловилась по всему квадрату
        p.fillRect(self.rect(), QColor(0, 0, 0, 1))
        for y, line in enumerate(CAT):
            for x, ch in enumerate(line):
                if ch != ".":
                    color = {"X": "#000", "P": "#ff7aa8",
                             "O": "#000" if happy else "#ffe14d"}[ch]
                    col = x if self.step > 0 else 11 - x
                    p.fillRect(col * 6, 18 + y * 6, 6, 6, QColor(color))
        if happy:
            p.setPen(QColor("#ff4d7d"))
            p.drawText(self.rect(), Qt.AlignTop | Qt.AlignHCenter, "♥ ♥ ♥")

# ---------- курсоры ----------
def make_cursor(fill, edge, name):
    img = QImage(32, 32, QImage.Format_ARGB32)
    img.fill(Qt.transparent)
    p = QPainter(img)
    p.setRenderHint(QPainter.Antialiasing)
    p.setBrush(QColor(fill))
    p.setPen(QPen(QColor(edge), 2))
    pts = [(1, 1), (1, 24), (7, 18), (12, 29), (17, 27), (12, 17), (21, 17)]
    p.drawPolygon(QPolygon([QPoint(*xy) for xy in pts]))
    p.end()
    buf = QBuffer()
    buf.open(QBuffer.WriteOnly)
    img.save(buf, "ICO")
    data = bytearray(buf.data().data())
    data[2] = 2                        # тип файла: курсор
    data[10:14] = bytes([1, 0, 1, 0])  # активная точка (1, 1)
    path = os.path.join(os.environ["APPDATA"], f"podokonnik_{name}.cur")
    with open(path, "wb") as f:
        f.write(data)
    return path

def set_cursor(role, path):
    key = r"Control Panel\Cursors"
    with winreg.OpenKey(winreg.HKEY_CURRENT_USER, key, 0, winreg.KEY_SET_VALUE) as k:
        winreg.SetValueEx(k, role, 0, winreg.REG_EXPAND_SZ, path)
    ctypes.windll.user32.SystemParametersInfoW(0x57, 0, None, 3)

def tabs(widget, cfg, save):
    page = QWidget()
    box = QVBoxLayout(page)
    for key, label in (("zoom", "Увеличивать значки на панели задач"),
                       ("pill", "Таблетка сверху"), ("player", "Плеер в углу"),
                       ("pet", "Пиксельный котик")):
        c = QCheckBox(label)
        c.setChecked(cfg.get(key, False))
        c.toggled.connect(lambda v, k=key: (cfg.__setitem__(k, v), save()))
        box.addWidget(c)
    box.addStretch()
    widget.addTab(page, "Украшения")

    page = QWidget()
    box = QVBoxLayout(page)

    def button(text, fn):
        b = QPushButton(text)
        b.clicked.connect(lambda _: fn())
        box.addWidget(b)

    for text, fill, edge in (("Чёрный", "#000", "#fff"), ("Белый", "#fff", "#000"),
                             ("Неоновый", "#000", "#00ffd5"), ("Розовый", "#ff7aa8", "#fff")):
        button(text, lambda f=fill, e=edge, n=text: set_cursor("Arrow", make_cursor(f, e, n)))

    def pick(role):
        path, _ = QFileDialog.getOpenFileName(page, "Курсор", "", "Курсоры (*.cur *.ani)")
        if path:
            set_cursor(role, os.path.normpath(path))

    for role, text in (("Arrow", "стрелка"), ("Hand", "рука"), ("Wait", "ожидание")):
        button(f"Из файла: {text}", lambda r=role: pick(r))
    for name, url in (("Bibata", "https://sourceforge.net/projects/bibata-cursor.mirror/"),
                      ("как в macOS", "https://github.com/ful1e5/apple_cursor")):
        button(f"Скачать популярные: {name}", lambda u=url: webbrowser.open(u))
    button("Вернуть обычные", lambda: [set_cursor(r, "") for r in ("Arrow", "Hand", "Wait")])
    widget.addTab(page, "Курсор")
