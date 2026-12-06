"""Vista de los mensajes recientes de Gmail dentro de la isla en estilo Obsidiana."""
import json
import threading
from html import escape

from googleapiclient.errors import HttpError

from PyQt6.QtCore import QSize, Qt, pyqtSignal
from PyQt6.QtGui import QBrush, QColor, QFont
from PyQt6.QtWidgets import (
    QFrame, QHeaderView, QHBoxLayout, QStackedWidget, QTreeWidget, QTreeWidgetItem,
    QVBoxLayout, QWidget,
)

from .isla import button, label
from .tema import icono_vector


def mensaje_error_gmail(error):
    """Explica fallos conocidos sin mostrar respuestas privadas del servidor."""
    if isinstance(error, HttpError):
        try:
            datos = json.loads(error.content).get("error", {})
            razones = {item.get("reason") for item in datos.get("errors", [])}
        except (ValueError, TypeError, AttributeError):
            razones = set()
        if error.resp.status == 403 and "accessNotConfigured" in razones:
            return ("Tu cuenta está conectada, pero la API de Gmail está desactivada en tu proyecto de Google Cloud. "
                    "Habilítala en Google Cloud → APIs y servicios → Biblioteca → Gmail API. "
                    "Espera unos minutos y pulsa Actualizar.")
        if error.resp.status == 403 and "insufficientPermissions" in razones:
            return ("Google no concedió permiso para leer Gmail. Vuelve a conectar tu cuenta "
                    "en Ajustes de Kalix → Rutas y servicios y autoriza la lectura del correo.")
    return "No se pudo consultar Gmail. Pulsa Actualizar para volver a intentarlo."


class PanelBandeja(QWidget):
    consulta_finalizada = pyqtSignal(object, object)

    def __init__(self, google):
        super().__init__()
        self.setObjectName("PanelBandeja")
        self.setStyleSheet(
            "QWidget#PanelBandeja, QStackedWidget#VistasBandeja { background: transparent; border: none; }"
        )
        self.google = google
        caja = QVBoxLayout(self)
        caja.setContentsMargins(6, 2, 6, 4)
        caja.setSpacing(10)

        cabecera = QHBoxLayout()
        cabecera.setSpacing(8)
        icono = label()
        icono.setPixmap(icono_vector("bandeja", "#68a4df", tam=18).pixmap(QSize(18, 18)))
        cabecera.addWidget(icono)
        titulo = label("Recibidos en Gmail", "heading")
        titulo.setStyleSheet("font-size: 16px; font-weight: 600; color: #f5f5f7;")
        cabecera.addWidget(titulo, 1)
        self.actualizar = button("Actualizar", self.consultar)
        cabecera.addWidget(self.actualizar)
        caja.addLayout(cabecera)

        self.vistas = QStackedWidget()
        self.vistas.setObjectName("VistasBandeja")
        caja.addWidget(self.vistas, 1)

        self.estado = label()
        self.estado.setWordWrap(True)
        self.estado.setAlignment(Qt.AlignmentFlag.AlignCenter)
        self.estado.setStyleSheet(
            "color:#9e9ea9; background:transparent; border:none; padding:18px; font-size:12px;"
        )
        self.vistas.addWidget(self.estado)

        self.lista = QTreeWidget()
        self.lista.setAccessibleName("Correos recientes")
        self.lista.setHeaderLabels(["Remitente", "Asunto"])
        self.lista.setHeaderHidden(True)
        self.lista.setRootIsDecorated(False)
        self.lista.setItemsExpandable(False)
        self.lista.setIndentation(0)
        self.lista.setFrameShape(QFrame.Shape.NoFrame)
        self.lista.viewport().setAutoFillBackground(False)
        self.lista.header().setSectionsMovable(False)
        self.lista.header().setSectionResizeMode(0, QHeaderView.ResizeMode.Interactive)
        self.lista.setColumnWidth(0, 158)
        self.lista.setStyleSheet("""
            QTreeWidget {
                background: transparent;
                border: none;
                padding: 0px;
                outline: 0;
            }
            QTreeWidget::item {
                padding: 10px 8px;
                border-bottom: 1px solid rgba(255, 255, 255, 0.06);
                border-radius: 9px;
            }
            QTreeWidget::item:hover:!selected {
                background: rgba(255, 255, 255, 0.05);
            }
            QTreeWidget::item:selected {
                background: rgba(104, 164, 223, 0.18);
                color: #ffffff;
            }
        """)
        self.vistas.addWidget(self.lista)
        self.consulta_finalizada.connect(self._mostrar)

    def consultar(self):
        if not self.actualizar.isEnabled():
            return
        self.actualizar.setEnabled(False)
        self.lista.clear()
        self.vistas.setCurrentWidget(self.estado)
        self.estado.setText("Consultando Gmail…")
        if self.google is None:
            self._mostrar(None, False)
            return

        def leer():
            try:
                filas, fallo = self.google.correos_recientes(), False
            except Exception as error:
                filas, fallo = None, mensaje_error_gmail(error)
            try:
                self.consulta_finalizada.emit(filas, fallo)
            except RuntimeError:
                pass  # La isla se cerró mientras Gmail respondía.

        threading.Thread(target=leer, name="Kalix-Gmail", daemon=True).start()

    def _mostrar(self, filas, fallo):
        self.actualizar.setEnabled(True)
        if fallo:
            self.estado.setText(fallo if isinstance(fallo, str) else mensaje_error_gmail(None))
        elif filas is None:
            self.estado.setText("Gmail no está conectado. Conecta tu cuenta en Ajustes de Kalix → Rutas y servicios.")
        elif not filas:
            self.estado.setText("Tu bandeja de entrada está vacía.")
        else:
            fuente_remitente = QFont("Segoe UI")
            fuente_remitente.setPixelSize(12)
            fuente_remitente.setBold(True)
            fuente_asunto = QFont("Segoe UI")
            fuente_asunto.setPixelSize(12)
            for fila in filas:
                item = QTreeWidgetItem(self.lista, list(fila))
                item.setFont(0, fuente_remitente)
                item.setForeground(0, QBrush(QColor("#f5f5f7")))
                item.setFont(1, fuente_asunto)
                item.setForeground(1, QBrush(QColor("#a8a8b5")))
                for columna, texto in enumerate(fila):
                    item.setToolTip(columna, f"<p>{escape(texto)}</p>")
            self.vistas.setCurrentWidget(self.lista)
