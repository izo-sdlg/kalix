"""Tarjeta compacta y reproductor de la isla."""
import math

from PyQt6.QtCore import QPointF, QRectF, QSize, Qt
from PyQt6.QtGui import QColor, QFont, QIcon, QImage, QLinearGradient, QPainter, QPainterPath, QPixmap, QPen, QPolygonF
from PyQt6.QtWidgets import QFrame, QHBoxLayout, QLabel, QProgressBar, QPushButton, QSizePolicy, QVBoxLayout, QWidget

from .tema import icono_vector, pintar_tarjeta_luz


def album_art(data, accent, index):
    image = QImage.fromData(data) if data else QImage()
    if not image.isNull():
        image = image.scaled(330, 330, Qt.AspectRatioMode.KeepAspectRatioByExpanding,
                             Qt.TransformationMode.SmoothTransformation)
        image = image.copy((image.width()-330)//2, (image.height()-330)//2, 330, 330)
        tint = image.scaled(1, 1, transformMode=Qt.TransformationMode.SmoothTransformation).pixelColor(0, 0)
        return QPixmap.fromImage(image), tint
    size = 280
    cover = QPixmap(size, size)
    cover.fill(QColor(accent).darker(270))
    p = QPainter(cover)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    grad = QLinearGradient(0, 0, size, size)
    grad.setColorAt(0, QColor(accent).lighter(145))
    grad.setColorAt(.62, QColor(accent))
    grad.setColorAt(1, QColor(accent).darker(200))
    p.fillRect(cover.rect(), grad)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#ffe2bd"))
    p.drawEllipse(QPointF(192 - index * 37, 82), 31, 31)
    for layer in range(14):
        y = 97 + layer * 12
        wave = QPainterPath(QPointF(-4, size + 5))
        for x in range(-4, size + 6, 4):
            wave.lineTo(x, y + math.sin(x / 65 + layer * .34 + index) * 18 + math.cos(x / 37) * 4)
        wave.lineTo(size + 5, size + 5)
        wave.closeSubpath()
        p.setBrush(QColor(accent).darker(125 + layer * 9))
        p.setPen(QPen(QColor(255, 222, 217, 116), 1.2))
        p.drawPath(wave)
    p.end()
    return cover, QColor(accent)


def transport_icon(action, dark=False):
    pix = QPixmap(40, 40)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    p.scale(2, 2)
    p.setPen(Qt.PenStyle.NoPen)
    p.setBrush(QColor("#101215" if dark else "#faf8fc"))
    if action == "pause":
        for x in (5, 11):
            p.drawRoundedRect(QRectF(x, 4, 3.6, 12), .8, .8)
    else:
        if action == "previous":
            p.translate(20, 0)
            p.scale(-1, 1)
        p.drawPolygon(QPolygonF([QPointF(5, 3.6), QPointF(15, 10), QPointF(5, 16.4)]))
        if action != "play":
            p.drawRoundedRect(QRectF(14.5, 4, 2.2, 12), .7, .7)
    p.end()
    return QIcon(pix)


def tarjeta_luz(painter, shape, box, color):
    pintar_tarjeta_luz(painter, shape, box, color)


class Transport(QPushButton):
    def __init__(self, action, callback, primary=False, parent=None):
        super().__init__(parent)
        self.primary = primary
        self.action = None
        size = 32 if primary else 28
        self.setFixedSize(size, size)
        self.setIconSize(QSize(16, 16))
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        bg, fg = ("#f5f5f7", "#ffffff") if primary else ("rgba(255,255,255,0.10)", "rgba(255,255,255,0.20)")
        self.setStyleSheet(
            f"QPushButton {{background:{bg}; padding:0; border:1px solid rgba(255,255,255,0.12); border-radius:{size//2}px;}}"
            f"QPushButton:hover {{background:{fg};}}"
            "QPushButton:focus {border:1.5px solid rgba(255,255,255,0.55);}"
            "QPushButton:disabled {background:#2b2b33; border-color:transparent;}"
        )
        self.clicked.connect(callback)
        self.set_action(action)

    def set_action(self, action):
        if action == self.action:
            return
        self.action = action
        name = {"previous": "Anterior", "next": "Siguiente", "pause": "Pausar", "play": "Reproducir"}[action]
        self.setAccessibleName(name)
        self.setToolTip(name)
        self.setIcon(transport_icon(action, self.primary))


class MusicCard(QPushButton):
    def __init__(self, open_player, toggle):
        super().__init__()
        self.setMinimumSize(76, 116)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.clicked.connect(open_player)
        self.toggle = Transport("play", toggle, True, self)
        self.art = QPixmap()
        self.tint = QColor("#a27198")
        self.has_track = False
        self.title = self.artist = self.source = ""
        self.fraction = 0.

    def resizeEvent(self, event):
        self.toggle.move(self.width() - 41, self.height() - 43)
        super().resizeEvent(event)

    def display(self, state, art, tint, source, *, has_track):
        self.art, self.title, self.artist, self.source = art, state.title, state.artist, source
        self.tint = tint if has_track else QColor("#8d739b")
        self.has_track = has_track
        self.fraction = state.elapsed / state.duration if state.duration else 0.
        self.toggle.set_action("pause" if state.playing else "play")
        self.toggle.setEnabled(state.toggle)
        self.setAccessibleName(f"Spotify · {state.title} · {state.artist}")
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(box, 16, 16)
        p.setClipPath(shape)
        tarjeta_luz(p, shape, box, self.tint)
        if self.has_track and not self.art.isNull():
            portada = QRectF(box.right() - 49, box.top() + 9, 38, 38)
            recorte = QPainterPath()
            recorte.addRoundedRect(portada, 8, 8)
            p.save()
            p.setClipPath(recorte, Qt.ClipOperation.IntersectClip)
            p.drawPixmap(portada, self.art, QRectF(self.art.rect()))
            p.restore()
        for txt, px, bold, y in ((self.source, 11, True, 23),
                                  (self.title, 19 if self.has_track else 15, True, box.height()-33),
                                  (self.artist, 11, False, box.height()-17)):
            font = QFont("Segoe UI")
            font.setPixelSize(px)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor("#faf9fc"))
            p.drawText(13, int(y), p.fontMetrics().elidedText(txt, Qt.TextElideMode.ElideRight,
                                                             max(1, self.width() - 62)))
        rail = QRectF(13, box.height()-8, max(0, box.width()-26), 2)
        p.fillRect(rail, QColor(255, 255, 255, 66))
        rail.setWidth(rail.width()*min(1., max(0., self.fraction)))
        p.fillRect(rail, QColor("#faf9fc"))
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor("#ddd4ef") if self.hasFocus() else QColor(255, 255, 255, 27))
        p.drawPath(shape)


def music_label(name=""):
    item = QLabel()
    item.setTextFormat(Qt.TextFormat.PlainText)
    item.setObjectName(name)
    return item


class PortadaRedondeada(QLabel):
    """Portada de álbum con esquinas redondeadas nítidas y borde suave."""

    def __init__(self, lado=64, radio=11, parent=None):
        super().__init__(parent)
        self._pix = QPixmap()
        self._radio = radio
        self.setFixedSize(lado, lado)

    def setPixmap(self, pixmap):
        self._pix = pixmap
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHints(QPainter.RenderHint.Antialiasing | QPainter.RenderHint.SmoothPixmapTransform)
        caja = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        ruta = QPainterPath()
        ruta.addRoundedRect(caja, self._radio, self._radio)
        p.save()
        p.setClipPath(ruta)
        if not self._pix.isNull():
            p.drawPixmap(caja, self._pix, QRectF(self._pix.rect()))
        else:
            p.fillPath(ruta, QColor("#1a1a22"))
        p.restore()
        p.setPen(QColor(255, 255, 255, 36))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(ruta)


class MusicPlayer(QFrame):
    def __init__(self, previous, toggle, following, dispositivos=None):
        super().__init__()
        self.tint = QColor("#34242e")
        layout = QVBoxLayout(self)
        layout.setContentsMargins(14, 10, 14, 9)
        layout.setSpacing(6)
        row = QHBoxLayout()
        row.setSpacing(12)
        layout.addLayout(row, 1)
        self.cover = PortadaRedondeada(64, 11)
        row.addWidget(self.cover)
        meta = QVBoxLayout()
        meta.setSpacing(1)
        row.addLayout(meta, 1)
        self.source, self.title, self.artist = [music_label() for _ in range(3)]
        for item, style in (
            (self.source, "font-size:10px; font-weight:600; color:rgba(255,255,255,0.68);"),
            (self.title, "font-size:17px; font-weight:700; color:#ffffff;"),
            (self.artist, "font-size:12px; color:rgba(255,255,255,0.78);"),
        ):
            item.setStyleSheet(style)
            item.setSizePolicy(QSizePolicy.Policy.Ignored, QSizePolicy.Policy.Preferred)
            meta.addWidget(item)
        self.buttons = [Transport("previous", previous), Transport("play", toggle, True), Transport("next", following)]
        for b in self.buttons:
            row.addWidget(b)
        bar = QHBoxLayout()
        bar.setSpacing(8)
        self.elapsed, self.total = music_label(), music_label()
        self.progress = QProgressBar()
        self.progress.setTextVisible(False)
        self.progress.setRange(0, 1000)
        self.progress.setFixedHeight(4)
        self.progress.setAccessibleName("Progreso de la canción")
        self.progress.setStyleSheet(
            "QProgressBar {background:rgba(255,255,255,0.22); border:0; border-radius:2px;}"
            "QProgressBar::chunk {background:#ffffff; border-radius:2px;}"
        )
        for item in (self.elapsed, self.total):
            item.setStyleSheet("font: 600 10px 'Consolas', monospace; color:rgba(255,255,255,0.75);")
        bar.addWidget(self.elapsed)
        bar.addWidget(self.progress, 1)
        bar.addWidget(self.total)
        if dispositivos is not None:
            self.dispositivos = QPushButton("Dispositivos")
            self.dispositivos.setIcon(icono_vector("dispositivos", "#e4e4ec", tam=14))
            self.dispositivos.setIconSize(QSize(14, 14))
            self.dispositivos.setCursor(Qt.CursorShape.PointingHandCursor)
            self.dispositivos.setStyleSheet(
                "QPushButton {background:rgba(0,0,0,0.34); border:1px solid rgba(255,255,255,0.16); "
                "border-radius:9px; padding:4px 10px; font-size:11px; color:#f5f5f7;}"
                "QPushButton:hover {background:rgba(255,255,255,0.14);}"
            )
            self.dispositivos.setAccessibleName("Elegir dispositivo de Spotify")
            self.dispositivos.clicked.connect(dispositivos)
            bar.addWidget(self.dispositivos)
        layout.addLayout(bar)
        self._art_key = None

    def display(self, state, art, tint, source):
        self.tint = tint
        if art.cacheKey() != self._art_key:
            self._art_key = art.cacheKey()
            self.cover.setPixmap(art.scaled(self.cover.size(), transformMode=Qt.TransformationMode.SmoothTransformation))
        self.source.setText(source)
        self.title.setText(state.title)
        self.artist.setText(state.artist)
        self.setToolTip(f"{state.title} · {state.artist}")
        self.buttons[1].set_action("pause" if state.playing else "play")
        for b, enabled in zip(self.buttons, (state.previous, state.toggle, state.next)):
            b.setEnabled(enabled)
        for widget, value in ((self.elapsed, state.elapsed), (self.total, state.duration)):
            m, s = divmod(int(value), 60)
            widget.setText(f"{m}:{s:02d}" if state.duration else "–")
        self.progress.setValue(int(1000 * state.elapsed / state.duration) if state.duration else 0)
        self.update()

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        shape.addRoundedRect(box, 13, 13)
        tarjeta_luz(p, shape, box, self.tint)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QColor(255, 255, 255, 38))
        p.drawPath(shape)
