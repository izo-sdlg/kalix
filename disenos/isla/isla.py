"""Vista previa autónoma. Sus preferencias se guardan aparte de las de Kalix."""
import math
import sys
import time
from dataclasses import replace
from pathlib import Path

from PyQt6.QtCore import QEasingCurve, QEvent, QPoint, QPointF, QRect, QRectF, QSettings, QSize, Qt, QTime, QTimer, QVariantAnimation, pyqtSignal
from PyQt6.QtGui import QColor, QCursor, QFont, QFontMetrics, QInputDevice, QLinearGradient, QPainter, QPainterPath, QPen, QPixmap, QRadialGradient
from PyQt6.QtWidgets import (
    QApplication, QComboBox, QDialog, QDialogButtonBox, QFrame,
    QHBoxLayout, QLabel, QListWidget, QMenu, QMessageBox, QPushButton, QSlider,
    QVBoxLayout, QWidget,
)

if __package__:
    from .audio_apps import AudioMonitor, dance_strength
    from .detalles_ui import PanelDetalleIsla
    from .escena_aplausos import EscenaAplausos
    from .expresiones import ReaccionOjos, SEGUNDOS_SIESTA, inactividad_sesion
    from .musica_ui import MusicCard, MusicPlayer, Transport, album_art
    from .spotify import SpotifySession, Track
    from .transiciones import CambioDeVista, PilaAnimada
    from .tema import (
        ESTILO_OBSIDIANA, OBSIDIANA, Interruptor, PulsoEstado, TarjetaLuz,
        dibujar_icono, icono_vector, pintar_tarjeta_luz,
    )
else:
    from audio_apps import AudioMonitor, dance_strength
    from detalles_ui import PanelDetalleIsla
    from escena_aplausos import EscenaAplausos
    from expresiones import ReaccionOjos, SEGUNDOS_SIESTA, inactividad_sesion
    from musica_ui import MusicCard, MusicPlayer, Transport, album_art
    from spotify import SpotifySession, Track
    from transiciones import CambioDeVista, PilaAnimada
    from tema import (
        ESTILO_OBSIDIANA, OBSIDIANA, Interruptor, PulsoEstado, TarjetaLuz,
        dibujar_icono, icono_vector, pintar_tarjeta_luz,
    )

TRACKS = [
    ("Mar de fondo", "Luna Sur", "#d47383", "#402135"),
    ("Luz oblicua", "Casa Índigo", "#af92ea", "#352654"),
    ("Costa lenta", "Bruma", "#74b6ac", "#193937"),
]
STATES = ("En reposo", "Escuchando", "Trabajando", "Hablando", "Listo")
STYLE = ESTILO_OBSIDIANA

CARD_ICONS = {
    "Enfoque": "enfoque",
    "Archivos": "archivos",
    "Portapapeles": "portapapeles",
    "Copiados": "portapapeles",
    "Bandeja": "bandeja",
    "Equipo": "equipo",
    "Volumen": "volumen",
    "Modo juego": "juego",
}


def label(text="", name=""):
    widget = QLabel(text)
    widget.setTextFormat(Qt.TextFormat.PlainText)
    widget.setObjectName(name)
    return widget


def button(text, action, icon_name=None, icon_color="#c4c4d0"):
    b = QPushButton(text)
    b.setCursor(Qt.CursorShape.PointingHandCursor)
    if icon_name:
        b.setIcon(icono_vector(icon_name, icon_color, tam=15))
        b.setIconSize(QSize(15, 15))
    b.clicked.connect(action)
    return b


def _dibujar_corazon(painter, cx, cy, radio, color):
    path = QPainterPath()
    r = radio
    path.moveTo(cx, cy + r * 0.85)
    path.cubicTo(cx - r * 1.45, cy - r * 0.05, cx - r * 0.95, cy - r * 1.18, cx, cy - r * 0.32)
    path.cubicTo(cx + r * 0.95, cy - r * 1.18, cx + r * 1.45, cy - r * 0.05, cx, cy + r * 0.85)
    painter.setPen(Qt.PenStyle.NoPen)
    painter.setBrush(color)
    painter.drawPath(path)


def _dibujar_espiral(painter, cx, cy, radio, fase, color):
    path = QPainterPath()
    pasos = 26
    for i in range(pasos + 1):
        frac = i / pasos
        ang = fase + frac * 3.1 * math.pi
        r = radio * frac
        pt = QPointF(cx + math.cos(ang) * r, cy + math.sin(ang) * r)
        if i == 0:
            path.moveTo(pt)
        else:
            path.lineTo(pt)
    painter.setPen(QPen(color, 1.45, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
    painter.setBrush(Qt.BrushStyle.NoBrush)
    painter.drawPath(path)


def eyes(painter, center, state, blink=False, beat=False, strength=0.0, reaccion=None,
         *, blanco=False, halo_azul=False, corazones=False, halo_color=None):
    painter.save()
    painter.translate(center)
    nombre_reaccion = reaccion.nombre if reaccion and reaccion.nombre else ""
    t_reaccion = reaccion.progreso() if nombre_reaccion else 0.0
    if nombre_reaccion:
        reaccion.transformar(painter)
        blink = False
        if state == 4:
            state = 0
    if strength:
        phase = time.monotonic() * 8
        painter.translate(math.sin(phase) * 3 * strength, -abs(math.cos(phase)) * 3.5 * strength)
        painter.rotate(math.sin(phase) * 13 * strength)
        painter.scale(1 + .14 * strength, 1 - .1 * strength)
    painter.setPen(Qt.PenStyle.NoPen)

    mostrar_corazon = corazones or (nombre_reaccion == "regreso" and 0.22 < t_reaccion < 0.66)
    mostrar_espiral = nombre_reaccion == "mareo"
    mostrar_sueno = nombre_reaccion == "siesta" and t_reaccion >= 0.72
    mostrar_guino = nombre_reaccion == "guiño"

    color = QColor("white" if blanco or halo_azul else "#f6f8ff")
    if mostrar_corazon:
        color = QColor("#ff79a8")
    elif mostrar_espiral:
        color = QColor("#d5b6ff")

    halo = (255, 255, 255) if blanco else (240, 248, 255)
    radio = 8.
    if halo_color is not None:
        hc = QColor(halo_color)
        halo = (hc.red(), hc.green(), hc.blue())
        radio = 11.
    elif mostrar_corazon:
        halo = (255, 118, 168)
        radio = 11.
    elif mostrar_espiral:
        halo = (186, 144, 255)
        radio = 11.
    elif halo_azul:
        halo = (126, 190, 255)
        radio = 11.5

    for index, x in enumerate((-7, 7)):
        y = -1.5 * beat if index else 0
        height = 12 if state == 1 else 8.4
        if state == 2:
            height = 5.4 if index == 0 else 9.2
        elif state == 3:
            height -= 3.4 * beat
        height += (2 - height) * blink
        rect = QRectF(x - 2.7, y - height / 2, 5.4, height)
        glow = QRadialGradient(QPointF(x, y), radio)
        glow.setColorAt(0, QColor(*halo, 95))
        if halo_azul or halo_color is not None or mostrar_corazon or mostrar_espiral:
            glow.setColorAt(.48, QColor(*halo, 56))
        glow.setColorAt(1, QColor(*halo, 0))
        painter.setBrush(glow)
        painter.drawEllipse(QPointF(x, y), radio, radio)

        if mostrar_sueno:
            # Párpado cerrado curvo y delgado (<= 2px vertical en el centro)
            painter.setPen(QPen(color, 1.65, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(x - 3.6, -2.5, 7.2, 4.4), 195 * 16, 150 * 16)
            painter.setPen(Qt.PenStyle.NoPen)
        elif mostrar_espiral:
            fase = time.monotonic() * 11.0 * (1 if index == 0 else -1)
            _dibujar_espiral(painter, x, y, 4.1, fase, color)
        elif mostrar_corazon:
            _dibujar_corazon(painter, x, y, 3.8, color)
        elif mostrar_guino and index == 1:
            painter.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(x - 3.6, -1.8, 7.2, 5.6), 15 * 16, 150 * 16)
            painter.setPen(Qt.PenStyle.NoPen)
        elif state == 4 and blink < .15:
            painter.setPen(QPen(color, 2.0, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            painter.setBrush(Qt.BrushStyle.NoBrush)
            painter.drawArc(QRectF(x - 3.5, -2, 7, 7), 10 * 16, 160 * 16)
            painter.setPen(Qt.PenStyle.NoPen)
        else:
            painter.setBrush(color)
            painter.drawRoundedRect(rect, 2.7, 2.7)
    painter.restore()


class CabeceraOjos(QWidget):
    """Zona central arrastrable de la cabecera que mantiene los ojos de Kalix como ancla."""

    def __init__(self, island):
        super().__init__(island)
        self.island = island
        self.setMinimumSize(64, 24)
        self.setMaximumHeight(26)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        isla = self.island
        centro = QPointF(self.width() / 2.0, self.height() / 2.0)
        halo_c = None
        if isla.state == 1:
            halo_c = "#5eb6ff"
        elif isla.state == 2 or isla._trabajo_activo:
            halo_c = _colores_trabajo(isla._trabajo_categoria)[0]
        elif isla._trabajo_listo or (isla.state == 4 and isla.notice):
            halo_c = "#4fd18b"
        eyes(
            p, centro, isla.estado_ojos(),
            blink=isla.motion and isla.blink,
            beat=isla._compas_ojos(),
            strength=isla.level * 0.7,
            reaccion=None,
            halo_azul=halo_c is None,
            halo_color=halo_c,
        )


_COLORES_TRABAJO = {
    "agente": ("#e69f45", "#ffd18a"),
    "trabajando": ("#e69f45", "#ffd18a"),
    "pensando": ("#5ec4a8", "#9bf0d8"),
    "descarga": ("#5eb6ff", "#a8d8ff"),
    "cola": ("#9e8cff", "#d1c6ff"),
    "listo": ("#4fd18b", "#b8fbd4"),
}


def _colores_trabajo(categoria):
    return _COLORES_TRABAJO.get(categoria, _COLORES_TRABAJO["agente"])


def _fuente_muesca(tam=11, peso=QFont.Weight.Normal, *, mono=False, tracking=0.0):
    """Tipografía limpia y nítida (Segoe UI Variable Semibold / Cascadia Mono SemiBold)."""
    f = QFont()
    if mono:
        f.setFamilies(["Cascadia Mono SemiBold", "Cascadia Mono", "Consolas"])
    else:
        f.setFamilies(["Segoe UI Variable Text Semibold", "Segoe UI Semibold", "Segoe UI"])
    f.setPixelSize(tam)
    f.setWeight(peso)
    f.setStyleStrategy(QFont.StyleStrategy.PreferAntialias)
    f.setHintingPreference(QFont.HintingPreference.PreferVerticalHinting)
    if tracking:
        f.setLetterSpacing(QFont.SpacingType.AbsoluteSpacing, tracking)
    return f


def _dibujar_barra_progreso(p, rect, valor, color, color_claro, fase=0.0, *, shimmer_t=-1.0):
    """Pinta una barra fina de 3 px con resplandor exterior, pista y relleno o haz."""
    if rect.width() <= 4 or rect.height() <= 0:
        return
    p.save()
    p.setPen(Qt.PenStyle.NoPen)
    c_base = QColor(color)
    c_claro = QColor(color_claro)

    # Resplandor suave exterior detrás del tramo activo (como box-shadow en la maqueta).
    if valor < 0:
        ancho_haz = max(24.0, rect.width() * 0.38)
        ciclo = fase % 1.0
        x0 = rect.left() - ancho_haz + ciclo * (rect.width() + ancho_haz * 2.0)
        gx_ini = max(rect.left(), x0)
        gx_fin = min(rect.right(), x0 + ancho_haz)
    else:
        frac = max(0.0, min(1.0, float(valor) / 100.0))
        ancho = rect.width() * frac
        gx_ini = rect.left()
        gx_fin = rect.left() + ancho

    if gx_fin - gx_ini > 2.0:
        gcx = (gx_ini + gx_fin) / 2.0
        gcy = rect.center().y()
        grx = max(18.0, (gx_fin - gx_ini) * 0.62)
        p.save()
        p.translate(gcx, gcy)
        p.scale(1.0, 0.24)
        glow_bar = QRadialGradient(QPointF(0.0, 0.0), grx)
        glow_bar.setColorAt(0.0, QColor(c_base.red(), c_base.green(), c_base.blue(), 110))
        glow_bar.setColorAt(0.55, QColor(c_base.red(), c_base.green(), c_base.blue(), 38))
        glow_bar.setColorAt(1.0, QColor(c_base.red(), c_base.green(), c_base.blue(), 0))
        p.setBrush(glow_bar)
        p.drawEllipse(QPointF(0.0, 0.0), grx, grx)
        p.restore()

    radio = rect.height() / 2.0
    pista = QPainterPath()
    pista.addRoundedRect(rect, radio, radio)
    p.fillPath(pista, QColor(255, 255, 255, 38))
    p.setClipPath(pista, Qt.ClipOperation.IntersectClip)

    if valor < 0:
        grad = QLinearGradient(x0, rect.top(), x0 + ancho_haz, rect.top())
        c_cero = QColor(c_base)
        c_cero.setAlpha(0)
        grad.setColorAt(0.0, c_cero)
        grad.setColorAt(0.35, c_base)
        grad.setColorAt(0.68, c_claro)
        grad.setColorAt(1.0, c_cero)
        p.fillRect(QRectF(x0, rect.top(), ancho_haz, rect.height()), grad)
    else:
        if ancho > 0.5:
            lleno = QRectF(rect.left(), rect.top(), ancho, rect.height())
            grad = QLinearGradient(lleno.left(), lleno.top(), lleno.right(), lleno.top())
            grad.setColorAt(0.0, c_base)
            grad.setColorAt(1.0, c_claro)
            p.setBrush(grad)
            p.drawRoundedRect(lleno, radio, radio)

    if 0.0 <= shimmer_t <= 1.0:
        ancho_brillo = rect.width() * 0.48
        sx = rect.left() - ancho_brillo + shimmer_t * (rect.width() + ancho_brillo * 2.0)
        brillo = QLinearGradient(sx, rect.top(), sx + ancho_brillo, rect.top())
        brillo.setColorAt(0.0, QColor(255, 255, 255, 0))
        brillo.setColorAt(0.5, QColor(255, 255, 255, 230))
        brillo.setColorAt(1.0, QColor(255, 255, 255, 0))
        p.fillRect(QRectF(sx, rect.top(), ancho_brillo, rect.height()), brillo)

    p.restore()


def _dibujar_ojos_progreso(p, centro, color, *, listo=False, pulso_izq=0.0):
    """Ojos estilizados y cercanos para la barra de progreso (trabajando o felices en Listo)."""
    p.save()
    p.translate(centro)
    c_halo = QColor(color)
    p.setPen(Qt.PenStyle.NoPen)

    if listo:
        for x in (-5.3, 5.3):
            glow = QRadialGradient(QPointF(x, 0.0), 9.5)
            glow.setColorAt(0.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 105))
            glow.setColorAt(0.55, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 42))
            glow.setColorAt(1.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 0))
            p.setBrush(glow)
            p.drawEllipse(QPointF(x, 0.0), 9.5, 9.5)
            p.setPen(QPen(QColor("#ffffff"), 2.05, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
            p.setBrush(Qt.BrushStyle.NoBrush)
            p.drawArc(QRectF(x - 3.7, -2.0, 7.4, 5.8), 12 * 16, 156 * 16)
            p.setPen(Qt.PenStyle.NoPen)
    else:
        alt_izq = 5.4 * (1.0 - 0.14 * pulso_izq)
        for x, alt in ((-5.4, alt_izq), (5.4, 9.2)):
            glow = QRadialGradient(QPointF(x, 0.0), 9.5)
            glow.setColorAt(0.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 105))
            glow.setColorAt(0.55, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 42))
            glow.setColorAt(1.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 0))
            p.setBrush(glow)
            p.drawEllipse(QPointF(x, 0.0), 9.5, 9.5)
            p.setBrush(QColor("#ffffff"))
            p.drawRoundedRect(QRectF(x - 2.5, -alt / 2.0, 5.0, alt), 2.5, 2.5)
    p.restore()


def _dibujar_check_listo(p, centro, radio, avance=1.0):
    """Dibuja un círculo esmeralda con un check que se traza progresivamente."""
    t = max(0.0, min(1.0, float(avance)))
    p.save()
    p.setBrush(QColor(79, 209, 139, 54))
    p.setPen(QPen(QColor(79, 209, 139, 210), 1.15))
    p.drawEllipse(centro, radio, radio)

    p1 = QPointF(centro.x() - radio * 0.42, centro.y() + radio * 0.05)
    p2 = QPointF(centro.x() - radio * 0.10, centro.y() + radio * 0.36)
    p3 = QPointF(centro.x() + radio * 0.45, centro.y() - radio * 0.30)

    trazo = QPainterPath(p1)
    if t <= 0.42:
        k = t / 0.42
        trazo.lineTo(QPointF(p1.x() + (p2.x() - p1.x()) * k, p1.y() + (p2.y() - p1.y()) * k))
    else:
        trazo.lineTo(p2)
        k = (t - 0.42) / 0.58
        trazo.lineTo(QPointF(p2.x() + (p3.x() - p2.x()) * k, p2.y() + (p3.y() - p2.y()) * k))

    p.setPen(QPen(QColor("#b8fbd4"), 1.65, Qt.PenStyle.SolidLine,
                  Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin))
    p.setBrush(Qt.BrushStyle.NoBrush)
    p.drawPath(trazo)
    p.restore()


class Card(QPushButton):
    """Tarjeta completa pulsable con luz ambiental inferior e icono vectorial propio."""

    def __init__(self, title, action):
        super().__init__()
        self.title = title
        self.timer_button = None
        self.strength = 0.0
        self.face = 0
        self.value = self.caption = ""
        self.color, self.base = "#ad98e0", "#322943"
        self.progress_active = False
        self.progress_value = -1
        self.progress_color = "#e69f45"
        self.progress_light = "#ffd18a"
        self.progress_phase = 0.0
        self.clicked.connect(action)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setMinimumSize(76, 116)

    def set_progreso(self, activo, valor=-1, color="#e69f45", color_claro="#ffd18a", fase=0.0):
        cambio = (
            self.progress_active != bool(activo)
            or self.progress_value != valor
            or self.progress_color != color
            or self.progress_light != color_claro
            or (activo and abs(self.progress_phase - fase) > 0.005)
        )
        self.progress_active = bool(activo)
        self.progress_value = valor
        self.progress_color = color
        self.progress_light = color_claro
        self.progress_phase = fase
        if cambio:
            self.update()

    def content(self, value, caption, color, base):
        if (value, caption, color, base) == (self.value, self.caption, self.color, self.base):
            return
        self.value, self.caption, self.color, self.base = value, caption, color, base
        self.setAccessibleName(f"{self.title}, {value}, {caption}")
        self.update()

    def resizeEvent(self, event):
        if self.timer_button is not None:
            # Alineado simétricamente abajo a la derecha como el botón de Spotify
            self.timer_button.move(self.width() - 41, self.height() - 43)
        super().resizeEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(1, 1, -1, -1)
        shape = QPainterPath()
        radio = 16
        shape.addRoundedRect(box, radio, radio)
        p.setClipPath(shape)
        pintar_tarjeta_luz(p, shape, box, self.color, intensidad=1.08 if self.underMouse() else 0.96)

        x, y = box.right() - 25, 24
        if self.title == "Actividad":
            eyes(p, QPointF(x - 2, y), self.face, strength=self.strength, halo_azul=True)
        else:
            icono = CARD_ICONS.get(self.title, "espacio")
            if self.title == "Volumen" and self.value.lower().startswith("silenc"):
                icono = "silencio"
            tinte_icono = QColor(self.color).lighter(145)
            tinte_icono.setAlpha(200)
            dibujar_icono(p, icono, QRectF(x - 10, y - 10, 20, 20), tinte_icono, grosor=1.6)

        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        borde = QColor("#d4d4df") if self.hasFocus() else QColor(255, 255, 255, 48 if self.underMouse() else 24)
        p.setPen(borde)
        p.drawRoundedRect(box, radio, radio)

        ancho_texto = self.width() - (58 if self.timer_button is not None else 24)
        tam_valor = 19 if len(self.value) > 12 else 22
        desplazamiento_barra = 4 if (self.title == "Actividad" and self.progress_active) else 0
        for txt, size, bold, pos, color in (
            (self.title, 11, False, 23, "#d4d4de"),
            (self.value, tam_valor, True, int(box.bottom()) - 31 - desplazamiento_barra, "#ffffff"),
            (self.caption, 11, False, int(box.bottom()) - 13 - desplazamiento_barra, "#d8d8e2"),
        ):
            font = QFont("Segoe UI")
            font.setPixelSize(size)
            font.setBold(bold)
            p.setFont(font)
            p.setPen(QColor(color))
            p.drawText(13, pos, p.fontMetrics().elidedText(txt, Qt.TextElideMode.ElideRight, max(1, ancho_texto)))

        if self.title == "Actividad" and self.progress_active:
            _dibujar_barra_progreso(
                p,
                QRectF(box.left() + 13, box.bottom() - 7.0, max(0.0, box.width() - 26), 3.0),
                self.progress_value,
                self.progress_color,
                self.progress_light,
                self.progress_phase,
            )


class FacePreview(QWidget):
    """La misma cara que se dibuja sobre el escritorio, junto a su nivel de salida."""

    def __init__(self, audio=False, caption=None):
        super().__init__()
        self.audio = audio
        self.level = 0.
        self.motion = True
        self.reaccion = None
        self.caption = caption or ("Señal de salida" if audio else "Vista de la isla")
        self.status = "Sin aplicación" if audio else "En reposo"
        self.setFixedHeight(88)
        self.pulse = QTimer(self)
        self.pulse.setInterval(25)
        self.pulse.timeout.connect(self.update)

    def showEvent(self, event):
        super().showEvent(event)
        if self.motion:
            self.pulse.start()

    def hideEvent(self, event):
        self.pulse.stop()
        if self.reaccion:
            self.reaccion.limpiar()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        box = QRectF(self.rect()).adjusted(.5, .5, -.5, -.5)
        shape = QPainterPath()
        shape.addRoundedRect(box, 14, 14)
        pintar_tarjeta_luz(p, shape, box, "#5eb6ff" if not self.audio else "#8e7ce6", intensidad=0.55)
        p.setPen(QColor(255, 255, 255, 24))
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.drawPath(shape)

        pill = QRectF(17, 26, 80, 34)
        p.setBrush(QColor("#08080a"))
        p.setPen(QColor(255, 255, 255, 22))
        p.drawRoundedRect(pill, 17, 17)
        fase = time.monotonic() % 4
        cierre = math.sin(math.pi * fase / .16) ** 2 if self.motion and fase < .16 else 0.
        eyes(p, pill.center(), 0, blink=cierre,
             strength=self.level if self.motion else 0, reaccion=self.reaccion if self.motion else None,
             halo_azul=True)
        p.setPen(QColor("#f5f5f7"))
        font = p.font()
        font.setBold(True)
        p.setFont(font)
        p.drawText(112, 38, self.caption)
        font.setBold(False)
        p.setFont(font)
        p.setPen(QColor("#a1a1aa"))
        p.drawText(112, 58, p.fontMetrics().elidedText(self.status, Qt.TextElideMode.ElideRight,
                                                      self.width() - 122))
        if self.audio:
            p.setPen(Qt.PenStyle.NoPen)
            for i in range(18):
                p.setBrush(QColor("#f5f5f7" if i < round(self.level * 18) else "#33333e"))
                p.drawRoundedRect(QRectF(112 + i * 6, 68, 4, 3), 1.5, 1.5)


class Choice(QComboBox):
    def paintEvent(self, event):
        super().paintEvent(event)
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(QPen(QColor("#a1a1aa"), 1.5, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
        x, y = self.width() - 15, self.height() / 2
        path = QPainterPath(QPointF(x - 4, y - 2))
        path.lineTo(x, y + 2)
        path.lineTo(x + 4, y - 2)
        p.drawPath(path)


class Preferences(QDialog):
    def __init__(self, island):
        super().__init__(island)
        self.island = island
        self.source = island.audio_source
        self.setWindowTitle("Kalix · Preferencias de la isla")
        self.setStyleSheet(STYLE + """
            QDialog { background: #08080a; }
            QFrame#rail { background: #08080a; border-right: 1px solid rgba(255, 255, 255, 0.07); }
            QLabel#brand { font: 600 22px 'Segoe UI'; color: #f5f5f7; }
            QLabel#title { font: 600 22px 'Segoe UI'; color: #f5f5f7; }
            QLabel#field { font-weight: 600; color: #e4e4ea; }
            QFrame#settingsCard { background: #121218; border: 1px solid rgba(255, 255, 255, 0.08); border-radius: 14px; }
            QFrame#settingsCard > QWidget { background: transparent; }
            QListWidget { background: transparent; border: none; padding: 0; outline: 0; }
            QListWidget::item { color: #9494a1; padding: 9px 11px; margin: 2px 0; border-radius: 9px; }
            QListWidget::item:selected { background: #1c1c24; color: #ffffff; border: 1px solid rgba(255, 255, 255, 0.12); }
            QListWidget::item:hover:!selected { background: rgba(255, 255, 255, 0.04); color: #e4e4ec; }
            QFrame#footer { background: #08080a; border-top: 1px solid rgba(255, 255, 255, 0.07); }
            QPushButton#apply { background: #f5f5f7; color: #09090b; border: 1px solid #f5f5f7; font-weight: 600; }
            QPushButton#apply:hover { background: #ffffff; border-color: #ffffff; }
        """)
        self.resize(650, 415)
        root = QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)
        row = QHBoxLayout()
        row.setSpacing(0)
        root.addLayout(row, 1)
        rail = QFrame()
        rail.setObjectName("rail")
        rail.setFixedWidth(172)
        side = QVBoxLayout(rail)
        side.setContentsMargins(14, 16, 12, 12)
        side.setSpacing(6)
        marca_row = QHBoxLayout()
        marca_row.setSpacing(7)
        marca_row.addWidget(label("Kalix", "brand"))
        marca_row.addWidget(PulsoEstado("ISLA", "#5eb6ff", vivo=False))
        marca_row.addStretch(1)
        side.addLayout(marca_row)
        side.addWidget(label("Preferencias de la isla", "muted"))
        side.addSpacing(10)
        self.nav = QListWidget()
        self.nav.setIconSize(QSize(16, 16))
        self.nav.setAccessibleName("Secciones de preferencias")
        side.addWidget(self.nav, 1)
        self.pages = PilaAnimada()
        row.addWidget(rail)
        row.addWidget(self.pages, 1)
        self.motion = Interruptor("Animar los ojos y las transiciones", acento="#f5f5f7")
        self.motion.setChecked(island.motion)
        self.apps = Choice()
        self.apps.setAccessibleName("Aplicación de audio")
        self.apps.setMinimumContentsLength(14)
        self.apps.setSizeAdjustPolicy(QComboBox.SizeAdjustPolicy.AdjustToMinimumContentsLengthWithIcon)
        self.discovery = label("", "muted")
        self.discovery.setWordWrap(True)
        self.signal = FacePreview(audio=True)
        self.appearance = FacePreview()
        self.appearance.reaccion = ReaccionOjos(self.appearance)
        self.prueba_ojos = QWidget()
        self.prueba_ojos.setStyleSheet("background: transparent;")
        fila_ojos = QHBoxLayout(self.prueba_ojos)
        fila_ojos.setContentsMargins(0, 6, 0, 0)
        fila_ojos.setSpacing(6)
        for nombre in ("Siesta", "Regreso", "Toque", "Mareo", "Guiño"):
            probar = button(nombre, lambda _, n=nombre: self.appearance.reaccion.mostrar(n.lower()))
            probar.setAccessibleName(f"Probar expresión de {nombre.lower()}")
            fila_ojos.addWidget(probar)
        self.activity = FacePreview(caption="Al terminar un encargo")
        if island.connected:
            from .juego_ui import AjusteModoJuego
            self.juego = AjusteModoJuego(island)
            actividad = self.juego
            self.juego.modo.currentIndexChanged.connect(self._mostrar_modo_juego)
            self._mostrar_modo_juego()
        else:
            self.quiet = Interruptor("Activar el modo juego", acento="#f5f5f7")
            self.quiet.setChecked(island.quiet)
            self.quiet.toggled.connect(self._quiet_changed)
            self._quiet_changed(self.quiet.isChecked())
            actividad = self.quiet
        if island.connected:
            from .spotify_connect_ui import PanelDispositivos
            self.destinos = PanelDispositivos(island.spotify_connect, island.settings)
            self.finished.connect(self.destinos.cerrar)
            spotify = ("Spotify", "Spotify Connect", "Elige dónde escuchar. La transferencia requiere Spotify Premium.",
                       None, [self.destinos])
        else:
            self.device = Choice()
            self.device.addItems(["Este equipo", "Teléfono de ejemplo"])
            self.device.setCurrentIndex(island.device)
            self.device.setAccessibleName("Destino de reproducción de ejemplo")
            music_state, music_source = island.music_state()
            music_card = MusicCard(lambda: self.device.showPopup(), lambda: self.device.showPopup())
            music_card.display(music_state, island.album, island.album_tint, music_source, has_track=True)
            music_card.toggle.hide()
            self.device.setEnabled(island.spotify_track is None)
            if self.device.isEnabled():
                def preview_destination(name):
                    music_card.display(replace(music_state, artist=f"{music_state.artist} · {name}"),
                                       island.album, island.album_tint, music_source, has_track=True)
                self.device.currentTextChanged.connect(preview_destination)
                preview_destination(self.device.currentText())
            spotify = ("Spotify", "Destino del ejemplo", "Selecciona el destino de la reproducción de ejemplo.",
                       music_card, [self.device])
        sections = (
            ("Apariencia", "Movimiento", "Elige cómo se mueve Kalix en el borde de tu pantalla.",
             self.appearance, [self.motion, self.prueba_ojos]),
            ("Audio y baile", "Aplicación de audio", "Los ojos siguen la intensidad de la aplicación elegida.",
             self.signal, [self.apps, self.discovery]),
            ("Actividad", "Avisos", "El modo juego mantiene la isla plegada al terminar un encargo.",
             self.activity, [actividad]),
            spotify,
        )
        from PyQt6.QtWidgets import QListWidgetItem
        iconos_pref = {
            "Apariencia": ("isla", "#5eb6ff"),
            "Audio y baile": ("musica", "#c99672"),
            "Actividad": ("juego", "#8e7ce6"),
            "Spotify": ("dispositivos", "#4fd18b"),
        }
        for title, field, hint, preview, controls in sections:
            ico_nom, ico_col = iconos_pref.get(title, ("ajustes", "#a1a1aa"))
            item_nav = QListWidgetItem(icono_vector(ico_nom, ico_col, tam=16), title)
            self.nav.addItem(item_nav)
            page = QWidget()
            layout = QVBoxLayout(page)
            layout.setContentsMargins(20, 16, 20, 14)
            layout.setSpacing(10)
            cab_p = QHBoxLayout()
            cab_p.setSpacing(9)
            ico_lbl = label()
            ico_lbl.setPixmap(icono_vector(ico_nom, ico_col, tam=20).pixmap(QSize(20, 20)))
            cab_p.addWidget(ico_lbl)
            cab_p.addWidget(label(title, "title"))
            cab_p.addStretch(1)
            layout.addLayout(cab_p)
            sub = label(hint, "muted")
            sub.setWordWrap(True)
            layout.addWidget(sub)
            if preview:
                layout.addWidget(preview)
            card = TarjetaLuz(ico_col, intensidad=0.45, radio=16)
            card.setObjectName("settingsCard")
            group = QVBoxLayout(card)
            group.setContentsMargins(15, 13, 15, 13)
            group.setSpacing(9)
            campo_lbl = label(field.upper(), "micro")
            campo_lbl.setStyleSheet(f"color: {ico_col}; font: 600 10px 'Consolas', monospace; letter-spacing: 1.4px;")
            group.addWidget(campo_lbl)
            for control in controls:
                group.addWidget(control)
            layout.addWidget(card)
            layout.addStretch()
            self.pages.addWidget(page)
        footer = QFrame()
        footer.setObjectName("footer")
        foot = QHBoxLayout(footer)
        foot.setContentsMargins(16, 10, 15, 10)
        foot.addWidget(label("Preferencias de la isla", "muted"))
        foot.addStretch()
        actions = QDialogButtonBox()
        actions.addButton("Cancelar", QDialogButtonBox.ButtonRole.RejectRole)
        apply = actions.addButton("Aplicar", QDialogButtonBox.ButtonRole.AcceptRole)
        apply.setObjectName("apply")
        apply.setDefault(True)
        actions.accepted.connect(self.accept)
        actions.rejected.connect(self.reject)
        foot.addWidget(actions)
        root.addWidget(footer)
        self._catalog([], "")
        self.apps.currentIndexChanged.connect(self._source_changed)
        self.nav.currentRowChanged.connect(self._page_changed)
        self.island.audio.catalog.connect(self._catalog)
        self.island.audio.sample.connect(self._sample)
        self.motion.toggled.connect(self._motion_changed)
        self.nav.setCurrentRow(1)

    def _motion_changed(self, enabled):
        self.prueba_ojos.setEnabled(enabled)
        if not enabled:
            self.appearance.reaccion.limpiar()
        for preview in (self.signal, self.appearance, self.activity):
            preview.motion = enabled
            if enabled and preview.isVisible():
                preview.pulse.start()
            else:
                preview.pulse.stop()
            preview.update()
        self.appearance.status = "Movimiento activado" if enabled else "Movimiento reducido"

    def _quiet_changed(self, enabled):
        self.activity.status = "La isla permanece plegada" if enabled else "Aviso breve en la isla"
        self.activity.update()

    def _mostrar_modo_juego(self):
        modo = self.juego.modo.currentData()
        if modo == "auto":
            self.activity.status = "Silenciar al detectar un juego"
            self.activity.update()
        else:
            self._quiet_changed(modo == "manual")

    def _page_changed(self, index):
        self.pages.setCurrentIndex(index)
        if index == 3 and self.island.connected and self.island.spotify_connect.oauth is not None:
            self.island.spotify_connect.consultar()
        self._motion_changed(self.motion.isChecked())
        if index == 1:
            if self.source != self.island.audio_source:
                self.island.reset_dance()
            self.island.audio.observe(self.source, discover=True)
        else:
            self.island.monitor_applied_source()

    def _catalog(self, names, error):
        available = sorted(set(names) | ({self.source} if self.source else set()))
        self.apps.blockSignals(True)
        self.apps.clear()
        self.apps.addItem("Desactivado", "")
        for name in available:
            self.apps.addItem(name, name)
        self.apps.setCurrentIndex(max(0, self.apps.findData(self.source)))
        self.apps.blockSignals(False)
        self.discovery.setText(error or "Reproduce algo en la app para que aparezca en esta lista.")
        if error:
            self.signal.status = "Señal no disponible"
            self.signal.level = 0
            self.signal.update()

    def _source_changed(self):
        self.source = self.apps.currentData() or ""
        self.signal.level = 0
        self.signal.status = "Esperando señal" if self.source else "Sin aplicación"
        self.signal.update()
        self.island.reset_dance()
        self.island.audio.observe(self.source, discover=True)

    def _sample(self, name, peak, status):
        if name == self.source:
            self.signal.level = dance_strength(peak)
            self.signal.status = status
            self.signal.update()


class Island(QWidget):
    DIAMETRO_ARRASTRE = 62
    closed = pyqtSignal()

    def __init__(self, settings=None, *, connected=False, media_enabled=False):
        flags = Qt.WindowType.Tool | Qt.WindowType.FramelessWindowHint | Qt.WindowType.WindowStaysOnTopHint
        super().__init__(None, flags)
        self.setAttribute(Qt.WidgetAttribute.WA_TranslucentBackground)
        self.setAttribute(Qt.WidgetAttribute.WA_ShowWithoutActivating)
        self.connected = connected
        self.setWindowTitle("Kalix · Isla" if connected else "Kalix · Vista previa de isla")
        self.setStyleSheet(STYLE)
        self.setFocusPolicy(Qt.FocusPolicy.StrongFocus)
        self.setAcceptDrops(not connected)
        self.opened = self.playing = self.quiet = self.blink = False
        self._pulsacion_arrastre = None
        self._arrastrando = False
        self._aterrizando = False
        self._pantalla_elegida = None
        self._cursor_arrastre = QPoint()
        self._mirada_arrastre = QPointF()
        self._impulso_mirada = QPointF()
        self.motion = True
        self.reaccion = ReaccionOjos(self)
        self.reposo_desde = time.monotonic()
        self.state = self.track = self.device = 0
        self.spotify_track = None
        self.spotify_hint = "Buscando Spotify…"
        self.media = None
        self.sample_position = 0.
        self.music_anchor = time.monotonic()
        self.album_key = None
        self.activity_summary = "En reposo"
        self.activity_detail = "Esperando una orden"
        self._trabajo_activo = False
        self._trabajo_listo = False
        self._trabajo_listo_desde = 0.0
        self._trabajo_progreso = -1
        self._trabajo_progreso_visual = 0.0
        self._trabajo_detalle = ""
        self._trabajo_categoria = ""
        self._trabajo_asomado = False
        self._hover_muesca = False
        self._fase_trabajo = 0.0
        self._timer_asomar_trabajo = QTimer(self)
        self._timer_asomar_trabajo.setSingleShot(True)
        self._timer_asomar_trabajo.timeout.connect(self._finalizar_asomo_trabajo)
        self._timer_salida_hover = QTimer(self)
        self._timer_salida_hover.setSingleShot(True)
        self._timer_salida_hover.timeout.connect(self._finalizar_hover_muesca)
        self._timer_trabajo_listo = QTimer(self)
        self._timer_trabajo_listo.setSingleShot(True)
        self._timer_trabajo_listo.timeout.connect(self._finalizar_trabajo_listo)
        self._ritmo_trabajo = QTimer(self, interval=24)
        self._ritmo_trabajo.timeout.connect(self._tick_trabajo)
        self.metrics = None
        self.settings = settings
        self.audio_source = ""
        if settings is not None:
            self.audio_source = settings.value("audio/aplicacion", "", type=str)
            self.motion = settings.value("aspecto/animar", True, type=bool)
            self.quiet = settings.value("actividad/modo_juego", False, type=bool)
            self.device = int(settings.value("spotify/dispositivo", "0") == "1")
        if connected:
            self.modo_juego = "auto"
            self.juegos_elegidos = []
            if settings is not None:
                if settings.contains("actividad/modo_juego"):
                    self.modo_juego = "manual" if self.quiet else "off"
                modo = settings.value("actividad/politica_juego", self.modo_juego, type=str)
                if modo in ("auto", "manual", "off"):
                    self.modo_juego = modo
                self.juegos_elegidos = settings.value("actividad/ejecutables_juego", [], type=list)
            self._consultar_juego()
        self.audio = AudioMonitor(self)
        self.audio.sample.connect(self.on_audio)
        self.level = self.target_level = 0.
        self.dance = QTimer(self)
        self.dance.setInterval(17)
        self.dance.setTimerType(Qt.TimerType.PreciseTimer)
        self._ultimo_audio = time.monotonic()
        self.dance.timeout.connect(self.animate_audio)
        self.remaining = 25 * 60
        self.deadline = None
        self.enfoque_total = 25 * 60
        self.mail_unread = True
        self.file_names = []
        self.volume = 60
        self.notice = ""
        self.notice_until = 0
        self._confirmacion_rapida = None
        self._confirmar_rapido_cb = None
        self._rect_conf_ok = QRectF()
        self._rect_conf_no = QRectF()
        self._toques_recientes = []
        self.task_demo = QTimer(self)
        self.task_demo.setSingleShot(True)
        self.task_demo.timeout.connect(self.finish_task)
        self.body = QFrame(self)
        self.body.setObjectName("body")
        layout = QVBoxLayout(self.body)
        layout.setContentsMargins(13, 7, 13, 8)
        layout.setSpacing(7)
        head = QHBoxLayout()
        head.setSpacing(7)
        titulo = label("Kalix", "heading")
        self._preparar_zona_arrastre(titulo)
        head.addWidget(titulo)
        self.estado_cabecera = label("En directo" if connected else "Vista previa", "muted")
        head.addWidget(self.estado_cabecera)
        self.cabecera_ojos = CabeceraOjos(self)
        self._preparar_zona_arrastre(self.cabecera_ojos)
        head.addWidget(self.cabecera_ojos, 1)
        self.clock = label("", "muted")
        self.clock.setStyleSheet("font: 600 11px 'Consolas', 'Cascadia Mono', monospace; color: #9e9ea9;")
        head.addWidget(self.clock)
        self.fold = button("Plegar", lambda: self.expand(False), icon_name="plegar")
        head.addWidget(self.fold)
        layout.addLayout(head)
        self.pages = PilaAnimada(desplazar=True)
        self.pages.setObjectName("islaPaginas")
        layout.addWidget(self.pages, 1)
        self.cards = {}
        self.nav = {}
        self.page_map = {}
        for section, titles in (("Inicio", ("Actividad", "Spotify", "Enfoque")),
                                ("Escritorio", ("Bandeja", "Copiados", "Archivos")),
                                ("Sistema", ("Equipo", "Volumen", "Modo juego"))):
            if connected and section == "Escritorio":
                continue
            page = QWidget()
            page.setObjectName("islaInicio" if section == "Inicio" else f"isla{section}")
            row = QHBoxLayout(page)
            row.setContentsMargins(0, 0, 0, 0)
            row.setSpacing(9)
            for title in titles:
                if title == "Spotify":
                    card = MusicCard(lambda: self.detail("Spotify"), self.toggle_music)
                else:
                    card = Card(title, lambda _, key=title: self.detail(key))
                    if title == "Enfoque":
                        card.timer_button = Transport("play", self.toggle_timer, True, parent=card)
                self.cards[title] = card
                row.addWidget(card, 1)
            self.page_map[section] = self.pages.addWidget(page)
        if connected:
            from .spotify_connect import SpotifyConnect
            from .volumen_ui import PanelVolumen
            self.spotify_connect = SpotifyConnect(self)
            self.panel_volumen = PanelVolumen(self.cards["Volumen"])
            self.pages.addWidget(self.panel_volumen)
        self.details = PanelDetalleIsla(self)
        self.detail_title = self.details.detail_title
        self.detail_text = self.details.detail_text
        self.controls = self.details.controls
        self.pages.addWidget(self.details)
        self.music_player = MusicPlayer(lambda: self.change_track(-1), self.toggle_music, lambda: self.change_track(1),
                                       dispositivos=(lambda: self.preferences(spotify=True)) if connected else None)
        self.pages.addWidget(self.music_player)
        foot = self.navigation = QHBoxLayout()
        foot.setSpacing(4)
        nav_iconos = {"Inicio": "inicio", "Escritorio": "escritorio", "Sistema": "sistema"}
        for key in self.page_map:
            b = button(key, lambda _, name=key: self.section(name), icon_name=nav_iconos.get(key))
            b.setProperty("nav", True)
            b.setCheckable(True)
            self.nav[key] = b
            foot.addWidget(b)
        foot.addStretch()
        btn_ajustes = button("Ajustes", self.preferences, icon_name="ajustes")
        btn_ajustes.setProperty("nav", True)
        foot.addWidget(btn_ajustes)
        close = self.close_button = button("×", self.close)
        close.setToolTip("Cerrar la isla")
        close.setAccessibleName(close.toolTip())
        foot.addWidget(close)
        layout.addLayout(foot)
        self.body.hide()
        self.cambio = CambioDeVista(self)
        self.animation = QVariantAnimation(self)
        self.animation.setStartValue(0.)
        self.animation.setEndValue(1.)
        self.animation.setEasingCurve(QEasingCurve.Type.OutCubic)
        self.animation.valueChanged.connect(self._fotograma_geometria)
        self.animation.finished.connect(self.settle)
        self._origen_animacion = QRectF(self.geometry())
        self._destino_animacion = self.geometry()
        self._marco_animado = None
        self.escena_aplausos = None
        self._forma_arrastre = QVariantAnimation(self)
        self._forma_arrastre.setStartValue(0.)
        self._forma_arrastre.setEndValue(1.)
        self._forma_arrastre.setDuration(140)
        self._forma_arrastre.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._forma_arrastre.valueChanged.connect(self._colocar_arrastre)
        self._ritmo_mirada = QTimer(self, interval=16)
        self._ritmo_mirada.timeout.connect(self._suavizar_mirada)
        self.tick = QTimer(self)
        self.tick.timeout.connect(self.tick_clock)
        self.tick.start(500)
        self.eyelids = QTimer(self)
        self.eyelids.timeout.connect(self.blink_once)
        self.eyelids.start(4200)
        self.parpadeo = QVariantAnimation(self)
        self.parpadeo.setDuration(155)
        self.parpadeo.setStartValue(0.)
        self.parpadeo.setKeyValueAt(.38, 1.)
        self.parpadeo.setEndValue(0.)
        self.parpadeo.valueChanged.connect(self._dibujar_parpadeo)
        self.ritmo_musica = QTimer(self, interval=17)
        self.ritmo_musica.setTimerType(Qt.TimerType.PreciseTimer)
        self.ritmo_musica.timeout.connect(self._dibujar_musica)
        app = QApplication.instance()
        app.primaryScreenChanged.connect(self._cambio_principal)
        app.screenRemoved.connect(self._pantalla_retirada)
        self.anchor_screen = None
        self.reanchor(app.primaryScreen())
        self.section("Inicio")
        self.refresh()
        self.setAccessibleName("Abrir la isla de Kalix")
        self.setToolTip("Kalix · clic para abrir · arrastra para mover")
        self.monitor_applied_source()
        if media_enabled:
            self.media = SpotifySession(self)
            self.media.updated.connect(self.receive_spotify)
            self.media.rejected.connect(self.notify)
            self.media.start()

    def monitor_applied_source(self):
        self.audio.observe(self.audio_source if self.motion else "")

    def on_audio(self, name, peak, _status):
        if name == self.audio_source == self.audio.request[0] and self.motion:
            self.target_level = dance_strength(peak)
            if self.target_level:
                self.interrumpir_reposo()
            if not self.isVisible():
                self.level = self.cards["Actividad"].strength = self.target_level
            elif (self.target_level or self.level) and not self.dance.isActive():
                self._ultimo_audio = time.monotonic()
                self.dance.start()

    def animate_audio(self):
        ahora = time.monotonic()
        pasos = min(.12, ahora - self._ultimo_audio) / .04
        self._ultimo_audio = ahora
        inercia = .38 if self.target_level > self.level else .72
        self.level += (1 - inercia ** pasos) * (self.target_level - self.level)
        if self.level < .009 and self.target_level == 0:
            self.level = 0
            self.dance.stop()
        self.cards["Actividad"].strength = self.level
        self.cards["Actividad"].update()
        if hasattr(self, "cabecera_ojos"):
            self.cabecera_ojos.update()
        self.update()

    def cancelar_animacion_aplausos(self):
        if self.escena_aplausos is not None:
            self.escena_aplausos.cancelar()

    def _preparar_muesca_plegada_para_aplausos(self):
        self._detener_animacion_geometria()
        self.opened = False
        self.body.hide()
        trabajo = getattr(self, "trabajo", None)
        if trabajo is not None:
            trabajo.hide()
        self.position()
        return self.target()

    def _obtener_escena_aplausos(self):
        if self.escena_aplausos is None:
            self.escena_aplausos = EscenaAplausos()
        return self.escena_aplausos

    def reproducir_entrada_aplausos(self, *, expandir_al_terminar=False, duracion=None, al_terminar=None):
        """Anima la entrada desde el borde inferior en gota hasta acoplar la muesca normal."""
        self.cancelar_animacion_aplausos()
        rect_muesca = self._preparar_muesca_plegada_para_aplausos()
        if not self.motion:
            self.show()
            if expandir_al_terminar:
                self.expand(True)
            self.raise_()
            if al_terminar is not None:
                al_terminar()
            return
        self.hide()
        escena = self._obtener_escena_aplausos()

        def _completar():
            self.position()
            self.show()
            if expandir_al_terminar:
                self.expand(True)
            self.raise_()
            if al_terminar is not None:
                al_terminar()

        escena.iniciar(
            "entrada",
            pantalla=self.anchor_screen,
            ancho_muesca=rect_muesca.width(),
            alto_muesca=rect_muesca.height(),
            duracion=duracion,
            al_terminar=_completar,
            sonido=self.connected,
        )

    def reproducir_cierre_aplausos(self, *, duracion=None, al_terminar=None, despedir=False):
        """Anima los dos «! !» en los ojos, cara incómoda y descenso líquido antes de cerrar."""
        escena_activa = self.escena_aplausos is not None and self.escena_aplausos.isVisible()
        visible = self.isVisible() or escena_activa
        self.cancelar_animacion_aplausos()
        if not self.motion or not visible:
            self.hide()
            if al_terminar is not None:
                if visible and despedir and EscenaAplausos.reproducir_despedida():
                    QTimer.singleShot(1450, al_terminar)
                else:
                    al_terminar()
            return
        rect_muesca = self._preparar_muesca_plegada_para_aplausos()
        escena = self._obtener_escena_aplausos()
        self.hide()
        escena.iniciar(
            "salida",
            pantalla=self.anchor_screen,
            ancho_muesca=rect_muesca.width(),
            alto_muesca=rect_muesca.height(),
            duracion=duracion,
            al_terminar=al_terminar,
            sonido=self.connected,
            despedir=despedir,
        )

    def closeEvent(self, event):
        self.cancelar_animacion_aplausos()
        if self.escena_aplausos is not None:
            self.escena_aplausos.close()
            self.escena_aplausos.deleteLater()
            self.escena_aplausos = None
        self._detener_animacion_geometria()
        self.reaccion.limpiar()
        if self.connected:
            self.spotify_connect.cancelar.set()
        self.tick.stop()
        self.eyelids.stop()
        self.parpadeo.stop()
        self.ritmo_musica.stop()
        self.task_demo.stop()
        self.dance.stop()
        self._timer_asomar_trabajo.stop()
        self._timer_salida_hover.stop()
        self._timer_trabajo_listo.stop()
        self._ritmo_trabajo.stop()
        self._ritmo_mirada.stop()
        self._forma_arrastre.stop()
        if hasattr(self, "pages") and hasattr(self.pages, "terminar_fundido"):
            self.pages.terminar_fundido()
        self.audio.shutdown()
        if self.media is not None:
            self.media.shutdown()
        self.closed.emit()
        super().closeEvent(event)

    def _cambio_principal(self, screen):
        if self._pantalla_elegida is None:
            self.reanchor(screen)

    def _pantalla_retirada(self, screen):
        if screen is self._pantalla_elegida:
            self._pantalla_elegida = None
        if screen is self.anchor_screen:
            app = QApplication.instance()
            principal = app.primaryScreen()
            if principal is screen:
                principal = next((otra for otra in app.screens() if otra is not screen), None)
            if principal:
                self.reanchor(principal)

    def reanchor(self, screen):
        if not screen:
            return
        if screen is self.anchor_screen:
            self.position()
            return
        if self.anchor_screen is not None:
            try:
                self.anchor_screen.availableGeometryChanged.disconnect(self.position)
            except (RuntimeError, TypeError):
                pass
        self.anchor_screen = screen
        screen.availableGeometryChanged.connect(self.position)
        self.position()

    def _musica_sonando(self):
        return bool((self.spotify_track and self.spotify_track.playing) or self.playing)

    def _modo_muesca(self):
        if self.opened:
            return "abierta"
        if not self.quiet and self._trabajo_listo:
            return "trabajo_listo"
        if self.notice:
            return "aviso"
        if not self.quiet:
            if self._confirmacion_rapida is not None:
                return "confirmacion"
            if self._trabajo_activo:
                return "trabajando"
            if self.deadline is not None:
                return "enfoque"
            if self._musica_sonando():
                return "musica"
        return "reposo"

    def target(self):
        area = self.anchor_screen.availableGeometry()
        if self.opened:
            w, h = min(552, area.width()), 240
        else:
            modo = self._modo_muesca()
            ancho_trabajo = 236 if (self._trabajo_asomado or self._hover_muesca) else 128
            tamanos = {
                "aviso": (240, 29),
                "confirmacion": (316, 34),
                "trabajo_listo": (240, 38),
                "trabajando": (ancho_trabajo, 38),
                "enfoque": (182, 30),
                "musica": (188, 30),
                "reposo": (102, 29),
            }
            w, h = tamanos[modo]
        return QRect(area.x() + (area.width() - w) // 2, area.top(), w, h)

    def position(self):
        if self._arrastrando:
            return
        self._detener_animacion_geometria(conservar_marco=True)
        self._marco_animado = None
        self.setGeometry(self.target())
        self.settle()

    def _detener_animacion_geometria(self, *, conservar_marco=False):
        self.animation.stop()
        self.cambio.limpiar()
        if not conservar_marco and self._marco_animado is not None:
            actual = self.geometria_visual()
            self._marco_animado = None
            self.setGeometry(actual)

    def _vista_abierta(self):
        return self.body

    def _geometria_contorno(self):
        return self._marco_animado if self._marco_animado is not None else QRectF(self.geometry())

    def geometria_visual(self):
        return self._geometria_contorno().toRect()

    def _marco_local(self):
        return self._geometria_contorno().translated(-self.x(), -self.y())

    @staticmethod
    def _rect_contenido(rect):
        return rect.adjusted(6, 0, -6, -2)

    def _fotograma(self):
        if not self.motion or not self.isVisible():
            return QPixmap()
        if self.cambio.isVisible():
            return self.grab(self._rect_contenido(self._marco_local().toRect()))
        vista = self._vista_abierta()
        if vista.isVisible():
            return self._capturar_vista(vista)
        if self.body.isVisible():
            return self._capturar_vista(self.body)
        return self.grab(self._rect_contenido(self._marco_local().toRect()))

    @staticmethod
    def _capturar_vista(vista):
        captura = vista.grab()
        imagen = QPixmap(captura.size())
        imagen.setDevicePixelRatio(captura.devicePixelRatio())
        imagen.fill(QColor(OBSIDIANA["carcasa"]))
        pintor = QPainter(imagen)
        pintor.drawPixmap(0, 0, captura)
        pintor.end()
        return imagen

    def _fotograma_destino(self, vista, tamano):
        vista.resize(tamano)
        vista.show()
        vista.layout().activate()
        self._enfocar_vista()
        # La transición exterior captura solo la página activa, ya maquetada.
        for pila in vista.findChildren(PilaAnimada):
            pila.terminar_fundido()
        captura = self._capturar_vista(vista)
        vista.hide()
        return captura

    def _animar_geometria(self, destino, duracion, *, fundido=None, sobre_contenido=False, direccion=0):
        self.animation.stop()
        self._origen_animacion = self._geometria_contorno()
        self._destino_animacion = destino
        # Un HWND translúcido se recompone al redimensionarlo en Windows.
        # Reserva el espacio una vez y recorta dentro durante los fotogramas.
        self._marco_animado = self._origen_animacion
        self.setGeometry(self._origen_animacion.toAlignedRect().united(destino))
        if fundido is not None:
            self.cambio.preparar(*fundido, self.rect(), sobre_contenido=sobre_contenido, direccion=direccion)
        curva = QEasingCurve.Type.OutCubic if self._aterrizando else QEasingCurve.Type.InOutSine
        self.animation.setEasingCurve(curva)
        self.animation.setDuration(duracion)
        self._fotograma_geometria(0.)
        self.animation.start()

    def _fotograma_geometria(self, avance):
        inicio, fin = self._origen_animacion, self._destino_animacion
        # El recorte de widgets usa píxeles; la silueta y su trazo conservan
        # las fracciones para que ambos laterales avancen en cada fotograma.
        self._marco_animado = QRectF(
            inicio.x() + (fin.x() - inicio.x()) * avance,
            inicio.y() + (fin.y() - inicio.y()) * avance,
            inicio.width() + (fin.width() - inicio.width()) * avance,
            inicio.height() + (fin.height() - inicio.height()) * avance,
        )
        marco = self._marco_local()
        interior = self._rect_contenido(marco.toRect())
        if self.cambio.isVisible():
            contorno = self._contorno_muesca(marco.width(), marco.height(), margen=1.)
            contorno.translate(marco.topLeft())
            self.cambio.actualizar(avance, interior, contorno)
        if (self.opened and not self._aterrizando
                and (not self.cambio.isVisible() or self.cambio.sobre_contenido)):
            self._vista_abierta().setGeometry(interior)
        self.update()

    def expand(self, opened, previo=None, *, direccion=0):
        if (self._arrastrando or self._aterrizando) and opened == self.opened:
            return
        cambio_apertura = opened != self.opened
        if (previo is None and not cambio_apertura and self.motion
                and self.animation.state() == QVariantAnimation.State.Running
                and self.target() == self._destino_animacion):
            return
        anterior = previo
        if previo is None and (cambio_apertura or self.cambio.isVisible()):
            anterior = self._fotograma()
        if cambio_apertura:
            self._terminar_agarre()
            self._aterrizando = False
            self.reposo_desde = time.monotonic()
            if self.reaccion.nombre != "toque" or not opened:
                self.reaccion.limpiar()
        self._detener_animacion_geometria(conservar_marco=True)
        self.opened = opened
        destino = self.target()
        if not self.motion or not self.isVisible():
            self.position()
            return
        if anterior is not None and not anterior.isNull():
            vista = self._vista_abierta()
            siguiente = self._fotograma_destino(vista, self._rect_contenido(destino).size()) if opened else QPixmap()
            self.body.hide()
            vista.hide()
            direccion = direccion if opened and not cambio_apertura else 0
            duracion = 280 if direccion else (300 if opened else 275)
            self._animar_geometria(destino, duracion, fundido=(anterior, siguiente), direccion=direccion)
        elif self.geometria_visual() != destino:
            self._animar_geometria(destino, 225)
        else:
            self.settle()

    def settle(self):
        self._aterrizando = False
        vista = self._vista_abierta()
        recuperar_foco = self.opened and not vista.isVisible()
        if self._marco_animado is not None:
            self._marco_animado = None
            self.setGeometry(self._destino_animacion)
        self.cambio.limpiar()
        self.body.setVisible(self.opened and vista is self.body)
        vista.setGeometry(self._rect_contenido(self.rect()))
        vista.setVisible(self.opened)
        if recuperar_foco and self.isVisible():
            self._enfocar_vista()
        self.update()

    def _enfocar_vista(self):
        self.fold.setFocus()

    def blink_once(self):
        if self.motion and self.isVisible() and not self.reaccion.nombre:
            self.parpadeo.start()

    def _dibujar_parpadeo(self, avance):
        self.blink = avance
        self.cabecera_ojos.update()
        self.update()

    def _dibujar_musica(self):
        self.cabecera_ojos.update()
        if not self.opened:
            self.update()

    def _actualizar_ritmo_musica(self):
        activo = self.motion and self.isVisible() and (self._musica_sonando() or self.state == 3)
        if activo and not self.ritmo_musica.isActive():
            self.ritmo_musica.start()
        elif not activo:
            self.ritmo_musica.stop()

    def _compas_ojos(self):
        if self.motion and ((self._musica_sonando() and not self.audio_source) or self.state == 3):
            return .5 - .5 * math.cos(math.tau * time.monotonic())
        return 0.

    def estado_ojos(self):
        # «Listo» describe la última orden y puede permanecer indefinidamente.
        # Su sonrisa solo acompaña el aviso, después vuelve la mirada despierta.
        if self.state == STATES.index("Listo") and (
                not self.notice or self.playing or
                (self.spotify_track and self.spotify_track.playing) or self.level > .01):
            return STATES.index("En reposo")
        return self.state

    def _color_borde_muesca(self, modo):
        if modo == "trabajo_listo":
            return QColor(79, 209, 139, 155)
        if modo == "trabajando":
            c = QColor(_colores_trabajo(self._trabajo_categoria)[0])
            c.setAlpha(145)
            return c
        if modo == "confirmacion":
            return QColor(230, 159, 69, 130)
        if modo == "aviso":
            texto = self.notice.lower()
            if "confirm" in texto:
                return QColor(230, 159, 69, 125)
            if any(k in texto for k in ("listo", "complet", "termin")):
                return QColor(79, 209, 139, 125)
            return QColor(94, 182, 255, 110)
        if modo == "enfoque":
            return QColor(142, 124, 230, 115)
        if modo == "musica" and hasattr(self, "album_tint"):
            c = QColor(self.album_tint)
            c.setAlpha(115)
            return c
        if self.state == 1:
            return QColor(94, 182, 255, 95)
        if self.state == 2:
            c = QColor(_colores_trabajo(self._trabajo_categoria)[0])
            c.setAlpha(110)
            return c
        return QColor(255, 255, 255, 24)

    @staticmethod
    def _contorno_muesca(w, h, *, margen=0.):
        izquierda, derecha = 6. + margen, w - 6. - margen
        abajo = h - margen
        shape = QPainterPath(QPointF(0, 0))
        shape.lineTo(w, 0)
        shape.quadTo(derecha, 1, derecha, 7)
        shape.lineTo(derecha, abajo - 13)
        shape.quadTo(derecha, abajo, derecha - 13, abajo)
        shape.lineTo(izquierda + 13, abajo)
        shape.quadTo(izquierda, abajo, izquierda, abajo - 13)
        shape.lineTo(izquierda, 7)
        shape.quadTo(izquierda, 1, 0, 0)
        return shape

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setRenderHint(QPainter.RenderHint.TextAntialiasing)
        marco = self._marco_local()
        if self._marco_animado is not None:
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_Source)
            p.fillRect(event.rect(), Qt.GlobalColor.transparent)
            p.setCompositionMode(QPainter.CompositionMode.CompositionMode_SourceOver)
        if self._arrastrando or self._aterrizando:
            self._pintar_arrastre(p, marco)
            return
        p.translate(marco.topLeft())
        w, h = marco.width(), marco.height()
        shape = self._contorno_muesca(w, h)
        p.fillPath(shape, QColor(OBSIDIANA["carcasa"]))
        modo = self._modo_muesca()
        self._rect_conf_ok = QRectF()
        self._rect_conf_no = QRectF()

        if not self.opened:
            p.save()
            p.setClipPath(shape)
            if self.animation.state() == QVariantAnimation.State.Running:
                ancho_final = self._destino_animacion.width()
                margen_muesca = (w - ancho_final) / 2
                p.translate(margen_muesca, 0)
                w = ancho_final
                h = self._destino_animacion.height()
            else:
                margen_muesca = 0
            if self.cambio.isVisible():
                p.setOpacity(self.cambio.fraccion)
            hint = self.notice and not self.opened and w > 175
            if not self.opened and modo == "trabajo_listo" and w >= 150:
                p.save()
                color, color_claro = _colores_trabajo("listo")
                trans = max(0.0, time.monotonic() - self._trabajo_listo_desde) if self.motion else 1.0
                c_halo = QColor(color)
                pulso = 1.0 + (0.22 * math.sin(min(1.0, trans / 0.65) * math.pi) if self.motion else 0.0)

                # Medir y centrar todo el bloque: ojos felices + etiqueta + check ✓
                etiqueta = self._trabajo_detalle or "Tarea completada"
                p.setFont(_fuente_muesca(12))
                fm = p.fontMetrics()
                ojos_w, gap_ojos, gap_chk, chk_d = 19.0, 9.0, 8.0, 15.0
                max_lbl = max(24.0, w - 38.0 - ojos_w - gap_ojos - gap_chk - chk_d)
                texto_vis = fm.elidedText(etiqueta, Qt.TextElideMode.ElideRight, int(max_lbl))
                lbl_w = min(max_lbl, float(fm.horizontalAdvance(texto_vis)) + 1.0)
                total_w = ojos_w + gap_ojos + lbl_w + gap_chk + chk_d
                x0 = (w - total_w) / 2.0
                y_fila = 14.5

                # Baño de iluminación radial amplio y atmosférico como en la maqueta
                reflejo = QRadialGradient(QPointF(x0 + 26.0, y_fila - 1.0), max(95.0, w * 0.58) * pulso)
                reflejo.setColorAt(0.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 86))
                reflejo.setColorAt(0.45, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 32))
                reflejo.setColorAt(1.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 0))
                p.fillRect(QRectF(0, 0, w, h), reflejo)

                salto = -2.2 * math.sin(min(1.0, trans / 0.48) * math.pi) if self.motion and trans < 0.48 else 0.0
                _dibujar_ojos_progreso(p, QPointF(x0 + ojos_w / 2.0, y_fila + salto), color, listo=True)

                p.setPen(QColor("#ecfdf5"))
                p.drawText(
                    QRectF(x0 + ojos_w + gap_ojos, 2.0, lbl_w + 4.0, h - 12.0),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    texto_vis,
                )
                avance_check = min(1.0, max(0.0, (trans - 0.08) / 0.40)) if self.motion else 1.0
                _dibujar_check_listo(
                    p, QPointF(x0 + ojos_w + gap_ojos + lbl_w + gap_chk + chk_d / 2.0, y_fila),
                    7.0, avance_check,
                )
                shimmer = (trans / 0.95) if (self.motion and trans <= 0.95) else -1.0
                _dibujar_barra_progreso(
                    p, QRectF(18.0, h - 8.0, max(0.0, w - 36.0), 3.0),
                    100, color, color_claro, 0.0, shimmer_t=shimmer,
                )
                p.restore()
            elif not self.opened and modo == "trabajando" and w >= 90:
                p.save()
                color, color_claro = _colores_trabajo(self._trabajo_categoria)
                c_halo = QColor(color)
                expandida = w >= 170
                y_fila = 14.5
                pulso_izq = (0.5 - 0.5 * math.cos(self._fase_trabajo * math.tau * 2.0)) if self.motion else 0.0

                if expandida:
                    etiqueta = self._trabajo_detalle or self.activity_detail or "Trabajando…"
                    tiene_pct = self._trabajo_progreso >= 0
                    ojos_w, gap_ojos = 17.0, 9.0
                    pct_txt = f"{int(round(self._trabajo_progreso_visual))}%" if tiene_pct else ""
                    if tiene_pct:
                        fm_pct = QFontMetrics(_fuente_muesca(12, mono=True))
                        pct_w = float(fm_pct.horizontalAdvance(pct_txt)) + 2.0
                        gap_pct = 8.0
                    else:
                        pct_w, gap_pct = 0.0, 0.0

                    f_lbl = _fuente_muesca(12)
                    p.setFont(f_lbl)
                    fm_lbl = p.fontMetrics()
                    max_lbl = max(24.0, w - 38.0 - ojos_w - gap_ojos - (gap_pct + pct_w if tiene_pct else 0.0))
                    texto_vis = fm_lbl.elidedText(etiqueta, Qt.TextElideMode.ElideRight, int(max_lbl))
                    lbl_w = min(max_lbl, float(fm_lbl.horizontalAdvance(texto_vis)) + 1.0)
                    total_w = ojos_w + gap_ojos + lbl_w + (gap_pct + pct_w if tiene_pct else 0.0)
                    x0 = (w - total_w) / 2.0
                    centro_ojos = QPointF(x0 + ojos_w / 2.0, y_fila)

                    # Baño de luz ambiental amplio como en la maqueta
                    reflejo = QRadialGradient(QPointF(centro_ojos.x() + 14.0, y_fila - 1.0), max(90.0, w * 0.54))
                    reflejo.setColorAt(0.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 80))
                    reflejo.setColorAt(0.48, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 28))
                    reflejo.setColorAt(1.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 0))
                    p.fillRect(QRectF(0, 0, w, h), reflejo)

                    _dibujar_ojos_progreso(p, centro_ojos, color, listo=False, pulso_izq=pulso_izq)
                    p.setFont(f_lbl)
                    p.setPen(QColor("#f3f4f8"))
                    p.drawText(
                        QRectF(x0 + ojos_w + gap_ojos, 2.0, lbl_w + 4.0, h - 12.0),
                        Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                        texto_vis,
                    )
                    if tiene_pct:
                        p.setFont(_fuente_muesca(12, mono=True))
                        p.setPen(QColor(color_claro))
                        p.drawText(
                            QRectF(x0 + ojos_w + gap_ojos + lbl_w + gap_pct, 2.0, pct_w + 4.0, h - 12.0),
                            Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                            pct_txt,
                        )
                else:
                    centro_ojos = QPointF(w / 2.0, y_fila)
                    reflejo = QRadialGradient(QPointF(w / 2.0, y_fila), max(64.0, w * 0.58))
                    reflejo.setColorAt(0.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 82))
                    reflejo.setColorAt(0.50, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 30))
                    reflejo.setColorAt(1.0, QColor(c_halo.red(), c_halo.green(), c_halo.blue(), 0))
                    p.fillRect(QRectF(0, 0, w, h), reflejo)
                    _dibujar_ojos_progreso(p, centro_ojos, color, listo=False, pulso_izq=pulso_izq)

                valor_barra = self._trabajo_progreso_visual if self._trabajo_progreso >= 0 else -1
                _dibujar_barra_progreso(
                    p, QRectF(18.0, h - 8.0, max(0.0, w - 36.0), 3.0),
                    valor_barra, color, color_claro, self._fase_trabajo if self.motion else 0.35,
                )
                p.restore()
            elif not self.opened and modo == "confirmacion" and w >= 250 and self._confirmacion_rapida is not None:
                p.save()
                brillo = QLinearGradient(0, 0, w, 0)
                brillo.setColorAt(0.0, QColor(230, 159, 69, 44))
                brillo.setColorAt(0.55, QColor(230, 159, 69, 12))
                brillo.setColorAt(1.0, QColor(230, 159, 69, 0))
                p.fillRect(QRectF(0, 0, w, h), brillo)
                p.setPen(Qt.PenStyle.NoPen)
                p.setBrush(QColor("#e69f45"))
                p.drawEllipse(QPointF(20, h / 2.0), 3.6, 3.6)
                titulo = getattr(self._confirmacion_rapida, "titulo", "Confirmar orden")
                p.setPen(QColor("#f5f5f7"))
                f = QFont("Segoe UI")
                f.setPixelSize(11)
                f.setBold(True)
                p.setFont(f)
                self._rect_conf_ok = QRectF(w - 134, 6, 60, h - 12)
                self._rect_conf_no = QRectF(w - 69, 6, 56, h - 12)
                p.drawText(
                    QRectF(30, 0, max(20.0, self._rect_conf_ok.left() - 36), h),
                    Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                    p.fontMetrics().elidedText(titulo, Qt.TextElideMode.ElideRight,
                                               int(max(20.0, self._rect_conf_ok.left() - 36))),
                )
                # Botón Confirmar (esmeralda)
                p.setBrush(QColor(79, 209, 139, 52))
                p.setPen(QPen(QColor(79, 209, 139, 150), 1.0))
                p.drawRoundedRect(self._rect_conf_ok, 9, 9)
                p.setPen(QColor("#b8fbd4"))
                p.drawText(self._rect_conf_ok, Qt.AlignmentFlag.AlignCenter, "Sí")
                # Botón Descartar (coral discreto)
                p.setBrush(QColor(224, 108, 117, 36))
                p.setPen(QPen(QColor(224, 108, 117, 125), 1.0))
                p.drawRoundedRect(self._rect_conf_no, 9, 9)
                p.setPen(QColor("#f5b6bc"))
                p.drawText(self._rect_conf_no, Qt.AlignmentFlag.AlignCenter, "No")
                p.restore()
            elif not self.opened and modo == "enfoque" and w >= 150:
                p.save()
                total = max(1, self.enfoque_total)
                frac = max(0.0, min(1.0, self.remaining / total))
                anillo = QRectF(18, (h - 14) / 2.0, 14, 14)
                p.setPen(QPen(QColor(142, 124, 230, 65), 2.1))
                p.drawEllipse(anillo)
                p.setPen(QPen(QColor("#a896ff"), 2.1, Qt.PenStyle.SolidLine, Qt.PenCapStyle.RoundCap))
                p.drawArc(anillo, 90 * 16, -round(frac * 360 * 16))
                eyes(p, QPointF(w / 2.0 - 4, h / 2.0), self.estado_ojos(),
                     self.motion and self.blink, False, self.level,
                     None, halo_color="#a896ff")
                mins, segs = divmod(self.remaining, 60)
                f = QFont("Consolas")
                f.setPixelSize(11)
                f.setBold(True)
                p.setFont(f)
                p.setPen(QColor("#cbbdff"))
                p.drawText(QRectF(w - 58, 0, 44, h), Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignRight,
                           f"{mins:02d}:{segs:02d}")
                p.restore()
            elif not self.opened and modo == "musica" and w >= 155:
                p.save()
                tinte = getattr(self, "album_tint", QColor("#d47383"))
                reflejo = QRadialGradient(QPointF(w / 2.0, h / 2.0 + 3), 36.0)
                reflejo.setColorAt(0.0, QColor(tinte.red(), tinte.green(), tinte.blue(), 46))
                reflejo.setColorAt(1.0, QColor(tinte.red(), tinte.green(), tinte.blue(), 0))
                p.fillRect(QRectF(0, 0, w, h), reflejo)
                portada = QRectF(17, (h - 16) / 2.0, 16, 16)
                if hasattr(self, "album") and not self.album.isNull():
                    recorte = QPainterPath()
                    recorte.addRoundedRect(portada, 4, 4)
                    p.save()
                    p.setClipPath(recorte, Qt.ClipOperation.IntersectClip)
                    p.drawPixmap(portada, self.album, QRectF(self.album.rect()))
                    p.restore()
                else:
                    p.setPen(Qt.PenStyle.NoPen)
                    p.setBrush(tinte)
                    p.drawRoundedRect(portada, 4, 4)
                eyes(p, QPointF(w / 2.0, h / 2.0), self.estado_ojos(),
                     self.motion and self.blink,
                     self._compas_ojos(),
                     self.level, None, halo_color=tinte.lighter(130))
                # 4 barras de onda animadas a la derecha
                fase = time.monotonic() * 7.5
                p.setPen(Qt.PenStyle.NoPen)
                bar_c = QColor(tinte).lighter(145)
                p.setBrush(bar_c)
                for i in range(4):
                    amp = 0.35 + 0.65 * abs(math.sin(fase + i * 1.15)) if self.motion else 0.55
                    if self.level > 0.02:
                        amp = min(1.0, 0.25 + self.level * (0.7 + 0.35 * ((i % 2) + 1)))
                    bh = 3.0 + amp * 9.5
                    bx = w - 34 + i * 4.5
                    p.drawRoundedRect(QRectF(bx, (h - bh) / 2.0, 2.4, bh), 1.2, 1.2)
                p.restore()
            else:
                centro = QPointF(30 if hint else w / 2, min(18, h / 2))
                if not self.opened:
                    halo_c = QColor(69, 143, 238, 42)
                    if hint and any(k in self.notice.lower() for k in ("listo", "complet", "termin")):
                        halo_c = QColor(79, 209, 139, 44)
                    elif hint and "confirm" in self.notice.lower():
                        halo_c = QColor(230, 159, 69, 48)
                    reflejo = QRadialGradient(centro + QPointF(0., 4.), 26.)
                    reflejo.setColorAt(0., halo_c)
                    reflejo.setColorAt(.55, QColor(halo_c.red(), halo_c.green(), halo_c.blue(), 16))
                    reflejo.setColorAt(1., QColor(halo_c.red(), halo_c.green(), halo_c.blue(), 0))
                    p.fillRect(QRectF(0, 0, w, h), reflejo)
                eyes(p, centro, self.estado_ojos(), self.motion and self.blink,
                     self._compas_ojos(), self.level,
                     self.reaccion if self.motion else None, halo_azul=not self.opened)
                if hint:
                    p.setFont(_fuente_muesca(11))
                    p.setPen(QColor("#ececf2"))
                    p.drawText(QRectF(50, 0, w - 64, h), Qt.AlignmentFlag.AlignVCenter,
                               p.fontMetrics().elidedText(self.notice, Qt.TextElideMode.ElideRight, round(w - 64)))

            self._rect_conf_ok.translate(marco.x() + margen_muesca, marco.y())
            self._rect_conf_no.translate(marco.x() + margen_muesca, marco.y())
            p.restore()

        # Borde fino exterior para perfilar la isla sobre fondos oscuros
        borde_c = self._color_borde_muesca(modo) if not self.opened else QColor(255, 255, 255, 26)
        p.setBrush(Qt.BrushStyle.NoBrush)
        p.setPen(QPen(borde_c, 1.0))
        p.drawPath(shape)

    def _pintar_arrastre(self, painter, rect):
        destello = 0.
        if self._aterrizando:
            avance = self.animation.currentTime() / max(1, self.animation.duration())
            compacto = 1. - self.animation.easingCurve().valueForProgress(avance)
            destello = (1. - avance) ** 2
        else:
            compacto = self._forma_arrastre.currentValue() if self.motion else 1.
        mirada = self._mirada_arrastre * compacto
        marco = QRectF(rect).adjusted(1.5, 1.5, -1.5, -1.5)
        centro = marco.center()
        radio = min(marco.width(), marco.height()) * (.23 + .27 * compacto)
        forma = QPainterPath()
        forma.addRoundedRect(marco, radio, radio)
        painter.fillPath(forma, QColor("#08080a"))
        if destello:
            brillo = QRadialGradient(centro - QPointF(0., marco.height() * .34),
                                     max(marco.width(), marco.height()) * .62)
            brillo.setColorAt(0., QColor(255, 255, 255, round(115 * destello)))
            brillo.setColorAt(1., QColor(255, 255, 255, 0))
            painter.fillPath(forma, brillo)
            painter.strokePath(forma, QPen(QColor(255, 255, 255, round(165 * destello)), 1.))
        else:
            painter.strokePath(forma, QPen(QColor(255, 255, 255, 34), 1.))
        altura = (marco.top() + min(24., marco.height() / 2)) * (1. - compacto) + centro.y() * compacto
        painter.setClipPath(forma)
        painter.translate(QPointF(centro.x(), altura) + mirada)
        escala = 1. + .26 * compacto
        painter.scale(escala, escala)
        eyes(painter, QPointF(), 0, blanco=True)

    def _preparar_zona_arrastre(self, widget):
        widget.installEventFilter(self)
        widget.setCursor(Qt.CursorShape.OpenHandCursor)
        widget.setToolTip("Arrastra para cambiar de monitor")

    def _zona_arrastre(self):
        zona = label()
        self._preparar_zona_arrastre(zona)
        return zona

    def eventFilter(self, widget, event):
        tipo = event.type()
        if tipo == QEvent.Type.MouseButtonPress and event.button() == Qt.MouseButton.LeftButton:
            self._iniciar_arrastre(event)
            return True
        if tipo == QEvent.Type.MouseMove and self._mover_arrastre(event):
            return True
        if tipo == QEvent.Type.MouseButtonRelease and self._soltar_arrastre(event):
            return True
        return super().eventFilter(widget, event)

    @staticmethod
    def _punto_arrastre(event):
        # Qt consulta la pantalla del cursor, incluso mientras otra pantalla captura el ratón.
        if event.spontaneous() and event.device().type() == QInputDevice.DeviceType.Mouse:
            return QCursor.pos()
        return event.globalPosition().toPoint()

    def _iniciar_arrastre(self, event):
        punto = event.globalPosition().toPoint()
        self._pulsacion_arrastre = (punto, punto - self.geometria_visual().topLeft())

    def _ocultar_contenido_arrastre(self):
        self.grabMouse(Qt.CursorShape.ClosedHandCursor)
        self.body.hide()

    def _colocar_arrastre(self, compacto):
        if not self._arrastrando:
            return
        _, agarre = self._pulsacion_arrastre
        diametro = self.DIAMETRO_ARRASTRE
        tamaño = self._tamaño_arrastre
        ancho = round(tamaño.width() * (1. - compacto) + diametro * compacto)
        alto = round(tamaño.height() * (1. - compacto) + diametro * compacto)
        centro = QPointF(diametro / 2, diametro / 2)
        ajuste = QPointF(agarre) * (1. - compacto) + centro * compacto
        origen = self._cursor_arrastre - ajuste.toPoint()
        self.setGeometry(QRect(origen.x(), origen.y(), ancho, alto))
        self.update()

    def _suavizar_mirada(self):
        self._mirada_arrastre = (self._mirada_arrastre + self._impulso_mirada) * .5
        self._impulso_mirada *= .95
        self.update()

    def _mover_arrastre(self, event):
        if self._pulsacion_arrastre is None or not event.buttons() & Qt.MouseButton.LeftButton:
            return False
        inicio, _ = self._pulsacion_arrastre
        punto = self._punto_arrastre(event)
        if not self._arrastrando:
            if (punto - inicio).manhattanLength() < QApplication.startDragDistance():
                return True
            self._arrastrando = True
            self._aterrizando = False
            self._detener_animacion_geometria()
            self.interrumpir_reposo()
            self._tamaño_arrastre = self.size()
            self._cursor_arrastre = inicio
            self._mirada_arrastre = QPointF()
            self._impulso_mirada = QPointF()
            self._ocultar_contenido_arrastre()
            if self.motion:
                self._forma_arrastre.start()
                self._ritmo_mirada.start()
        delta = QPointF(punto - self._cursor_arrastre)
        if self.motion and not delta.isNull():
            distancia = math.hypot(delta.x(), delta.y())
            self._impulso_mirada = delta * (min(13., distancia * 1.3) / distancia)
        self._cursor_arrastre = punto
        self._colocar_arrastre(self._forma_arrastre.currentValue() if self.motion else 1.)
        return True

    def _terminar_agarre(self):
        self._pulsacion_arrastre = None
        self._arrastrando = False
        self._forma_arrastre.stop()
        self._ritmo_mirada.stop()
        if QWidget.mouseGrabber() is self:
            self.releaseMouse()

    def _soltar_arrastre(self, event):
        if event.button() != Qt.MouseButton.LeftButton or self._pulsacion_arrastre is None:
            return False
        if self._arrastrando:
            pantalla = QApplication.screenAt(self._punto_arrastre(event))
            if pantalla is not None and pantalla is not self.anchor_screen:
                self._pantalla_elegida = pantalla
            self.reanchor(pantalla or self.anchor_screen)
            self._terminar_agarre()
            if self.motion:
                destino = self.target()
                diametro = self.DIAMETRO_ARRASTRE
                inicio = QRect(destino.x() + (destino.width() - diametro) // 2, destino.y(),
                               diametro, diametro)
                self._aterrizando = True
                self.setGeometry(inicio)
                self._animar_geometria(destino, 200)
            else:
                self.position()
        else:
            self._pulsacion_arrastre = None
            if not self.opened:
                self.expand(True)
        return True

    def mousePressEvent(self, event):
        if event.button() == Qt.MouseButton.LeftButton and not self.opened:
            pos = event.position()
            if not self._marco_local().contains(pos):
                event.ignore()
                return
            if self._confirmacion_rapida is not None and self._confirmar_rapido_cb is not None:
                if self._rect_conf_ok.contains(pos):
                    self._confirmar_rapido_cb(self._confirmacion_rapida, True)
                    event.accept()
                    return
                if self._rect_conf_no.contains(pos):
                    self._confirmar_rapido_cb(self._confirmacion_rapida, False)
                    event.accept()
                    return
            self._iniciar_arrastre(event)
            if self.motion and not self._actividad_en_curso():
                ahora = time.monotonic()
                self._toques_recientes = [t for t in self._toques_recientes if ahora - t < 2.2]
                self._toques_recientes.append(ahora)
                lado = 1 if pos.x() < self._marco_local().center().x() else -1
                if len(self._toques_recientes) >= 3:
                    self._toques_recientes.clear()
                    self.reaccion.mostrar("mareo", lado)
                else:
                    self.reaccion.mostrar("toque", lado)
            event.accept()
        else:
            super().mousePressEvent(event)

    def mouseMoveEvent(self, event):
        if not self._mover_arrastre(event):
            super().mouseMoveEvent(event)

    def mouseReleaseEvent(self, event):
        if self._soltar_arrastre(event):
            event.accept()
        else:
            super().mouseReleaseEvent(event)

    def enterEvent(self, event):
        self._timer_salida_hover.stop()
        if not self.opened and not self._hover_muesca:
            self._hover_muesca = True
            if self._modo_muesca() == "trabajando":
                self._sincronizar_muesca_plegada()
        super().enterEvent(event)

    def leaveEvent(self, event):
        if self._hover_muesca:
            if not self.opened and self._modo_muesca() == "trabajando":
                self._timer_salida_hover.start(260)
            else:
                self._hover_muesca = False
        super().leaveEvent(event)

    def showEvent(self, event):
        super().showEvent(event)
        self._actualizar_ritmo_musica()
        self._actualizar_ritmo_trabajo()
        if self.motion and self.target_level:
            self._ultimo_audio = time.monotonic()
            self.dance.start()

    def hideEvent(self, event):
        self.dance.stop()
        self.ritmo_musica.stop()
        self._ritmo_trabajo.stop()
        self.parpadeo.stop()
        self.blink = 0.
        en_movimiento = self._arrastrando or self.animation.state() == QVariantAnimation.State.Running
        self._terminar_agarre()
        if en_movimiento:
            self.position()
        self.interrumpir_reposo()
        super().hideEvent(event)

    def interrumpir_reposo(self):
        self.reposo_desde = time.monotonic()
        self.reaccion.limpiar()

    def _actividad_en_curso(self):
        return (self.state in (2, 3) or self.activity_summary in ("Trabajando", "En cola")
                or self._trabajo_activo or self._trabajo_listo
                or self.notice or self.playing or (self.spotify_track and self.spotify_track.playing)
                or self.target_level > 0 or self.level > .01)

    def _actualizar_presencia(self):
        if not self.motion or self.opened or not self.isVisible() or self._actividad_en_curso():
            self.interrumpir_reposo()
            return
        if time.monotonic() - self.reposo_desde < SEGUNDOS_SIESTA or self.reaccion.nombre in ("toque", "regreso"):
            return
        segundos = inactividad_sesion()
        if segundos is None:
            self.reaccion.limpiar()
        elif segundos >= SEGUNDOS_SIESTA:
            if self.reaccion.nombre != "siesta":
                self.reaccion.mostrar("siesta")
        elif self.reaccion.nombre == "siesta":
            self.reposo_desde = time.monotonic()
            self.reaccion.mostrar("regreso")

    def keyPressEvent(self, event):
        if event.key() == Qt.Key.Key_Escape:
            if self._arrastrando:
                self._terminar_agarre()
                self.position()
            elif self.opened:
                self.expand(False)
            else:
                self.close()
        elif not self.opened and event.key() in (Qt.Key.Key_Space, Qt.Key.Key_Return):
            self.expand(True)
        else:
            super().keyPressEvent(event)

    def contextMenuEvent(self, event):
        menu = QMenu(self)
        menu.addAction("Preferencias", self.preferences)
        menu.addAction("Cerrar la isla", self.close)
        menu.exec(event.globalPos())

    def dragEnterEvent(self, event):
        if any(url.isLocalFile() for url in event.mimeData().urls()):
            event.acceptProposedAction()

    def dropEvent(self, event):
        names = [Path(url.toLocalFile()).name for url in event.mimeData().urls() if url.isLocalFile()]
        if names:
            self.file_names.extend(names)
            self.section("Escritorio")
            self.detail("Archivos")
            self.expand(True)
            event.acceptProposedAction()

    def section(self, key):
        self.current_detail = ""
        for name, b in self.nav.items():
            b.setChecked(name == key)
        if self.connected and key == "Sistema":
            self.panel_volumen.actualizar()
            self._consultar_juego()
            self.refresh()
        self.pages.setCurrentIndex(self.page_map[key])

    def detail(self, key):
        self.current_detail = key
        if self.connected and key == "Volumen":
            self.pages.setCurrentWidget(self.panel_volumen)
            self.action_buttons = [self.panel_volumen.silencio]
            return
        if key == "Spotify":
            self.action_buttons = self.music_player.buttons
            self.refresh()
            self.pages.setCurrentWidget(self.music_player)
            return
        self.details.configurar_vista(key)
        while self.controls.count():
            item = self.controls.takeAt(0)
            if item.widget():
                item.widget().hide()
                item.widget().deleteLater()
        commands = {
            "Enfoque": [("", self.toggle_timer), ("Reiniciar", self.reset_timer)],
            "Actividad": [] if self.connected else [("Cambiar expresión", self.next_state), ("Probar encargo", self.start_task)],
            "Bandeja": [("", self.toggle_mail)],
            "Copiados": [("Siguiente fragmento", self.next_clip)],
            "Archivos": [("Añadir ejemplo", self.example_file), ("Vaciar", self.clear_files)],
            "Modo juego": [] if self.connected else [("", self.toggle_quiet)],
        }
        self.action_buttons = []
        for idx, (title, action) in enumerate(commands.get(key, [])):
            b = button(title, action)
            if idx == 0:
                b.setProperty("primario", True)
            self.action_buttons.append(b)
            self.controls.addWidget(b)
        if self.connected and key == "Modo juego":
            from .juego_ui import selector_modo
            self.selector_juego = selector_modo(self.modo_juego)
            self.selector_juego.activated.connect(self._elegir_modo_juego)
            self.selector_juego.hide()
            self.controls.addWidget(self.selector_juego)
            self._consultar_juego()
        if key == "Volumen":
            slider = QSlider(Qt.Orientation.Horizontal)
            slider.setAccessibleName("Volumen simulado")
            slider.setRange(0, 100)
            slider.setValue(self.volume)
            slider.valueChanged.connect(self.set_volume)
            self.controls.addWidget(slider)
        self.refresh()
        self.pages.setCurrentWidget(self.details)

    def next_state(self):
        self.task_demo.stop()
        self.state = (self.state + 1) % len(STATES)
        self.refresh()

    def start_task(self):
        self.state = STATES.index("Trabajando")
        self.set_trabajo_progreso(-1, "Preparando encargo…", "agente")
        self.refresh()
        self.expand(False)
        self.task_demo.start(2200)

    def finish_task(self):
        self.state = STATES.index("Listo")
        self.set_trabajo_progreso(100, "Encargo completado", "listo")
        self.notify("Encargo completado")
        self.refresh()

    def _sincronizar_tooltip_muesca(self):
        if self._trabajo_activo or self._trabajo_listo:
            if self.toolTip():
                self.setToolTip("")
        elif not self.toolTip():
            self.setToolTip("Kalix · clic para abrir · arrastra para mover")

    def _actualizar_ritmo_trabajo(self):
        self._sincronizar_tooltip_muesca()
        activo = self.motion and self.isVisible() and (self._trabajo_activo or self._trabajo_listo)
        if activo and not self._ritmo_trabajo.isActive():
            self._ritmo_trabajo.start()
        elif not activo and self._ritmo_trabajo.isActive():
            self._ritmo_trabajo.stop()

    def _sincronizar_tarjeta_progreso(self):
        tarjeta = self.cards.get("Actividad")
        if tarjeta is None:
            return
        activo = self._trabajo_activo or self._trabajo_listo
        if not activo:
            tarjeta.set_progreso(False)
            return
        cat = "listo" if self._trabajo_listo else (self._trabajo_categoria or "agente")
        color, color_claro = _colores_trabajo(cat)
        valor = 100 if self._trabajo_listo else (
            self._trabajo_progreso_visual if self._trabajo_progreso >= 0 else -1
        )
        tarjeta.set_progreso(True, valor, color, color_claro, self._fase_trabajo if self.motion else 0.35)

    def _tick_trabajo(self):
        if not (self._trabajo_activo or self._trabajo_listo):
            self._ritmo_trabajo.stop()
            return
        self._fase_trabajo = (self._fase_trabajo + 0.019) % 1.0
        if self._trabajo_activo and self._trabajo_progreso >= 0:
            objetivo = float(self._trabajo_progreso)
            self._trabajo_progreso_visual += (objetivo - self._trabajo_progreso_visual) * 0.24
            if abs(objetivo - self._trabajo_progreso_visual) < 0.2:
                self._trabajo_progreso_visual = objetivo
        elif self._trabajo_listo:
            self._trabajo_progreso_visual = 100.0
        self._sincronizar_tarjeta_progreso()
        if not self.opened:
            self.update()

    def _finalizar_asomo_trabajo(self):
        if self._trabajo_asomado:
            self._trabajo_asomado = False
            self._sincronizar_muesca_plegada()
            self.update()

    def _finalizar_hover_muesca(self):
        if self._hover_muesca:
            self._hover_muesca = False
            self._sincronizar_muesca_plegada()
            self.update()

    def _finalizar_trabajo_listo(self):
        if self._trabajo_listo:
            self._trabajo_listo = False
            if not self._trabajo_activo:
                self._trabajo_categoria = ""
                self._trabajo_detalle = ""
            self._actualizar_ritmo_trabajo()
            self._sincronizar_tarjeta_progreso()
            self._sincronizar_muesca_plegada()
            self.update()

    def set_trabajo_progreso(self, porcentaje, detalle="", categoria=""):
        """Actualiza la barra híbrida de progreso (inicio A -> compacta B <-> hover A -> Listo)."""
        valor = int(porcentaje)
        etiqueta = (detalle or "").strip()
        cat = (categoria or "").strip().lower()

        if valor <= -2:
            self._timer_asomar_trabajo.stop()
            self._timer_trabajo_listo.stop()
            self._trabajo_activo = False
            self._trabajo_listo = False
            self._trabajo_asomado = False
            self._trabajo_progreso = -1
            self._trabajo_progreso_visual = 0.0
            self._trabajo_detalle = ""
            self._trabajo_categoria = ""
            self._actualizar_ritmo_trabajo()
            self._sincronizar_tarjeta_progreso()
            self._sincronizar_muesca_plegada()
            self.update()
            return

        if cat == "listo":
            self._timer_asomar_trabajo.stop()
            self._trabajo_activo = False
            self._trabajo_asomado = False
            self._trabajo_listo = True
            self._trabajo_listo_desde = time.monotonic()
            self._trabajo_progreso = 100
            self._trabajo_progreso_visual = 100.0
            self._trabajo_categoria = "listo"
            self._trabajo_detalle = etiqueta or "Tarea completada"
            self.interrumpir_reposo()
            self._timer_trabajo_listo.start(2300)
            self._actualizar_ritmo_trabajo()
            self._sincronizar_tarjeta_progreso()
            self._sincronizar_muesca_plegada()
            self.update()
            return

        recien_empezado = not self._trabajo_activo
        self._timer_trabajo_listo.stop()
        self._trabajo_listo = False
        self._trabajo_activo = True
        self._trabajo_progreso = max(-1, min(100, valor))
        if self._trabajo_progreso >= 0 and (recien_empezado or not self.motion):
            self._trabajo_progreso_visual = float(self._trabajo_progreso)
        if etiqueta:
            self._trabajo_detalle = etiqueta
        if cat:
            self._trabajo_categoria = cat
        elif not self._trabajo_categoria:
            self._trabajo_categoria = "agente"
        self.interrumpir_reposo()

        if recien_empezado:
            self._trabajo_asomado = True
            self._timer_asomar_trabajo.start(2200)

        self._actualizar_ritmo_trabajo()
        self._sincronizar_tarjeta_progreso()
        self._sincronizar_muesca_plegada()
        self.update()

    def change_track(self, step):
        if self.spotify_track:
            self.media.control(self.spotify_track.source, "skip_next" if step > 0 else "skip_previous")
            return
        if self.connected:
            return
        self.track = (self.track + step) % len(TRACKS)
        self.sample_position = 0.
        self.music_anchor = time.monotonic()
        self.refresh()

    def toggle_music(self):
        if self.spotify_track:
            self.media.control(self.spotify_track.source, "pause" if self.spotify_track.playing else "play")
            return
        if self.connected:
            return
        self.sample_position = self.music_state()[0].elapsed
        self.music_anchor = time.monotonic()
        self.playing = not self.playing
        self.refresh()

    def receive_spotify(self, track, hint):
        if track is not None or self.spotify_track is not None:
            self.music_anchor = time.monotonic()
            self.playing = False
        self.spotify_track, self.spotify_hint = track, hint
        self.refresh()

    def music_state(self):
        if self.spotify_track is not None:
            track = self.spotify_track
            extra = time.monotonic() - self.music_anchor if track.playing else 0.
            return replace(track, elapsed=min(track.duration, track.elapsed + extra)), "Spotify"
        if self.connected:
            return Track("Sin reproducción", self.spotify_hint), "Spotify"
        title, artist, _, _ = TRACKS[self.track]
        duration = (214, 188, 242)[self.track]
        elapsed = self.sample_position + (time.monotonic() - self.music_anchor if self.playing else 0.)
        return Track(title, artist, playing=self.playing, elapsed=elapsed % duration,
                     duration=duration, previous=True, toggle=True, next=True), "Spotify · Demo"

    def receive_activity(self, voice, running, queued, last, notice=None):
        estaba_trabajando = self._trabajo_activo
        summary, detail = last or ("En reposo", "Esperando una orden")
        if queued:
            summary, detail = "En cola", queued[0]
        if running:
            summary, detail = "Trabajando", running[0]
        if queued:
            detail += f" · {len(queued)} en cola"
        face = {
            "hablando": "Hablando",
            "escuchando": "Escuchando",
            "pensando": "Trabajando",
            "trabajando": "Trabajando",
        }.get(voice)
        if not running and not queued and face:
            summary = face
            if last:
                detail = f"Última orden · {last[0]} · {last[1]}"
        self.state = STATES.index(face or (summary if summary in STATES else "En reposo"))
        detail = " ".join(detail.split())
        self.activity_summary = summary
        self.activity_detail = detail if len(detail) <= 120 else detail[:117] + "…"

        # Sincronizar barra híbrida cuando la actividad cambia desde cola/voz.
        en_trabajo = bool(running or queued or voice in ("pensando", "trabajando"))
        if en_trabajo:
            if queued and not running:
                cat = "cola"
            elif queued and self._trabajo_categoria not in ("agente", "descarga"):
                cat = "cola"
            elif voice == "pensando" and self._trabajo_categoria not in ("agente", "descarga"):
                cat = "pensando"
            else:
                cat = self._trabajo_categoria or "agente"
            etiqueta = self._trabajo_detalle or (
                running[0] if running else (queued[0] if queued else self.activity_detail)
            )
            prog = self._trabajo_progreso if (estaba_trabajando and self._trabajo_progreso >= 0) else -1
            self.set_trabajo_progreso(prog, etiqueta, cat)
        elif estaba_trabajando:
            if notice == "Listo":
                self.set_trabajo_progreso(100, "Tarea completada", "listo")
            else:
                self.set_trabajo_progreso(-2, "", "")

        if notice:
            self.notify(notice)
        self.refresh()

    def toggle_timer(self):
        if self.deadline is None:
            self.deadline = time.monotonic() + (self.remaining or self.enfoque_total)
        else:
            self.remaining = max(0, math.ceil(self.deadline - time.monotonic()))
            self.deadline = None
        self.refresh()

    def reset_timer(self):
        self.remaining, self.deadline = self.enfoque_total, None
        self.refresh()

    def establecer_duracion_enfoque(self, minutos):
        self.enfoque_total = max(1, int(minutos)) * 60
        self.remaining = self.enfoque_total
        self.deadline = None
        self.refresh()

    def notify(self, text):
        if self.connected:
            self._consultar_juego()
        if not self.quiet:
            self.interrumpir_reposo()
            self.notice, self.notice_until = text, time.monotonic() + 3
            if not self.opened:
                self.expand(False)
        elif self.notice:
            self.refresh()

    def toggle_mail(self):
        self.mail_unread = not self.mail_unread
        self.refresh()

    clips = ("Notas de la reunión", "Ideas para el viernes", "Borrador de la propuesta")
    clip = 0

    def next_clip(self):
        self.clip = (self.clip + 1) % len(self.clips)
        self.refresh()

    def example_file(self):
        self.file_names.append("Notas de sesión.txt")
        self.refresh()

    def clear_files(self):
        self.file_names.clear()
        self.refresh()

    def set_volume(self, value):
        self.volume = value
        self.refresh()

    def toggle_quiet(self):
        self.quiet = not self.quiet
        self.refresh()

    def _consultar_juego(self):
        from .juegos import detectar_juego
        self.juego_detectado = detectar_juego(self.juegos_elegidos) if self.modo_juego == "auto" else ""
        self.quiet = self.modo_juego == "manual" or bool(self.juego_detectado)

    def _elegir_modo_juego(self):
        self.modo_juego = self.selector_juego.currentData()
        if self.settings is not None:
            self.settings.setValue("actividad/politica_juego", self.modo_juego)
        self._consultar_juego()
        self.refresh()

    def preferences(self, *, spotify=False):
        dialog = Preferences(self)
        if spotify:
            dialog.nav.setCurrentRow(3)
        self.finish_preferences(dialog, dialog.exec())

    def finish_preferences(self, dialog, result):
        if result == QDialog.DialogCode.Accepted:
            self.motion = dialog.motion.isChecked()
            if self.connected:
                self.modo_juego = dialog.juego.modo.currentData()
                self.juegos_elegidos = dialog.juego.rutas()
                self._consultar_juego()
            else:
                self.quiet = dialog.quiet.isChecked()
                self.device = dialog.device.currentIndex()
            self.audio_source = dialog.source
            if self.settings is not None:
                self.settings.setValue("audio/aplicacion", self.audio_source)
                self.settings.setValue("aspecto/animar", self.motion)
                if self.connected:
                    self.settings.setValue("actividad/politica_juego", self.modo_juego)
                    self.settings.setValue("actividad/ejecutables_juego", self.juegos_elegidos)
                else:
                    self.settings.setValue("actividad/modo_juego", self.quiet)
                    self.settings.setValue("spotify/dispositivo", str(self.device))
                self.settings.sync()
                if self.settings.status() != QSettings.Status.NoError:
                    QMessageBox.warning(self, "Preferencias", "Los cambios solo se aplicarán a esta sesión.")
            self.refresh()
        self.reset_dance()
        self.monitor_applied_source()
        dialog.deleteLater()

    def reset_dance(self):
        self.level = self.target_level = 0.
        self.animate_audio()

    def tick_clock(self):
        self._actualizar_presencia()
        if self.connected and (self.notice or self.cards["Modo juego"].isVisible() or
                               (self.details.isVisible() and self.current_detail == "Modo juego")):
            self._consultar_juego()
        if self.connected and (self.cards["Volumen"].isVisible() or self.panel_volumen.isVisible()):
            self.panel_volumen.actualizar()
        if self.opened or self.deadline is not None or self.notice or self._confirmacion_rapida is not None:
            self.refresh()

    def _sincronizar_muesca_plegada(self):
        if (not self.opened and not self._arrastrando and not self._aterrizando
                and self.animation.state() != QVariantAnimation.State.Running):
            destino = self.target()
            if self.geometry() != destino:
                self.expand(False)

    def refresh(self):
        self._actualizar_ritmo_musica()
        if not self.motion or self._actividad_en_curso():
            self.interrumpir_reposo()
        now = time.monotonic()
        if self.deadline is not None:
            self.remaining = max(0, math.ceil(self.deadline - now))
            if not self.remaining:
                self.deadline = None
                self.notify("Sesión de enfoque terminada")
        if self.notice and (self.quiet or now >= self.notice_until):
            self.notice = ""
            if self._trabajo_listo:
                self._timer_trabajo_listo.stop()
                self._trabajo_listo = False
                if not self._trabajo_activo:
                    self._trabajo_categoria = ""
                    self._trabajo_detalle = ""
                self._actualizar_ritmo_trabajo()
                self._sincronizar_tarjeta_progreso()
            if not self.opened:
                self.expand(False)
        clock = self.notice or QTime.currentTime().toString("HH:mm")
        self.clock.setText(clock)
        minutes, seconds = divmod(self.remaining, 60)
        timer = f"{minutes:02d}:{seconds:02d}"
        song, source = self.music_state()
        key = (song.cover, self.track)
        if key != self.album_key:
            self.album, self.album_tint = album_art(song.cover, TRACKS[self.track][2], self.track)
            self.album_key = key
        self.cards["Spotify"].display(song, self.album, self.album_tint, source,
                                      has_track=self.spotify_track is not None or not self.connected)
        self.cards["Actividad"].face = self.state
        foco = self.cards["Enfoque"].timer_button
        foco.set_action("pause" if self.deadline else "play")
        foco.setAccessibleName("Pausar enfoque" if self.deadline else "Iniciar enfoque")
        foco.setToolTip(foco.accessibleName())
        device = "Este equipo" if self.device == 0 else "Teléfono de ejemplo"
        player_source = source if self.spotify_track or self.connected else f"{source}   ·   {device}"
        self.music_player.display(song, self.album, self.album_tint, player_source)
        mail = "1 sin leer" if self.mail_unread else "Al día"
        game = "Activo" if self.quiet else "Inactivo"
        if self._trabajo_listo or self.activity_summary == "Listo":
            acento_actividad = "#4fd18b"
        elif self.activity_summary == "En cola" or self._trabajo_categoria == "cola":
            acento_actividad = "#9e8cff"
        elif self._trabajo_activo:
            acento_actividad = _colores_trabajo(self._trabajo_categoria)[0]
        elif self.activity_summary == "Trabajando":
            acento_actividad = "#e69f45"
        else:
            acento_actividad = "#5eb6ff"
        entries = {
            "Actividad": (STATES[self.state], "Asistente Kalix", acento_actividad, "#172f4a"),
            "Enfoque": (timer, "En curso" if self.deadline else "Concentración", "#8e7ce6", "#362541"),
            "Bandeja": (mail, "Correo de ejemplo", "#68a4df", "#243745"),
            "Copiados": ("3 textos", "Historial de ejemplo", "#9d94bb", "#353044"),
            "Archivos": (str(len(self.file_names)), "Soltar aquí", "#5ec4a8", "#243e35"),
            "Equipo": ("18 % CPU", "42 % de memoria", "#68b5c4", "#24373d"),
            "Volumen": (f"{self.volume} %", "Salida de ejemplo", "#c99672", "#3c2e28"),
            "Modo juego": (game, "Avisos de actividad", "#8d98b6", "#292e40"),
        }
        if self.connected:
            del entries["Volumen"]
            leyenda = {"auto": "Detección automática", "manual": "Silencio manual", "off": "Avisos habilitados"}
            entries["Modo juego"] = (game, leyenda[self.modo_juego], "#8e7ce6" if self.quiet else "#8d98b6", "#292e40")
            entries["Actividad"] = (self.activity_summary, self.activity_detail, acento_actividad, "#172f4a")
            cpu, ram = self.metrics or ("—", "—")
            entries["Equipo"] = (f"{cpu} % CPU", f"{ram} % de memoria", "#68b5c4", "#24373d")
        for key, values in entries.items():
            if key in self.cards:
                self.cards[key].content(*values)
        self._sincronizar_tarjeta_progreso()
        if hasattr(self, "cabecera_ojos"):
            self.cabecera_ojos.update()
        self._sincronizar_muesca_plegada()
        descriptions = {
            "Actividad": f"{STATES[self.state]} · Preparar un resumen de las notas",
            "Enfoque": timer,
            "Bandeja": "Equipo de diseño  ·  Revisión del miércoles",
            "Copiados": self.clips[self.clip],
            "Archivos": (self.file_names[-1][:56] + f"  ·  {len(self.file_names)} en la bandeja"
                         if self.file_names else "Suelta un archivo sobre la isla para ver su nombre."),
            "Equipo": "Procesador   18 %      ·      Memoria   42 %      ·      Datos de ejemplo",
            "Volumen": f"Salida de ejemplo   {self.volume} %",
            "Modo juego": "Avisos silenciados" if self.quiet else "Avisos de actividad habilitados",
        }
        if self.connected:
            if self.modo_juego == "auto":
                if self.juego_detectado:
                    descriptions["Modo juego"] = f"Avisos silenciados · {self.juego_detectado}"
                elif self.juego_detectado is None:
                    descriptions["Modo juego"] = "Detección no disponible · Avisos habilitados"
                else:
                    descriptions["Modo juego"] = "Sin juego detectado · Avisos habilitados"
            descriptions["Actividad"] = f"{self.activity_summary} · {self.activity_detail}"
            descriptions["Equipo"] = (f"Procesador   {cpu} %     ·     Memoria   {ram} %"
                                      if self.metrics else "Esperando la primera medición")
        key = self.current_detail
        if key and key != "Spotify" and not (self.connected and key == "Volumen"):
            self.detail_text.setText(descriptions[key])
            if key == "Enfoque":
                self.action_buttons[0].setText("Pausar" if self.deadline else "Iniciar")
            elif key == "Bandeja":
                self.action_buttons[0].setText("Marcar leído" if self.mail_unread else "Marcar sin leer")
            elif key == "Modo juego":
                if self.connected:
                    self.selector_juego.setCurrentIndex(self.selector_juego.findData(self.modo_juego))
                else:
                    self.action_buttons[0].setText("Desactivar" if self.quiet else "Activar")
            self.details.refrescar()
        self.update()


if __name__ == "__main__":
    app = QApplication(sys.argv)
    preferences_path = Path(__file__).resolve().parents[2] / ".kalix-preview" / "preferencias-isla.ini"
    island = Island(QSettings(str(preferences_path), QSettings.Format.IniFormat), media_enabled=True)
    island.show()
    # Qt.Tool puede ser la única ventana del proceso.
    island.setAttribute(Qt.WidgetAttribute.WA_QuitOnClose)
    sys.exit(app.exec())
