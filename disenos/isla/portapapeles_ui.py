"""Historial de texto de la sesión de la isla en estilo CLIPS / TwoCode."""
import re

from PyQt6.QtCore import QRectF, QSize, Qt, pyqtSignal
from PyQt6.QtGui import QColor, QFont, QPainter
from PyQt6.QtWidgets import (
    QApplication, QHBoxLayout, QListWidget, QListWidgetItem, QStyle,
    QStyledItemDelegate, QVBoxLayout, QWidget,
)

from kalix_espacio import LIMITE_TEXTO_CONTEXTO
from .isla import button, label
from .tema import Interruptor, icono_vector


_RE_URL = re.compile(r"^https?://", re.IGNORECASE)
_RE_EMAIL = re.compile(r"^[^@\s]+@[^@\s]+\.[^@\s]+$")


def _etiqueta_clip(texto):
    limpio = texto.strip()
    if _RE_URL.match(limpio):
        return "URL", "#5eb6ff"
    if _RE_EMAIL.match(limpio):
        return "MAIL", "#5ec4a8"
    return "TEXT", "#a1a1aa"


class _DelegadoClip(QStyledItemDelegate):
    """Pinta cada fila con insignia de tipo sin alterar item.text()."""

    def sizeHint(self, option, index):
        return QSize(option.rect.width(), 38)

    def paint(self, painter, option, index):
        painter.save()
        painter.setRenderHint(QPainter.RenderHint.Antialiasing)
        caja = QRectF(option.rect).adjusted(0, 3, 0, -3)
        seleccionado = bool(option.state & QStyle.StateFlag.State_Selected)
        hover = bool(option.state & QStyle.StateFlag.State_MouseOver)
        if seleccionado:
            painter.setBrush(QColor("#20202b"))
            painter.setPen(QColor(255, 255, 255, 42))
        elif hover:
            painter.setBrush(QColor("#181820"))
            painter.setPen(QColor(255, 255, 255, 22))
        else:
            painter.setBrush(QColor("#131319"))
            painter.setPen(QColor(255, 255, 255, 14))
        painter.drawRoundedRect(caja, 10, 10)

        texto = index.data(Qt.ItemDataRole.DisplayRole) or ""
        tipo, color_hex = _etiqueta_clip(texto)
        badge = QRectF(caja.left() + 8, caja.center().y() - 9, 40, 18)
        c = QColor(color_hex)
        painter.setBrush(QColor(c.red(), c.green(), c.blue(), 34))
        painter.setPen(Qt.PenStyle.NoPen)
        painter.drawRoundedRect(badge, 5, 5)
        f_tag = QFont("Consolas")
        f_tag.setPixelSize(9)
        f_tag.setBold(True)
        painter.setFont(f_tag)
        painter.setPen(c.lighter(120))
        painter.drawText(badge, Qt.AlignmentFlag.AlignCenter, tipo)

        f_txt = QFont("Segoe UI")
        f_txt.setPixelSize(12)
        painter.setFont(f_txt)
        painter.setPen(QColor("#ffffff" if seleccionado else "#dadAE2"))
        zona_txt = QRectF(badge.right() + 9, caja.top(), max(10.0, caja.width() - 66), caja.height())
        elidido = painter.fontMetrics().elidedText(texto, Qt.TextElideMode.ElideRight, int(zona_txt.width()))
        painter.drawText(zona_txt, Qt.AlignmentFlag.AlignVCenter | Qt.AlignmentFlag.AlignLeft, elidido)
        painter.restore()


class PanelPortapapeles(QWidget):
    texto_elegido = pyqtSignal(str)
    LIMITE = 20

    def __init__(self, traer_actual):
        super().__init__()
        self.setObjectName("PanelPortapapeles")
        self.setStyleSheet("QWidget#PanelPortapapeles { background: transparent; border: none; }")
        self.portapapeles = QApplication.clipboard()
        caja = QVBoxLayout(self)
        caja.setContentsMargins(6, 2, 6, 4)
        caja.setSpacing(8)

        cabecera = QHBoxLayout()
        cabecera.setSpacing(8)
        icono = label()
        icono.setPixmap(icono_vector("portapapeles", "#9d94bb", tam=18).pixmap(QSize(18, 18)))
        cabecera.addWidget(icono)
        titulo = label("Textos copiados", "heading")
        titulo.setStyleSheet("font-size: 16px; font-weight: 600; color: #f5f5f7;")
        cabecera.addWidget(titulo, 1)
        self.traer = button("Traer texto actual", traer_actual)
        self.traer.setToolTip("Abrir el texto actual del portapapeles en Contexto")
        cabecera.addWidget(self.traer)
        caja.addLayout(cabecera)

        fila_toggle = QHBoxLayout()
        fila_toggle.setSpacing(8)
        self.activar = Interruptor("Guardar historial durante esta sesión", acento="#f5f5f7")
        fila_toggle.addWidget(self.activar)
        fila_toggle.addStretch()
        caja.addLayout(fila_toggle)

        self.estado = label("", "muted")
        self.estado.setWordWrap(True)
        caja.addWidget(self.estado)

        self.lista = QListWidget()
        self.lista.setAccessibleName("Historial del portapapeles")
        self.lista.setUniformItemSizes(True)
        self.lista.setTextElideMode(Qt.TextElideMode.ElideRight)
        self.lista.setHorizontalScrollBarPolicy(Qt.ScrollBarPolicy.ScrollBarAlwaysOff)
        self.lista.viewport().setAutoFillBackground(False)
        self.lista.setItemDelegate(_DelegadoClip(self.lista))
        self.lista.setStyleSheet(
            "QListWidget { background: transparent; border: none; padding: 0px; outline: 0; }"
        )
        caja.addWidget(self.lista, 1)

        acciones = QHBoxLayout()
        acciones.setSpacing(6)
        self.usar = button("Usar en Contexto", self._usar)
        self.usar.setProperty("primario", True)
        self.copiar = button("Copiar", self._copiar)
        self.borrar = button("Borrar selección", self._borrar)
        self.vaciar = button("Vaciar historial", self._vaciar)
        self.vaciar.setProperty("peligro", True)
        acciones.addWidget(self.usar)
        acciones.addWidget(self.copiar)
        acciones.addStretch()
        acciones.addWidget(self.borrar)
        acciones.addWidget(self.vaciar)
        caja.addLayout(acciones)

        self.lista.currentRowChanged.connect(self._reflejar)
        self.activar.toggled.connect(self._activar)
        self._reflejar()

    def _activar(self, activo):
        if activo:
            self.portapapeles.dataChanged.connect(self._registrar)
        else:
            self.portapapeles.dataChanged.disconnect(self._registrar)
            self.lista.clear()
        self._reflejar()

    def _registrar(self):
        datos = self.portapapeles.mimeData()
        if datos is None or not datos.hasText():
            return
        if datos.hasUrls() and not datos.hasFormat("text/plain"):
            return
        excluido = 'application/x-qt-windows-mime;value="ExcludeClipboardContentFromMonitorProcessing"'
        permiso = 'application/x-qt-windows-mime;value="CanIncludeInClipboardHistory"'
        if datos.hasFormat(excluido):
            return
        if datos.hasFormat(permiso) and int.from_bytes(datos.data(permiso), "little") != 1:
            return
        contenido = datos.text()
        if len(contenido) > LIMITE_TEXTO_CONTEXTO:
            self.estado.setText("El texto copiado supera los 45.000 caracteres. Copia una selección menor.")
            return
        if not contenido.strip():
            return
        seleccion = self.lista.currentItem()
        for fila in range(self.lista.count()):
            item = self.lista.item(fila)
            if item.data(Qt.ItemDataRole.UserRole) == contenido:
                self.lista.takeItem(fila)
                break
        else:
            item = QListWidgetItem(" ".join(contenido.split())[:240])
            item.setData(Qt.ItemDataRole.UserRole, contenido)
        self.lista.insertItem(0, item)
        if self.lista.count() > self.LIMITE:
            self.lista.takeItem(self.LIMITE)
        if seleccion is None or self.lista.row(seleccion) < 0:
            seleccion = item
        self.lista.setCurrentItem(seleccion)
        self._reflejar()

    def _reflejar(self):
        cantidad = self.lista.count()
        for boton in (self.usar, self.copiar, self.borrar):
            boton.setEnabled(self.lista.currentRow() >= 0)
        self.vaciar.setEnabled(bool(cantidad))
        if not self.activar.isChecked():
            mensaje = "Al activarlo, Kalix recuerda los últimos 20 textos. Al desactivarlo, se vacía la lista."
        elif not cantidad:
            mensaje = "Historial vacío. Copia un texto para añadirlo."
        else:
            mensaje = f"{cantidad} de {self.LIMITE} textos · Del más reciente al más antiguo"
        self.estado.setText(mensaje)

    def _usar(self):
        self.texto_elegido.emit(self.lista.currentItem().data(Qt.ItemDataRole.UserRole))

    def _copiar(self):
        self.portapapeles.setText(self.lista.currentItem().data(Qt.ItemDataRole.UserRole))
        self.estado.setText("Texto copiado al portapapeles.")

    def _borrar(self):
        self.lista.takeItem(self.lista.currentRow())
        self._reflejar()

    def _vaciar(self):
        self.lista.clear()
        self._reflejar()
