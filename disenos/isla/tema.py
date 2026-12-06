"""Sistema visual unificado «Obsidiana Kalix» (inspirado en TwoCode) e iconos vectoriales."""
import math
import time

from PyQt6.QtCore import QEasingCurve, QPointF, QRectF, QSize, Qt, QTimer, QVariantAnimation
from PyQt6.QtGui import (
    QColor, QFont, QIcon, QLinearGradient, QPainter, QPainterPath, QPen,
    QPixmap, QPolygonF, QRadialGradient,
)
from PyQt6.QtWidgets import QCheckBox, QFrame, QSizePolicy, QWidget


OBSIDIANA = {
    "carcasa": "#08080a",
    "fondo": "#0e0e12",
    "superficie": "#141419",
    "superficie_alta": "#1a1a21",
    "control": "#1c1c23",
    "control_hover": "#26262f",
    "control_activo": "#2f2f3b",
    "borde": "rgba(255, 255, 255, 0.08)",
    "borde_hover": "rgba(255, 255, 255, 0.16)",
    "borde_foco": "rgba(255, 255, 255, 0.30)",
    "texto": "#f5f5f7",
    "texto_sec": "#a1a1aa",
    "texto_tenue": "#71717a",
    # Luces ambientales semánticas
    "voz": "#5eb6ff",
    "ambar": "#e69f45",
    "verde": "#4fd18b",
    "enfoque": "#8e7ce6",
    "coral": "#e06c75",
    "menta": "#5ec4a8",
    "azul": "#68a4df",
    "cobre": "#c99672",
}


ESTILO_OBSIDIANA = """
QWidget {
    color: #f5f5f7;
    font: 13px 'Segoe UI Variable Text', 'Segoe UI', sans-serif;
}
QFrame#body, QFrame#TrabajoIsla {
    background: transparent;
}
QStackedWidget,
QStackedWidget > QWidget,
QStackedWidget#islaPaginas,
QStackedWidget#islaPaginas > QWidget,
QWidget#islaInicio,
QScrollArea,
QScrollArea > QWidget,
QScrollArea > QWidget > QWidget {
    background: transparent;
    border: none;
}
QLabel {
    background: transparent;
    color: #f5f5f7;
}
QLabel#muted {
    color: #9e9ea9;
    font-size: 12px;
}
QLabel#micro {
    color: #7e7e8a;
    font: 600 10px 'Consolas', 'Cascadia Mono', monospace;
}
QLabel#heading {
    font-size: 17px;
    font-weight: 600;
    color: #f5f5f7;
}
QLabel#title {
    font-size: 22px;
    font-weight: 600;
    color: #f5f5f7;
}
QLabel#field {
    font-size: 13px;
    font-weight: 600;
    color: #e4e4ea;
}
QPushButton {
    background: #1a1a21;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
    padding: 5px 12px;
    color: #ececf1;
    font-weight: 500;
}
QPushButton:hover {
    background: #25252f;
    border-color: rgba(255, 255, 255, 0.16);
}
QPushButton:focus {
    border-color: rgba(255, 255, 255, 0.34);
}
QPushButton:checked {
    background: #2b2b36;
    border-color: rgba(255, 255, 255, 0.20);
    color: #ffffff;
}
QPushButton:disabled {
    background: #131318;
    border-color: rgba(255, 255, 255, 0.04);
    color: #5b5b66;
}
QPushButton[primario="true"], QPushButton#apply {
    background: #f5f5f7;
    border: 1px solid #f5f5f7;
    color: #09090b;
    font-weight: 600;
}
QPushButton[primario="true"]:hover, QPushButton#apply:hover {
    background: #ffffff;
    border-color: #ffffff;
}
QPushButton[primario="true"]:disabled {
    background: #2c2c34;
    border-color: #2c2c34;
    color: #6b6b76;
}
QPushButton[peligro="true"] {
    background: rgba(224, 108, 117, 0.12);
    border: 1px solid rgba(224, 108, 117, 0.28);
    color: #f3a4aa;
}
QPushButton[peligro="true"]:hover {
    background: rgba(224, 108, 117, 0.22);
    border-color: rgba(224, 108, 117, 0.45);
    color: #ffd0d4;
}
QPushButton[peligro="true"]:disabled {
    background: #141419;
    border-color: rgba(255, 255, 255, 0.05);
    color: #555560;
}
QPushButton[exito="true"] {
    background: rgba(79, 209, 139, 0.16);
    border: 1px solid rgba(79, 209, 139, 0.38);
    color: #9bf0c0;
    font-weight: 600;
}
QPushButton[exito="true"]:hover {
    background: rgba(79, 209, 139, 0.26);
    color: #d8ffe9;
}
QPushButton[nav="true"] {
    color: #9494a1;
    background: transparent;
    border: 1px solid transparent;
    border-radius: 10px;
    padding: 5px 10px;
    font-size: 12px;
    font-weight: 500;
}
QPushButton[nav="true"]:hover {
    color: #e4e4ec;
    background: rgba(255, 255, 255, 0.06);
}
QPushButton[nav="true"]:checked {
    color: #ffffff;
    background: #23232c;
    border: 1px solid rgba(255, 255, 255, 0.13);
    font-weight: 600;
}
QPushButton[segmento="true"] {
    background: transparent;
    border: 1px solid transparent;
    border-radius: 8px;
    padding: 5px 12px;
    color: #9b9ba8;
    font-size: 12px;
}
QPushButton[segmento="true"]:hover {
    color: #e5e5ec;
    background: rgba(255, 255, 255, 0.05);
}
QPushButton[segmento="true"]:checked {
    background: #f5f5f7;
    color: #09090b;
    font-weight: 600;
}
QLineEdit, QPlainTextEdit, QTextEdit, QSpinBox {
    background: #141419;
    color: #f5f5f7;
    border: 1px solid rgba(255, 255, 255, 0.09);
    border-radius: 10px;
    padding: 6px 10px;
    selection-background-color: rgba(94, 182, 255, 0.35);
}
QLineEdit:focus, QPlainTextEdit:focus, QTextEdit:focus, QSpinBox:focus {
    border-color: rgba(255, 255, 255, 0.28);
    background: #17171d;
}
QComboBox {
    padding: 6px 11px;
    background: #18181f;
    color: #f5f5f7;
    border: 1px solid rgba(255, 255, 255, 0.10);
    border-radius: 10px;
}
QComboBox:hover {
    border-color: rgba(255, 255, 255, 0.20);
}
QComboBox:focus {
    border-color: rgba(255, 255, 255, 0.32);
}
QComboBox::drop-down {
    border: none;
    width: 24px;
}
QComboBox::down-arrow {
    image: none;
}
QComboBox QAbstractItemView, QMenu {
    background: #16161c;
    color: #f5f5f7;
    border: 1px solid rgba(255, 255, 255, 0.12);
    border-radius: 10px;
    padding: 4px;
    outline: 0;
}
QMenu::item {
    padding: 6px 14px;
    border-radius: 6px;
}
QMenu::item:selected {
    background: #272732;
}
QDialog {
    background: #0e0e12;
}
QFrame#settingsCard, QFrame#ObsCard {
    background: #141419;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 14px;
}
QFrame#ObsSegment {
    background: #131318;
    border: 1px solid rgba(255, 255, 255, 0.08);
    border-radius: 10px;
}
QListWidget {
    background: #121217;
    border: 1px solid rgba(255, 255, 255, 0.07);
    border-radius: 12px;
    padding: 5px;
    outline: 0;
}
QListWidget::item {
    padding: 8px 10px;
    border-radius: 8px;
    color: #d4d4dc;
}
QListWidget::item:hover:!selected {
    background: rgba(255, 255, 255, 0.04);
}
QListWidget::item:selected {
    background: #262631;
    color: #ffffff;
}
QCheckBox {
    spacing: 8px;
    color: #e4e4ec;
}
QSlider::groove:horizontal {
    height: 6px;
    border-radius: 3px;
    background: #26262f;
}
QSlider::sub-page:horizontal {
    height: 6px;
    border-radius: 3px;
    background: #f5f5f7;
}
QSlider::handle:horizontal {
    width: 14px;
    height: 14px;
    margin: -4px 0;
    border-radius: 7px;
    background: #ffffff;
    border: 1px solid rgba(0, 0, 0, 0.25);
}
QScrollArea {
    background: transparent;
    border: none;
}
QScrollBar:vertical {
    background: transparent;
    width: 6px;
    margin: 4px 1px;
}
QScrollBar::handle:vertical {
    background: rgba(255, 255, 255, 0.16);
    border-radius: 3px;
    min-height: 24px;
}
QScrollBar::handle:vertical:hover {
    background: rgba(255, 255, 255, 0.28);
}
QScrollBar::add-line:vertical, QScrollBar::sub-line:vertical,
QScrollBar::add-page:vertical, QScrollBar::sub-page:vertical {
    background: none;
    height: 0;
}
QScrollBar:horizontal {
    background: transparent;
    height: 6px;
}
QScrollBar::handle:horizontal {
    background: rgba(255, 255, 255, 0.16);
    border-radius: 3px;
    min-width: 24px;
}
QScrollBar::add-line:horizontal, QScrollBar::sub-line:horizontal,
QScrollBar::add-page:horizontal, QScrollBar::sub-page:horizontal {
    background: none;
    width: 0;
}
"""


def pintar_tarjeta_luz(painter, shape, box, color, *, intensidad=1.0):
    """Superficie oscura con brillo ambiental inferior estilo TwoCode."""
    painter.fillPath(shape, QColor("#121217"))
    grad = QLinearGradient(box.topLeft(), box.bottomLeft())
    for punto, alfa in ((0.0, 0), (0.34, round(10 * intensidad)),
                        (0.66, round(58 * intensidad)), (1.0, round(152 * intensidad))):
        tono = QColor(color)
        tono.setAlpha(max(0, min(255, alfa)))
        grad.setColorAt(punto, tono)
    painter.fillPath(shape, grad)
    # Brillo superior sumamente sutil para sensación de cristal oscuro
    sheen = QLinearGradient(box.topLeft(), QPointF(box.left(), box.top() + box.height() * 0.28))
    sheen.setColorAt(0.0, QColor(255, 255, 255, 11))
    sheen.setColorAt(1.0, QColor(255, 255, 255, 0))
    painter.fillPath(shape, sheen)


class Interruptor(QCheckBox):
    """Interruptor píldora animado compatible al 100% con la API de QCheckBox."""

    def __init__(self, texto="", parent=None, acento="#f5f5f7"):
        super().__init__(texto, parent)
        self._acento = QColor(acento)
        self._pos = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(150)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._mover)
        self.toggled.connect(self._animar)
        self.setCursor(Qt.CursorShape.PointingHandCursor)
        self.setSizePolicy(QSizePolicy.Policy.Minimum, QSizePolicy.Policy.Fixed)
        self.setMinimumHeight(24)

    def _mover(self, val):
        self._pos = float(val)
        self.update()

    def _animar(self, checked):
        destino = 1.0 if checked else 0.0
        self._anim.stop()
        if not self.isVisible() or not getattr(self.window(), "motion", True):
            self._mover(destino)
            return
        self._anim.setStartValue(self._pos)
        self._anim.setEndValue(destino)
        self._anim.start()

    def setChecked(self, checked):
        super().setChecked(checked)
        self._anim.stop()
        self._pos = 1.0 if self.isChecked() else 0.0
        self.update()

    def sizeHint(self):
        fm = self.fontMetrics()
        ancho = 38 + (10 + fm.horizontalAdvance(self.text()) if self.text() else 0)
        return QSize(ancho, max(24, fm.height() + 6))

    def hitButton(self, pos):
        return self.rect().contains(pos)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        h = self.height()
        pista = QRectF(1.0, (h - 20.0) / 2.0, 34.0, 20.0)
        activo = self._pos
        off_c = QColor("#25252e")
        on_c = QColor(self._acento)
        if not self.isEnabled():
            off_c.setAlpha(120)
            on_c.setAlpha(120)
        fondo = QColor(
            round(off_c.red() + (on_c.red() - off_c.red()) * activo),
            round(off_c.green() + (on_c.green() - off_c.green()) * activo),
            round(off_c.blue() + (on_c.blue() - off_c.blue()) * activo),
            round(off_c.alpha() + (on_c.alpha() - off_c.alpha()) * activo),
        )
        p.setPen(QPen(QColor(255, 255, 255, 32 if self.underMouse() else 18), 1.0))
        p.setBrush(fondo)
        p.drawRoundedRect(pista, 10.0, 10.0)

        # Bolita deslizante
        cx = pista.left() + 10.0 + activo * 14.0
        cy = pista.center().y()
        knob_color = QColor("#09090b") if activo > 0.55 and on_c.lightness() > 160 else QColor("#f5f5f7")
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(knob_color)
        p.drawEllipse(QPointF(cx, cy), 7.0, 7.0)

        if self.text():
            texto_c = QColor("#f5f5f7" if self.isEnabled() else "#686875")
            p.setPen(texto_c)
            p.setFont(self.font())
            p.drawText(
                QRectF(44.0, 0.0, max(0.0, self.width() - 44.0), float(h)),
                Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft,
                self.text(),
            )


def dibujar_icono(painter, nombre, rect, color, grosor=1.65):
    """Dibuja un icono vectorial minimalista en el rectángulo dado (espacio 24x24)."""
    painter.save()
    painter.setRenderHint(QPainter.RenderHint.Antialiasing)
    lado = min(rect.width(), rect.height())
    painter.translate(rect.center().x() - lado / 2.0, rect.center().y() - lado / 2.0)
    escala = lado / 24.0
    painter.scale(escala, escala)
    c = QColor(color)
    pen = QPen(c, grosor / max(escala, 0.5), Qt.PenStyle.SolidLine,
               Qt.PenCapStyle.RoundCap, Qt.PenJoinStyle.RoundJoin)
    painter.setPen(pen)
    painter.setBrush(Qt.BrushStyle.NoBrush)

    if nombre == "inicio":
        camino = QPainterPath(QPointF(4, 11.5))
        camino.lineTo(12, 4.5)
        camino.lineTo(20, 11.5)
        painter.drawPath(camino)
        painter.drawRoundedRect(QRectF(6.2, 11.2, 11.6, 8.6), 2.0, 2.0)
    elif nombre == "escritorio":
        painter.drawRoundedRect(QRectF(3.5, 4.5, 17, 11.5), 2.2, 2.2)
        painter.drawLine(QPointF(8.5, 19.5), QPointF(15.5, 19.5))
        painter.drawLine(QPointF(12, 16), QPointF(12, 19.5))
    elif nombre == "sistema":
        for y, cx in ((7, 9), (12, 15.5), (17, 10.5)):
            painter.drawLine(QPointF(4, y), QPointF(cx - 2.3, y))
            painter.drawLine(QPointF(cx + 2.3, y), QPointF(20, y))
            painter.drawEllipse(QPointF(cx, y), 2.0, 2.0)
    elif nombre == "espacio":
        # Estrella de cuatro puntas suave
        estrella = QPainterPath(QPointF(12, 3.5))
        estrella.quadTo(12, 12, 20.5, 12)
        estrella.quadTo(12, 12, 12, 20.5)
        estrella.quadTo(12, 12, 3.5, 12)
        estrella.quadTo(12, 12, 12, 3.5)
        painter.drawPath(estrella)
    elif nombre in ("voz", "microfono"):
        painter.drawRoundedRect(QRectF(9, 4, 6, 9.5), 3, 3)
        arc = QPainterPath()
        arc.arcMoveTo(QRectF(6, 7.5, 12, 9.5), 180)
        arc.arcTo(QRectF(6, 7.5, 12, 9.5), 180, 180)
        painter.drawPath(arc)
        painter.drawLine(QPointF(12, 17), QPointF(12, 20))
        painter.drawLine(QPointF(9, 20), QPointF(15, 20))
    elif nombre == "ajustes":
        painter.drawEllipse(QPointF(12, 12), 3.1, 3.1)
        for i in range(8):
            ang = math.radians(i * 45)
            p1 = QPointF(12 + math.cos(ang) * 6.0, 12 + math.sin(ang) * 6.0)
            p2 = QPointF(12 + math.cos(ang) * 8.4, 12 + math.sin(ang) * 8.4)
            painter.drawLine(p1, p2)
    elif nombre == "archivos":
        carpeta = QPainterPath(QPointF(3.5, 7))
        carpeta.lineTo(3.5, 18)
        carpeta.quadTo(3.5, 19.5, 5, 19.5)
        carpeta.lineTo(19, 19.5)
        carpeta.quadTo(20.5, 19.5, 20.5, 18)
        carpeta.lineTo(20.5, 9)
        carpeta.quadTo(20.5, 7.5, 19, 7.5)
        carpeta.lineTo(11.5, 7.5)
        carpeta.lineTo(9.5, 5.2)
        carpeta.lineTo(5, 5.2)
        carpeta.quadTo(3.5, 5.2, 3.5, 7)
        painter.drawPath(carpeta)
    elif nombre in ("portapapeles", "copiados"):
        painter.drawRoundedRect(QRectF(5.5, 5.5, 13, 15), 2.2, 2.2)
        painter.drawRoundedRect(QRectF(9, 3.5, 6, 3.2), 1.2, 1.2)
        painter.drawLine(QPointF(8.8, 11.5), QPointF(15.2, 11.5))
        painter.drawLine(QPointF(8.8, 15.2), QPointF(13.5, 15.2))
    elif nombre == "bandeja":
        painter.drawRoundedRect(QRectF(3.5, 5.8, 17, 12.4), 2.4, 2.4)
        solapa = QPainterPath(QPointF(4.8, 7.2))
        solapa.lineTo(12, 12.8)
        solapa.lineTo(19.2, 7.2)
        painter.drawPath(solapa)
    elif nombre == "equipo":
        painter.drawRoundedRect(QRectF(7, 7, 10, 10), 2.0, 2.0)
        painter.drawRoundedRect(QRectF(10, 10, 4, 4), 0.8, 0.8)
        for pos in (9.5, 14.5):
            painter.drawLine(QPointF(pos, 4.2), QPointF(pos, 7))
            painter.drawLine(QPointF(pos, 17), QPointF(pos, 19.8))
            painter.drawLine(QPointF(4.2, pos), QPointF(7, pos))
            painter.drawLine(QPointF(17, pos), QPointF(19.8, pos))
    elif nombre == "volumen":
        cono = QPainterPath(QPointF(4.5, 9.8))
        cono.lineTo(8.5, 9.8)
        cono.lineTo(12.8, 6.2)
        cono.lineTo(12.8, 17.8)
        cono.lineTo(8.5, 14.2)
        cono.lineTo(4.5, 14.2)
        cono.closeSubpath()
        painter.drawPath(cono)
        for r in (3.2, 6.0):
            arco = QPainterPath()
            arco.arcMoveTo(QRectF(12.8 - r, 12 - r, r * 2, r * 2), -42)
            arco.arcTo(QRectF(12.8 - r, 12 - r, r * 2, r * 2), -42, 84)
            painter.drawPath(arco)
    elif nombre == "silencio":
        cono = QPainterPath(QPointF(4.5, 9.8))
        cono.lineTo(8.5, 9.8)
        cono.lineTo(12.8, 6.2)
        cono.lineTo(12.8, 17.8)
        cono.lineTo(8.5, 14.2)
        cono.lineTo(4.5, 14.2)
        cono.closeSubpath()
        painter.drawPath(cono)
        painter.drawLine(QPointF(15.5, 9.2), QPointF(20, 14.8))
        painter.drawLine(QPointF(20, 9.2), QPointF(15.5, 14.8))
    elif nombre == "juego":
        painter.drawRoundedRect(QRectF(3.5, 7.5, 17, 9.5), 4.5, 4.5)
        painter.drawLine(QPointF(7.2, 12.2), QPointF(10.6, 12.2))
        painter.drawLine(QPointF(8.9, 10.5), QPointF(8.9, 13.9))
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(15.6, 11.2), 1.0, 1.0)
        painter.drawEllipse(QPointF(17.5, 13.1), 1.0, 1.0)
    elif nombre in ("enfoque", "reloj"):
        painter.drawEllipse(QPointF(12, 12.8), 7.2, 7.2)
        painter.drawLine(QPointF(9.5, 3.8), QPointF(14.5, 3.8))
        painter.drawLine(QPointF(12, 12.8), QPointF(12, 8.8))
        painter.drawLine(QPointF(12, 12.8), QPointF(15.2, 14.2))
    elif nombre == "conversacion":
        globo = QPainterPath()
        globo.addRoundedRect(QRectF(4, 5, 16, 11.5), 3.2, 3.2)
        painter.drawPath(globo)
        cola = QPainterPath(QPointF(7.5, 16.5))
        cola.lineTo(5.8, 19.8)
        cola.lineTo(11, 16.5)
        painter.drawPath(cola)
    elif nombre == "contexto":
        painter.drawRoundedRect(QRectF(5, 4, 14, 16), 2.4, 2.4)
        painter.drawLine(QPointF(8.2, 9), QPointF(15.8, 9))
        painter.drawLine(QPointF(8.2, 12.6), QPointF(15.8, 12.6))
        painter.drawLine(QPointF(8.2, 16.2), QPointF(12.6, 16.2))
    elif nombre == "encargos":
        painter.drawRoundedRect(QRectF(4.5, 4.5, 15, 15), 3.0, 3.0)
        check = QPainterPath(QPointF(8.2, 12.2))
        check.lineTo(10.8, 14.8)
        check.lineTo(16, 9.2)
        painter.drawPath(check)
    elif nombre == "momentos":
        cinta = QPainterPath(QPointF(6.5, 4.5))
        cinta.lineTo(17.5, 4.5)
        cinta.lineTo(17.5, 19.5)
        cinta.lineTo(12, 15.6)
        cinta.lineTo(6.5, 19.5)
        cinta.closeSubpath()
        painter.drawPath(cinta)
    elif nombre == "rutinas":
        arco1 = QPainterPath()
        arco1.arcMoveTo(QRectF(5, 5, 14, 14), 30)
        arco1.arcTo(QRectF(5, 5, 14, 14), 30, 140)
        painter.drawPath(arco1)
        arco2 = QPainterPath()
        arco2.arcMoveTo(QRectF(5, 5, 14, 14), 210)
        arco2.arcTo(QRectF(5, 5, 14, 14), 210, 140)
        painter.drawPath(arco2)
        painter.drawLine(QPointF(17.5, 6.2), QPointF(18.5, 9.2))
        painter.drawLine(QPointF(6.5, 17.8), QPointF(5.5, 14.8))
    elif nombre == "confirmaciones":
        escudo = QPainterPath(QPointF(12, 3.8))
        escudo.lineTo(18.8, 6.4)
        escudo.lineTo(18.8, 12.2)
        escudo.quadTo(18.8, 17.4, 12, 20.2)
        escudo.quadTo(5.2, 17.4, 5.2, 12.2)
        escudo.lineTo(5.2, 6.4)
        escudo.closeSubpath()
        painter.drawPath(escudo)
        check = QPainterPath(QPointF(9.2, 12.1))
        check.lineTo(11.2, 14.2)
        check.lineTo(15.2, 9.8)
        painter.drawPath(check)
    elif nombre == "manos":
        # Silueta minimalista de mano abierta
        painter.drawRoundedRect(QRectF(7.2, 11, 9.6, 8.2), 3.6, 3.6)
        for x, top in ((8.2, 6.8), (10.7, 5.0), (13.3, 5.4), (15.8, 7.6)):
            painter.drawLine(QPointF(x, 11.2), QPointF(x, top))
    elif nombre == "bitacora":
        for y in (7, 12, 17):
            painter.drawEllipse(QPointF(6.2, y), 1.1, 1.1)
            painter.drawLine(QPointF(9.6, y), QPointF(18.8, y))
    elif nombre == "mimo":
        painter.drawRoundedRect(QRectF(4.8, 6.5, 14.4, 12.2), 4.5, 4.5)
        painter.drawLine(QPointF(12, 6.5), QPointF(12, 3.8))
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 3.6), 1.2, 1.2)
        painter.drawEllipse(QPointF(9.4, 12.4), 1.35, 1.8)
        painter.drawEllipse(QPointF(14.6, 12.4), 1.35, 1.8)
    elif nombre == "descargas":
        painter.drawLine(QPointF(12, 4.8), QPointF(12, 14.8))
        flecha = QPainterPath(QPointF(8.4, 11.5))
        flecha.lineTo(12, 15.2)
        flecha.lineTo(15.6, 11.5)
        painter.drawPath(flecha)
        bandeja = QPainterPath(QPointF(5, 15.8))
        bandeja.lineTo(5, 18.8)
        bandeja.lineTo(19, 18.8)
        bandeja.lineTo(19, 15.8)
        painter.drawPath(bandeja)
    elif nombre == "plegar":
        flecha = QPainterPath(QPointF(6.5, 14.5))
        flecha.lineTo(12, 9.0)
        flecha.lineTo(17.5, 14.5)
        painter.drawPath(flecha)
    elif nombre == "herramientas":
        for x in (6.2, 13.8):
            for y in (6.2, 13.8):
                painter.drawRoundedRect(QRectF(x, y, 4.2, 4.2), 1.2, 1.2)
    elif nombre == "dispositivos":
        painter.drawRoundedRect(QRectF(4.5, 6, 11, 8.5), 1.8, 1.8)
        painter.drawRoundedRect(QRectF(14, 10, 5.5, 9), 1.4, 1.4)
        painter.drawLine(QPointF(8, 17.5), QPointF(11.8, 17.5))
    elif nombre == "isla":
        painter.drawRoundedRect(QRectF(3.5, 8.5, 17, 7), 3.5, 3.5)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(10.2, 12), 1.1, 1.4)
        painter.drawEllipse(QPointF(13.8, 12), 1.1, 1.4)
    elif nombre == "musica":
        painter.drawLine(QPointF(10, 16.5), QPointF(10, 6.2))
        painter.drawLine(QPointF(17, 14.8), QPointF(17, 4.8))
        painter.drawLine(QPointF(10, 6.2), QPointF(17, 4.8))
        painter.drawEllipse(QPointF(8.2, 16.8), 2.1, 1.8)
        painter.drawEllipse(QPointF(15.2, 15.2), 2.1, 1.8)
    elif nombre == "captura":
        painter.drawRoundedRect(QRectF(3.8, 6.5, 16.4, 12.2), 2.8, 2.8)
        painter.drawLine(QPointF(8.5, 6.5), QPointF(10.0, 4.4))
        painter.drawLine(QPointF(10.0, 4.4), QPointF(14.0, 4.4))
        painter.drawLine(QPointF(14.0, 4.4), QPointF(15.5, 6.5))
        painter.drawEllipse(QPointF(12, 12.6), 3.1, 3.1)
    elif nombre == "ojo":
        arco_s = QPainterPath(QPointF(3.6, 12))
        arco_s.quadTo(12, 5.2, 20.4, 12)
        arco_s.quadTo(12, 18.8, 3.6, 12)
        painter.drawPath(arco_s)
        painter.drawEllipse(QPointF(12, 12), 2.4, 2.4)
    elif nombre == "brillo":
        estrella = QPainterPath(QPointF(12, 3.8))
        estrella.quadTo(12, 12, 20.2, 12)
        estrella.quadTo(12, 12, 12, 20.2)
        estrella.quadTo(12, 12, 3.8, 12)
        estrella.quadTo(12, 12, 12, 3.8)
        painter.drawPath(estrella)
        painter.drawLine(QPointF(18, 4.5), QPointF(18, 7.5))
        painter.drawLine(QPointF(16.5, 6.0), QPointF(19.5, 6.0))
    elif nombre == "buscar":
        painter.drawEllipse(QPointF(10.8, 10.8), 5.6, 5.6)
        painter.drawLine(QPointF(15.1, 15.1), QPointF(19.6, 19.6))
    elif nombre == "nuevo":
        painter.drawLine(QPointF(12, 5.5), QPointF(12, 18.5))
        painter.drawLine(QPointF(5.5, 12), QPointF(18.5, 12))
    elif nombre == "exportar":
        painter.drawLine(QPointF(12, 15.0), QPointF(12, 5.2))
        flecha = QPainterPath(QPointF(8.4, 8.6))
        flecha.lineTo(12, 5.0)
        flecha.lineTo(15.6, 8.6)
        painter.drawPath(flecha)
        bandeja = QPainterPath(QPointF(5, 15.8))
        bandeja.lineTo(5, 18.8)
        bandeja.lineTo(19, 18.8)
        bandeja.lineTo(19, 15.8)
        painter.drawPath(bandeja)
    elif nombre == "flecha":
        painter.drawLine(QPointF(5.2, 12), QPointF(18.5, 12))
        punta = QPainterPath(QPointF(13.6, 7.2))
        punta.lineTo(18.6, 12)
        punta.lineTo(13.6, 16.8)
        painter.drawPath(punta)
    elif nombre == "macro":
        painter.drawEllipse(QPointF(12, 12), 7.4, 7.4)
        painter.setBrush(c)
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawEllipse(QPointF(12, 12), 3.1, 3.1)
    elif nombre == "subir":
        painter.drawRoundedRect(QRectF(4.2, 5.2, 15.6, 13.6), 3.0, 3.0)
        painter.drawLine(QPointF(12, 15.2), QPointF(12, 9.0))
        punta = QPainterPath(QPointF(9.2, 11.6))
        punta.lineTo(12, 8.8)
        punta.lineTo(14.8, 11.6)
        painter.drawPath(punta)
    else:
        painter.drawPolygon(QPolygonF([QPointF(12, 5), QPointF(18, 12), QPointF(12, 19), QPointF(6, 12)]))
    painter.restore()


def icono_vector(nombre, color="#d4d4dc", tam=18, grosor=1.65):
    """Genera un QIcon nítido a 2x DPI a partir de dibujar_icono."""
    pix = QPixmap(tam * 2, tam * 2)
    pix.fill(Qt.GlobalColor.transparent)
    p = QPainter(pix)
    p.setRenderHint(QPainter.RenderHint.Antialiasing)
    dibujar_icono(p, nombre, QRectF(2, 2, tam * 2 - 4, tam * 2 - 4), color, grosor=grosor * 2)
    p.end()
    pix.setDevicePixelRatio(2.0)
    return QIcon(pix)


class TarjetaLuz(QFrame):
    """Módulo bento estilo TwoCode con luz ambiental inferior y realce suave al pasar el ratón."""

    def __init__(self, acento="#5eb6ff", *, intensidad=0.72, radio=16, interactiva=False, parent=None):
        super().__init__(parent)
        self._acento = QColor(acento)
        self._intensidad_base = float(intensidad)
        self._radio = float(radio)
        self._interactiva = bool(interactiva)
        self._hover = 0.0
        self._anim = QVariantAnimation(self)
        self._anim.setDuration(170)
        self._anim.setEasingCurve(QEasingCurve.Type.OutCubic)
        self._anim.valueChanged.connect(self._actualizar_hover)
        self.setAttribute(Qt.WidgetAttribute.WA_StyledBackground, False)
        self.setAutoFillBackground(False)

    def set_acento(self, color_hex, intensidad=None):
        self._acento = QColor(color_hex)
        if intensidad is not None:
            self._intensidad_base = float(intensidad)
        self.update()

    def _actualizar_hover(self, val):
        self._hover = float(val)
        self.update()

    def _realzar(self, destino):
        if not self._interactiva:
            return
        self._anim.stop()
        if not getattr(self.window(), "motion", True):
            self._actualizar_hover(destino)
            return
        self._anim.setStartValue(self._hover)
        self._anim.setEndValue(destino)
        self._anim.start()

    def enterEvent(self, event):
        self._realzar(1.)
        super().enterEvent(event)

    def leaveEvent(self, event):
        self._realzar(0.)
        super().leaveEvent(event)

    def hideEvent(self, event):
        self._anim.stop()
        self._hover = 0.
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(self.rect()).adjusted(0.8, 0.8, -0.8, -0.8)
        shape = QPainterPath()
        shape.addRoundedRect(box, self._radio, self._radio)
        p.setClipPath(shape)
        intensidad = self._intensidad_base + self._hover * 0.28
        pintar_tarjeta_luz(p, shape, box, self._acento, intensidad=intensidad)
        p.setClipping(False)
        p.setBrush(Qt.BrushStyle.NoBrush)
        alfa_borde = round(26 + self._hover * 34)
        p.setPen(QPen(QColor(255, 255, 255, alfa_borde), 1.0))
        p.drawPath(shape)
        p.end()


class PulsoEstado(QWidget):
    """Píldora de estado viva estilo TwoCode con punto luminoso animado."""

    def __init__(self, texto="EN VIVO", acento="#5eb6ff", vivo=True, parent=None):
        super().__init__(parent)
        self._texto = texto
        self._acento = QColor(acento)
        self._vivo = bool(vivo)
        self._timer = QTimer(self)
        self._timer.setInterval(25)
        self._timer.timeout.connect(self._latir)
        self.setFixedHeight(22)
        self.setSizePolicy(QSizePolicy.Policy.Fixed, QSizePolicy.Policy.Fixed)
        self._ajustar()

    def configurar(self, texto, acento, vivo=True):
        self._texto = str(texto)
        self._acento = QColor(acento)
        self._vivo = bool(vivo)
        self._ajustar()
        self._sync_timer()
        self.update()

    def _ajustar(self):
        f = QFont("Consolas")
        f.setPixelSize(10)
        f.setBold(True)
        self.setFont(f)
        ancho = 24 + self.fontMetrics().horizontalAdvance(self._texto) + 22
        self.setFixedWidth(max(72, ancho))

    def _latir(self):
        self.update()

    def _sync_timer(self):
        if self.isVisible() and self._vivo and getattr(self.window(), "motion", True):
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()

    def showEvent(self, event):
        super().showEvent(event)
        self._sync_timer()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        box = QRectF(0.5, 0.5, self.width() - 1, self.height() - 1)
        c = self._acento
        p.setBrush(QColor(c.red(), c.green(), c.blue(), 26))
        p.setPen(QPen(QColor(c.red(), c.green(), c.blue(), 66), 1.0))
        p.drawRoundedRect(box, 10.5, 10.5)

        anima = self._vivo and getattr(self.window(), "motion", True)
        pulso = 0.62 + 0.28 * math.sin(time.monotonic() * 3.1) if anima else 0.55
        cx, cy = 12.0, self.height() / 2.0
        glow = QRadialGradient(QPointF(cx, cy), 7.0)
        glow.setColorAt(0.0, QColor(c.red(), c.green(), c.blue(), round(150 * pulso)))
        glow.setColorAt(1.0, QColor(c.red(), c.green(), c.blue(), 0))
        p.setPen(Qt.PenStyle.NoPen)
        p.setBrush(glow)
        p.drawEllipse(QPointF(cx, cy), 7.0, 7.0)
        p.setBrush(c.lighter(130))
        p.drawEllipse(QPointF(cx, cy), 2.8, 2.8)

        p.setPen(c.lighter(145))
        p.setFont(self.font())
        p.drawText(QRectF(21, 0, self.width() - 22, self.height()),
                   Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, self._texto)
        p.end()


class BarrasVivas(QWidget):
    """Micro-ecualizador de 5 barras estilo TwoCode que respira con el estado."""

    def __init__(self, acento="#5eb6ff", parent=None):
        super().__init__(parent)
        self._acento = QColor(acento)
        self._activo = True
        self._nivel = 0.45
        self._timer = QTimer(self)
        self._timer.setInterval(17)
        self._timer.setTimerType(Qt.TimerType.PreciseTimer)
        self._timer.timeout.connect(self._tick)
        self.setFixedSize(36, 20)

    def configurar(self, acento, activo=True, nivel=0.45):
        self._acento = QColor(acento)
        self._activo = bool(activo)
        self._nivel = max(0.15, min(1.0, float(nivel)))
        if self.isVisible() and self._activo and getattr(self.window(), "motion", True):
            if not self._timer.isActive():
                self._timer.start()
        else:
            self._timer.stop()
        self.update()

    def _tick(self):
        self.update()

    def showEvent(self, event):
        super().showEvent(event)
        if self._activo and getattr(self.window(), "motion", True):
            self._timer.start()

    def hideEvent(self, event):
        self._timer.stop()
        super().hideEvent(event)

    def paintEvent(self, event):
        p = QPainter(self)
        p.setRenderHint(QPainter.RenderHint.Antialiasing)
        p.setPen(Qt.PenStyle.NoPen)
        c = self._acento.lighter(120) if self._activo else QColor("#5a5a68")
        p.setBrush(c)
        pesos = (0.45, 0.85, 1.0, 0.78, 0.5)
        anima = self._activo and getattr(self.window(), "motion", True)
        fase = time.monotonic() * 5.2
        for i, peso in enumerate(pesos):
            if self._activo:
                onda = 0.65 + 0.35 * math.sin(fase + i * 1.7) if anima else 0.62
                h = 4.0 + 13.5 * peso * onda * self._nivel
            else:
                h = 3.5
            x = 2.0 + i * 7.0
            y = (self.height() - h) / 2.0
            p.drawRoundedRect(QRectF(x, y, 3.6, h), 1.8, 1.8)
        p.end()
